from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import Controller


@pytest.fixture
def daw():
    state = {"playing": False, "recording": False, "bpm": 120.0, "safe": True, "api": 38}
    general = SimpleNamespace(getVersion=lambda: state["api"], safeToEdit=lambda: state["safe"])
    transport = SimpleNamespace(
        isPlaying=lambda: state["playing"], isRecording=lambda: state["recording"],
        getLoopMode=lambda: 1, getSongPos=lambda: 0.25,
        start=Mock(side_effect=lambda: state.update(playing=True)),
        stop=Mock(side_effect=lambda: state.update(playing=False)))
    mixer = SimpleNamespace(
        getCurrentTempo=Mock(side_effect=lambda as_int=0: state["bpm"] if as_int
                             else round(state["bpm"] * 1000)),
        setCurrentTempo=Mock(side_effect=lambda bpm, as_int=0: state.update(
            bpm=bpm if as_int else bpm / 1000)))
    return SimpleNamespace(state=state, general=general, transport=transport, mixer=mixer,
                           controller=Controller(general, transport, mixer, now=lambda: 100))


def request(op="state", args=None, identity="a" * 32, expiry=105):
    return {"kind": "request", "id": identity, "op": op, "args": {} if args is None else args,
            "expires_at": expiry}
