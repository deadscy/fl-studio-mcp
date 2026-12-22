"""Explicit simulation for MCP integration tests and first-time client setup."""
from types import SimpleNamespace

from .controller import Controller


class SimulatedClient:
    def __init__(self):
        self.playing = False
        self.bpm = 120.0
        self.channel_values = [{"volume": 0.8, "pan": 0.0, "mute": False}]
        self.mixer_values = [{"volume": 0.8, "pan": 0.0, "mute": False} for _ in range(2)]
        self.controller = Controller(
            SimpleNamespace(getVersion=lambda: 38, safeToEdit=lambda: True),
            SimpleNamespace(isPlaying=lambda: self.playing, isRecording=lambda: False,
                            getLoopMode=lambda: 1, getSongPos=lambda: 0.0,
                            start=lambda: setattr(self, "playing", True),
                            stop=lambda: setattr(self, "playing", False)),
            SimpleNamespace(
                getCurrentTempo=lambda as_int=0: self.bpm if as_int else round(self.bpm * 1000),
                setCurrentTempo=lambda value, as_int=0: setattr(
                    self, "bpm", value if as_int else value / 1000),
                getTrackCount=lambda: 1, getTrackName=lambda index: ("Master", "Insert 1")[index],
                getTrackVolume=lambda index, mode=0: self.mixer_values[index]["volume"],
                getTrackPan=lambda index: self.mixer_values[index]["pan"],
                isTrackMuted=lambda index: self.mixer_values[index]["mute"],
                setTrackVolume=lambda index, value, pickup=0: self.mixer_values[index].update(
                    volume=value),
                setTrackPan=lambda index, value, pickup=0: self.mixer_values[index].update(
                    pan=value),
                muteTrack=lambda index, value: self.mixer_values[index].update(mute=bool(value))),
            channels=SimpleNamespace(
                channelCount=lambda global_count=0: 1,
                getChannelName=lambda index, use_global=False: "Simulated channel",
                getChannelVolume=lambda index, use_db=0, use_global=False: (
                    self.channel_values[index]["volume"]),
                getChannelPan=lambda index, use_global=False: self.channel_values[index]["pan"],
                isChannelMuted=lambda index, use_global=False: self.channel_values[index]["mute"],
                setChannelVolume=lambda index, value, pickup=0, use_global=False: (
                    self.channel_values[index].update(volume=value)),
                setChannelPan=lambda index, value, pickup=0, use_global=False: (
                    self.channel_values[index].update(pan=value)),
                muteChannel=lambda index, value, use_global=False: (
                    self.channel_values[index].update(mute=bool(value))),
                getTargetFxTrack=lambda index, use_global=False: 0),
            patterns=SimpleNamespace(patternMax=lambda: 999,
                                     isPatternDefault=lambda index: index != 1,
                                     patternNumber=lambda: 1,
                                     getPatternName=lambda index: "Simulated pattern"))
        from .simulation_d import attach_workflow_simulation

        attach_workflow_simulation(self)
        from .simulation_e import attach_plugin_simulation

        attach_plugin_simulation(self)
        from .simulation_f import attach_arrangement_simulation

        attach_arrangement_simulation(self)

    def request(self, op, args=None):
        return {**self.controller.execute(op, args or {}), "backend": "simulation"}

    def close(self):
        pass

    def connection_status(self):
        return {"backend": "simulation", "ports_open": False, "lease_owned": False,
                "live_verified_now": False, "automatic_retry": False, "uncertain_writes": []}

    def reconnect(self):
        return {"available": True, "backend": "simulation", "daw_writes": 0,
                "capabilities": self.request("capabilities"), "state": self.request("state"),
                "connection": self.connection_status(), "automatic_retry": False}

    def disconnect(self):
        return {"disconnected": True, "backend": "simulation", "daw_writes": 0,
                "connection": self.connection_status()}
