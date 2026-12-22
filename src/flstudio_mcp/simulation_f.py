"""Explicit test model for song controls, never an API fallback."""

from types import SimpleNamespace


def attach_arrangement_simulation(client):
    daw = client.controller
    client.song = {
        "mode": 1,
        "position": 0,
        "length": 3072,
        "changed": 0,
        "title": "Sim song",
        "selection_start": -1,
        "selection_end": -1,
    }
    song = client.song
    daw.general.getProjectTitle = lambda: song["title"]
    daw.general.getChangedFlag = lambda: song["changed"]
    daw.general.getRecPPQ = lambda: 96
    daw.general.getRecPPB = lambda: 384
    daw.midi.SONGLENGTH_MS, daw.midi.SONGLENGTH_ABSTICKS = 0, 2
    daw.transport.getLoopMode = lambda: song["mode"]
    daw.transport.setLoopMode = lambda: song.update(mode=1 - song["mode"])
    daw.transport.getSongPos = lambda mode=-1: (
        song["position"] if mode == 2 else song["position"] / max(1, song["length"])
    )
    daw.transport.setSongPos = lambda value, mode=-1: song.update(
        position=value if mode == 2 else value * song["length"]
    )
    daw.transport.getSongLength = lambda mode: (
        song["length"] if mode == 2 else song["length"] / 96 * 60000 / client.bpm
    )
    daw.arrangement = SimpleNamespace(
        selectionStart=lambda: song["selection_start"], selectionEnd=lambda: song["selection_end"]
    )
    daw.playlist = SimpleNamespace(
        getTrackName=lambda i: "Track " + str(i),
        getTrackColor=lambda i: -12037802,
        isTrackMuted=lambda i: False,
        isTrackSolo=lambda i: False,
    )
