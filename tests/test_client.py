import time
from concurrent.futures import ThreadPoolExecutor

import mido
import pytest

from flstudio_mcp.client import MidiClient
from flstudio_mcp.config import Config
from flstudio_mcp.controller import BridgeError, decode_frame, encode_frame


class FakePort:
    def __init__(self):
        self.messages = []
        self.closed = False
        self.on_send = None

    def send(self, message):
        self.messages.append(message)
        self.on_send(message)

    def iter_pending(self):
        pending, self.messages = self.messages, []
        yield from pending

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, reply=True, stale=False):
        self.input = FakePort()
        self.output = FakePort()
        self.output.on_send = self.respond
        self.reply = reply
        self.stale = stale

    def get_input_names(self):
        return ["responses"]

    def get_output_names(self):
        return ["requests"]

    def open_input(self, name):
        return self.input

    def open_output(self, name):
        return self.output

    def respond(self, message):
        if not self.reply:
            return
        request = decode_frame(message.bytes())
        response = {"kind": "response", "id": request["id"], "ok": True, "result": {"api": 38}}
        if self.stale:
            self.input.messages.append(mido.Message("sysex", data=encode_frame(
                {**response, "id": "0" * 32})[1:-1]))
            self.input.messages.append(mido.Message("sysex", data=[0x7D, 12]))
        self.input.messages.append(mido.Message("sysex", data=encode_frame(response)[1:-1]))


@pytest.fixture
def client_factory(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    clients = []

    def create(midi=None, **overrides):
        config = Config(**{"request_port": "requests", "response_port": "responses",
                           "timeout": 0.1, "log_dir": tmp_path, **overrides})
        client = MidiClient(config, midi or FakeBackend())
        clients.append(client)
        return client

    yield create
    for client in clients:
        client.close()


def test_midi_roundtrip_ignores_stale_and_malformed(client_factory):
    client = client_factory(FakeBackend(stale=True))
    assert client.request("capabilities") == {"api": 38}


def test_timeout_bounded_and_no_automatic_resend(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    start = time.monotonic()
    with pytest.raises(BridgeError, match="Outcome unknown") as exc:
        client.request("play")
    assert exc.value.code == "timeout"
    assert time.monotonic() - start < 0.75
    assert len(midi.output.messages) == 1


def test_ports_are_exact_not_substrings(client_factory):
    client = client_factory(request_port="request")
    with pytest.raises(BridgeError) as exc:
        client.request("capabilities")
    assert exc.value.code == "port_missing"


def test_second_client_cannot_consume_first_clients_responses(client_factory):
    first = client_factory()
    second = client_factory()
    first.request("capabilities")
    with pytest.raises(BridgeError) as exc:
        second.request("capabilities")
    assert exc.value.code == "bridge_in_use"
    first.close()
    assert second.request("capabilities") == {"api": 38}


def test_partial_open_failure_releases_port_and_lease(client_factory):
    midi = FakeBackend()
    midi.open_output = lambda _: (_ for _ in ()).throw(OSError("disconnected"))
    first = client_factory(midi)
    with pytest.raises(BridgeError) as exc:
        first.request("state")
    assert exc.value.code == "midi_io_error"
    assert midi.input.closed
    assert client_factory().request("capabilities") == {"api": 38}


@pytest.mark.parametrize("timeout", [-1, 0, 11, float("nan"), float("inf")])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        Config(timeout=timeout)


def test_same_port_rejected():
    with pytest.raises(ValueError):
        Config(request_port="same", response_port="same")


def test_timeout_releases_handles_and_sticky_unknown_survives_read_reconnect(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    status = client.connection_status()
    assert not status["ports_open"] and not status["lease_owned"]
    assert midi.input.closed and midi.output.closed
    assert status["last_write"]["outcome"] == "unknown"
    assert status["uncertain_total"] == 1
    second = client_factory()
    assert second.request("state") == {"api": 38}
    second.close()


def test_reconnect_only_reads_and_preserves_uncertainty(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    unknown = client.connection_status()["uncertain_writes"]
    midi.reply = True
    reply = client.reconnect()
    assert reply["available"] and reply["daw_writes"] == 0
    assert reply["connection"]["uncertain_writes"] == unknown
    assert [decode_frame(m.bytes())["op"] for m in midi.output.messages] == [
        "play", "capabilities", "state"]
    # A caller cannot mutate diagnostic state through the returned object.
    reply["connection"]["uncertain_writes"].clear()
    assert client.connection_status()["uncertain_total"] == 1
    assert len(client.connection_status()["uncertain_writes"]) == 1


def test_slow_open_does_not_send_expired_write(client_factory):
    midi = FakeBackend()
    open_output = midi.open_output

    def slow_open(name):
        time.sleep(0.12)
        return open_output(name)

    midi.open_output = slow_open
    client = client_factory(midi)
    with pytest.raises(BridgeError, match="request not sent"):
        client.request("play")
    status = client.connection_status()
    assert not midi.output.messages
    assert status["last_write"]["outcome"] == "not_sent"
    assert not status["uncertain_writes"] and not status["lease_owned"]


@pytest.mark.parametrize("response_error", [[], {"code": 1, "message": "bad"}, None])
def test_malformed_error_is_unknown_and_disconnects(client_factory, response_error):
    midi = FakeBackend()

    def malformed(message):
        request = decode_frame(message.bytes())
        reply = {"kind": "response", "id": request["id"], "ok": False,
                 "error": response_error}
        midi.input.messages.append(mido.Message("sysex", data=encode_frame(reply)[1:-1]))

    midi.output.on_send = malformed
    client = client_factory(midi)
    with pytest.raises(BridgeError) as exc:
        client.request("play")
    assert exc.value.code == "invalid_response"
    assert client.connection_status()["last_write"]["outcome"] == "unknown"
    assert not client.connection_status()["lease_owned"]


@pytest.mark.parametrize("code,outcome", [
    ("verification_failed", "unknown"), ("project_changed", "unknown"),
    ("fl_api_error", "unknown"), ("conflict", "unknown"), ("expired", "rejected"),
    ("unsupported", "unknown"), ("invalid_index", "unknown")])
def test_write_errors_classified_conservatively(client_factory, code, outcome):
    midi = FakeBackend()

    def rejected(message):
        request = decode_frame(message.bytes())
        reply = {"kind": "response", "id": request["id"], "ok": False,
                 "error": {"code": code, "message": "test"}}
        midi.input.messages.append(mido.Message("sysex", data=encode_frame(reply)[1:-1]))

    midi.output.on_send = rejected
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    assert client.connection_status()["last_write"]["outcome"] == outcome


def test_send_failure_is_unknown_and_releases_lease(client_factory):
    midi = FakeBackend()
    midi.output.on_send = lambda _: (_ for _ in ()).throw(OSError("driver lost"))
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    status = client.connection_status()
    assert status["last_write"]["outcome"] == "unknown"
    assert not status["lease_owned"]
    assert client_factory().request("state") == {"api": 38}


def test_status_offline_sends_nothing_and_reconnect_failure_releases_lease(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    assert client.connection_status()["last_request"] is None
    assert not midi.output.messages
    result = client.reconnect()
    assert not result["available"] and result["error"]["code"] == "timeout"
    assert not result["connection"]["lease_owned"]
    assert not result["connection"]["uncertain_writes"]


def test_unknown_history_bounded_without_losing_total_or_replaying(client_factory):
    midi = FakeBackend()
    midi.output.on_send = lambda _: (_ for _ in ()).throw(OSError("driver failure"))
    client = client_factory(midi)
    for _ in range(20):
        with pytest.raises(BridgeError):
            client.request("play")
    status = client.connection_status()
    assert status["uncertain_total"] == 20 and len(status["uncertain_writes"]) == 16
    assert len(midi.output.messages) == 20


def test_late_reply_after_timeout_cannot_resolve_unknown_write(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    prior = decode_frame(midi.output.messages[0].bytes())
    stale = {"kind": "response", "id": prior["id"], "ok": True,
             "result": {"old_write": True}}
    midi.input.messages.append(mido.Message("sysex", data=encode_frame(stale)[1:-1]))
    midi.reply = True
    assert client.request("state") == {"api": 38}
    status = client.connection_status()
    assert status["last_write"]["id"] == prior["id"]
    assert status["last_write"]["outcome"] == "unknown" and status["uncertain_total"] == 1
    assert [decode_frame(m.bytes())["op"] for m in midi.output.messages] == ["play", "state"]


def test_same_client_threads_serialize_without_consuming_each_others_reply(client_factory):
    midi = FakeBackend()
    respond = midi.respond

    def delayed(message):
        time.sleep(0.02)
        respond(message)

    midi.output.on_send = delayed
    client = client_factory(midi)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(client.request, ["capabilities", "state"]))
    assert results == [{"api": 38}, {"api": 38}]
    assert len({decode_frame(m.bytes())["id"] for m in midi.output.messages}) == 2
    assert client.connection_status()["uncertain_total"] == 0


def test_disconnect_releases_only_own_lease_and_keeps_unknowns(client_factory):
    midi = FakeBackend(reply=False)
    client = client_factory(midi)
    with pytest.raises(BridgeError):
        client.request("play")
    midi.reply = True
    assert client.reconnect()["available"]
    sends = len(midi.output.messages)
    disconnected = client.disconnect()
    assert disconnected["disconnected"] and disconnected["daw_writes"] == 0
    assert not disconnected["connection"]["lease_owned"]
    assert disconnected["connection"]["uncertain_total"] == 1
    assert len(midi.output.messages) == sends
    other = client_factory()
    other.request("state")
    client.disconnect()  # Cannot release the other client's lease.
    with pytest.raises(BridgeError) as exc:
        client.request("state")
    assert exc.value.code == "bridge_in_use"
