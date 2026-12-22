import ast
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import BridgeError
from flstudio_mcp.file_client import FileClient
from flstudio_mcp.file_experiment import (
    experimental_source,
    install_experiment,
    uninstall_experiment,
    write_config,
)
from flstudio_mcp.file_runtime import FileHost, file_bytes, file_json
from flstudio_mcp.simulation import SimulatedClient
from flstudio_mcp.storage import atomic_write


def envelope(host, op="state", args=None, identity="a" * 32, expiry=None):
    return {
        "protocol": 1,
        "session": host.session,
        "request": {
            "kind": "request",
            "id": identity,
            "op": op,
            "args": args or {},
            "expires_at": time.time() + 2 if expiry is None else expiry,
        },
    }


@pytest.fixture
def host(tmp_path):
    runtime = SimulatedClient().controller
    runtime.channels.setChannelPan = Mock(wraps=runtime.channels.setChannelPan)
    return FileHost(tmp_path, runtime, allow_writes=True)


def pan_args():
    return {"index": 0, "expected_name": "Simulated channel", "expected_value": 0.0, "value": -0.25}


@contextmanager
def pumping(host):
    host.heartbeat(force=True)
    stop = threading.Event()

    def run():
        while not stop.wait(0.005):
            host.tick()

    worker = threading.Thread(target=run)
    worker.start()
    try:
        yield host
    finally:
        stop.set()
        worker.join(timeout=1)
        assert not worker.is_alive()


@pytest.mark.parametrize(
    "raw",
    [
        b"[]",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"x":Infinity}',
        b'{"x":1e999}',
        b"x" * 32769,
        b'{"partial":',
    ],
    ids=["array", "duplicate", "nan", "infinity", "overflow", "oversized", "partial"],
)
def test_file_wire_rejects_ambiguous_partial_and_oversized_messages(raw):
    with pytest.raises((ValueError, UnicodeError)):
        file_json(raw)


def test_client_read_deferred_pan_and_restore_share_existing_guards(host):
    host.runtime.defer_verification = True
    with pumping(host):
        client = FileClient(host.root, allow_writes=True)
        try:
            assert client.request("state")["playing"] is False
            edit = client.request("set_channel_pan", pan_args())
            assert edit["verified"] and edit["observed_value"] == -0.25
            assert (
                client.request("list_channels", {"start": 0, "limit": 1})["items"][0]["pan"]
                == -0.25
            )
            restored = client.request("revert_edit", {"edit_id": edit["edit_id"]})
            assert restored["observed_value"] == 0
            assert not client.connection_status()["pending_write"]
            assert client.connection_status()["backend"] == "file_experimental"
            assert not client.connection_status()["ports_open"]
        finally:
            client.close()
    assert host.runtime.channels.setChannelPan.call_count == 2


def test_duplicate_and_collision_do_not_dispatch_a_second_setter(host):
    req = envelope(host, "set_channel_pan", pan_args())
    host.process(req)
    host.process(req)
    host.process({**req, "request": {**req["request"], "args": {**pan_args(), "value": 0.25}}})
    assert host.read("response.json")["response"]["error"]["code"] == "id_collision"
    host.runtime.channels.setChannelPan.assert_called_once()


@pytest.mark.parametrize("case", ["expired", "session", "disabled", "playing", "recording"])
def test_host_gates_precede_setter(host, case):
    req = envelope(host, "set_channel_pan", pan_args())
    if case == "expired":
        req["request"]["expires_at"] = time.time() - 1
        with pytest.raises(BridgeError):
            host.process(req)
    else:
        if case == "session":
            req["session"] = "f" * 32
        elif case == "disabled":
            host.allow_writes = False
        else:
            setattr(host.runtime.transport, "is" + case.title(), lambda: True)
        host.process(req)
    host.runtime.channels.setChannelPan.assert_not_called()


def test_partial_request_and_old_response_are_not_execution_or_success(host):
    (Path(host.root) / "request.json").write_bytes(b'{"request":')
    host.tick()
    assert host.error == "JSONDecodeError"
    host.runtime.channels.setChannelPan.assert_not_called()
    atomic_write(
        Path(host.root) / "response.json",
        file_bytes(
            {
                "protocol": 1,
                "session": host.session,
                "response": {
                    "kind": "response",
                    "id": "f" * 32,
                    "ok": True,
                    "result": {"wrong": True},
                },
            }
        ),
    )
    with pumping(host):
        client = FileClient(host.root)
        try:
            assert "wrong" not in client.request("state")
        finally:
            client.close()


def test_durable_host_intent_failure_prevents_setter(host, monkeypatch):
    original = host.write

    def fail_intent(name, value, durable=False):
        if name == "inflight.json":
            raise OSError("disk full")
        return original(name, value, durable)

    monkeypatch.setattr(host, "write", fail_intent)
    with pytest.raises(OSError):
        host.process(envelope(host, "set_channel_pan", pan_args()))
    host.runtime.channels.setChannelPan.assert_not_called()


def test_ledger_does_not_evict_unexpired_ids_to_reexecute_a_write(host):
    now = time.time()
    host.now = host.runtime.now = lambda: now
    req = envelope(host, "set_channel_pan", pan_args())
    host.process(req)
    for i in range(300):
        host.process(envelope(host, identity=f"{i + 1:032x}"))
    host.process(req)
    host.runtime.channels.setChannelPan.assert_called_once()
    assert len(host.seen) == 256


def test_project_reload_changes_session_and_invalidates_receipts(host):
    req = envelope(host, "set_channel_pan", pan_args())
    host.process(req)
    assert host.runtime.edits
    prior = host.session
    host.project_load(0)
    assert host.session != prior and not host.runtime.edits
    host.process(req)
    assert host.read("response.json")["response"]["error"]["code"] == "session_changed"
    host.runtime.channels.setChannelPan.assert_called_once()


def test_one_client_lease_and_reconnect_never_replay(host):
    with pumping(host):
        first, second = FileClient(host.root), FileClient(host.root)
        try:
            first.request("state")
            with pytest.raises(BridgeError, match="Another client"):
                second.request("state")
            first.close()
            assert second.reconnect()["available"]
            assert second.disconnect()["daw_writes"] == 0
        finally:
            first.close()
            second.close()
    host.runtime.channels.setChannelPan.assert_not_called()


def test_lost_write_reply_remains_unknown_across_client_restart(host, monkeypatch):
    with pumping(host):
        client = FileClient(host.root, timeout=0.12, allow_writes=True)
        original = client.read
        monkeypatch.setattr(
            client, "read", lambda name: None if name == "response.json" else original(name)
        )
        with pytest.raises(BridgeError, match="outcome unknown"):
            client.request("set_channel_pan", pan_args())
        assert client.connection_status()["last_write"]["outcome"] == "unknown"
        client.close()
        second = FileClient(host.root, allow_writes=True)
        try:
            assert second.reconnect()["available"]
            assert second.connection_status()["pending_write"]
            with pytest.raises(BridgeError, match="manual review"):
                second.request("set_channel_pan", {**pan_args(), "expected_value": -0.25})
        finally:
            second.close()
    host.runtime.channels.setChannelPan.assert_called_once()


@pytest.mark.parametrize("change", ["stale", "stopped", "future", "bool_protocol"])
def test_bad_heartbeat_fails_before_publication(host, change):
    host.heartbeat(force=True)
    beat = host.read("heartbeat.json")
    beat.update(
        {"at": time.time() - 3}
        if change == "stale"
        else {"active": False}
        if change == "stopped"
        else {"at": time.time() + 10}
        if change == "future"
        else {"protocol": True}
    )
    host.write("heartbeat.json", beat)
    client = FileClient(host.root)
    with pytest.raises(BridgeError):
        client.request("state")
    assert not (Path(host.root) / "request.json").exists()
    client.close()


def test_review_pending_is_explicit_read_only_and_preserves_conflicts(host):
    pending = envelope(host, "set_channel_pan", pan_args())["request"]
    host.write("pending-write.json", {"request": pending, "outcome": "unknown"})
    with pumping(host):
        client = FileClient(host.root)
        try:
            with pytest.raises(BridgeError, match="observation differs"):
                client.review_pending(pending["id"], 0, "Wrong", 0.0, "Inspect fixture")
            assert client.connection_status()["pending_write"]
            result = client.review_pending(
                pending["id"],
                0,
                "Simulated channel",
                0.0,
                "Operator observed test target and unchanged pan",
            )
            assert result["daw_writes"] == 0 and not result["replayed"]
            assert Path(result["archive"]).exists()
            assert not client.connection_status()["pending_write"]
        finally:
            client.close()
    host.runtime.channels.setChannelPan.assert_not_called()


def test_review_rejects_path_ids_before_acquiring_mailbox(host):
    client = FileClient(host.root)
    with pytest.raises(ValueError):
        client.review_pending("../outside", 0, "Simulated channel", 0, "Review")
    assert not client._lease.is_locked


def test_session_change_before_reply_keeps_unknown_write_block(host, monkeypatch):
    host.heartbeat(force=True)
    client = FileClient(host.root, allow_writes=True)
    original = client.heartbeat
    calls = []

    def changed_session():
        value = original()
        calls.append(True)
        return value if len(calls) == 1 else {**value, "session": "f" * 32}

    monkeypatch.setattr(client, "heartbeat", changed_session)
    with pytest.raises(BridgeError, match="changed while waiting"):
        client.request("set_channel_pan", pan_args())
    assert client.connection_status()["pending_write"]
    assert client.connection_status()["last_write"]["outcome"] == "unknown"
    assert not client._lease.is_locked
    host.runtime.channels.setChannelPan.assert_not_called()


def test_install_isolated_idempotent_and_preserves_modified_script(tmp_path):
    hardware = tmp_path / "Hardware"
    hardware.mkdir()
    normal = hardware / "FLMCPPhaseA"
    normal.mkdir()
    (normal / "keep.py").write_bytes(b"existing")
    ipc = tmp_path / "cầu nối thử"
    result = install_experiment(hardware, ipc)
    source = Path(result["installed"])
    assert not install_experiment(hardware, ipc)["changed"]
    code = source.read_text(encoding="utf-8")
    assert code.splitlines()[0] == "# name=FL MCP File I1 (experimental)"
    ast.parse(code)
    assert "from ." not in code
    assert "def OnSysEx(" not in code and "midiOutSysex(" not in code
    assert (normal / "keep.py").read_bytes() == b"existing"
    source.write_bytes(b"modified")
    with pytest.raises(ValueError, match="modified"):
        install_experiment(hardware, ipc)
    assert source.read_bytes() == b"modified"


def test_generated_callbacks_and_unicode_binary_io_run_outside_fl(host):
    code = experimental_source(host.root)
    namespace = {}
    exec(compile(code, "generated-controller", "exec"), namespace)
    namespace["_file_host"] = host
    old = host.session
    namespace["OnProjectLoad"](0)
    namespace["OnIdle"]()
    assert host.session != old
    result = host.probe_io()
    assert result["observations"]["bytes_binary"]["roundtrip"]
    namespace["OnDeInit"]()
    assert host.read("heartbeat.json")["active"] is False


def test_uninstall_refuses_active_pending_modified_and_preserves_data(tmp_path):
    hardware, ipc = tmp_path / "Hardware", tmp_path / "ipc"
    hardware.mkdir()
    result = install_experiment(hardware, ipc)
    source = Path(result["installed"])
    original = source.read_bytes()
    host = FileHost(ipc, SimulatedClient().controller)
    host.heartbeat(force=True)
    with pytest.raises(ValueError, match="Deselect"):
        uninstall_experiment(hardware, ipc)
    host.close()
    host.write("pending-write.json", {"outcome": "unknown"})
    with pytest.raises(ValueError, match="Pending"):
        uninstall_experiment(hardware, ipc)
    (ipc / "pending-write.json").unlink()
    source.write_bytes(b"modified")
    with pytest.raises(ValueError, match="modified"):
        uninstall_experiment(hardware, ipc)
    source.write_bytes(original)
    other = source.parent / "user.py"
    other.write_bytes(b"keep")
    removed = uninstall_experiment(hardware, ipc)
    assert Path(removed["backup"]).read_bytes() == original
    assert not source.exists() and other.read_bytes() == b"keep"
    assert (ipc / "heartbeat.json").exists()


def test_config_is_separate_read_only_and_never_overwrites(host, tmp_path):
    import sys

    output = tmp_path / "file-config.json"
    result = write_config(host.root, sys.executable, output)
    assert not result["writes_enabled"]
    config = file_json(output.read_bytes())["mcpServers"]["flstudio-file-i1"]
    assert config["args"][-1] == "serve"
    assert "--allow-test-writes" not in config["args"]
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        write_config(host.root, sys.executable, output, True)
    assert output.read_bytes() == before
