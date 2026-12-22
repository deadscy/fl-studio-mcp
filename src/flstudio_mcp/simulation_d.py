"""Stage-D model used ONLY by the explicitly selected simulation backend and tests."""

import copy
from types import SimpleNamespace


def attach_workflow_simulation(client):
    controller = client.controller
    for i, row in enumerate(client.channel_values):
        row.update(
            name="Simulated channel" if i == 0 else "Channel " + str(i),
            color=-10721942,
            route=0,
            solo=False,
        )
    for i, row in enumerate(client.mixer_values):
        row.update(name="Master" if i == 0 else "Insert " + str(i), color=-12037802, solo=False)
    client.pattern_values = {1: {"name": "Simulated pattern", "color": -12037802}}
    client.current_pattern = 1
    client.selected_channel = 0
    client.grid = {}
    client.routes = {(1, 0): 1.0}

    def pattern(i):
        return client.pattern_values.get(i, {"name": "Pattern " + str(i), "color": -12037802})

    def change_pattern(i, **values):
        client.pattern_values.setdefault(i, pattern(i).copy()).update(values)
        if values.get("name") == "":
            client.pattern_values.pop(i, None)

    def solo(rows, i, value):
        rows[i]["solo"] = bool(value)
        for j, row in enumerate(rows):
            row["mute"] = bool(value) and i != j

    c, m, p = controller.channels, controller.mixer, controller.patterns
    c.channelCount = lambda global_count=0: len(client.channel_values)
    c.getChannelName = lambda i, use_global=False: client.channel_values[i]["name"]
    c.setChannelName = lambda i, v, use_global=False: client.channel_values[i].update(name=v)
    c.getChannelColor = lambda i, use_global=False: client.channel_values[i]["color"]
    c.setChannelColor = lambda i, v, use_global=False: client.channel_values[i].update(color=v)
    c.getTargetFxTrack = lambda i, use_global=False: client.channel_values[i]["route"]
    c.setTargetFxTrack = lambda i, v, use_global=False: client.channel_values[i].update(route=v)
    c.isChannelSolo = lambda i, use_global=False: client.channel_values[i]["solo"]
    c.soloChannel = lambda i, v=-1, use_global=False: solo(client.channel_values, i, v)
    c.isGridBitAssigned = lambda i, use_global=False: True
    c.getGridBit = lambda i, pos, use_global=False: client.grid.get(
        (client.current_pattern, i, pos), 0
    )
    c.setGridBit = lambda i, pos, v, use_global=False: client.grid.update(
        {(client.current_pattern, i, pos): v}
    )
    c.getRecEventId = lambda i, use_global=False: i * 65536
    c.selectOneChannel = lambda i, use_global=False: setattr(client, "selected_channel", i)
    c.channelNumber = lambda: client.selected_channel
    m.getTrackCount = lambda: len(client.mixer_values) - 1
    m.getTrackName = lambda i: client.mixer_values[i]["name"]
    m.setTrackName = lambda i, v: client.mixer_values[i].update(name=v)
    m.getTrackColor = lambda i: client.mixer_values[i]["color"]
    m.setTrackColor = lambda i, v: client.mixer_values[i].update(color=v)
    m.isTrackSolo = lambda i: client.mixer_values[i]["solo"]
    m.soloTrack = lambda i, v=-1: solo(client.mixer_values, i, v)
    m.getRouteSendActive = lambda i, j: (i, j) in client.routes

    def route_level(i, j):
        if (i, j) not in client.routes:
            raise RuntimeError("Index out of range")
        return client.routes[i, j]

    m.getRouteToLevel = route_level

    def set_route(i, j, value, update=False):
        if value:
            client.routes.setdefault((i, j), 1.0)
        else:
            client.routes.pop((i, j), None)

    m.setRouteTo = set_route
    m.setRouteToLevel = lambda i, j, v: client.routes.update({(i, j): v})
    m.afterRoutingChanged = lambda: None
    p.getPatternName = lambda i: pattern(i)["name"]
    p.getPatternColor = lambda i: pattern(i)["color"]
    p.setPatternName = lambda i, v: change_pattern(i, name=v)
    p.setPatternColor = lambda i, v: change_pattern(i, color=v)
    p.isPatternDefault = lambda i: i not in client.pattern_values
    p.getPatternLength = lambda i: 16
    p.patternNumber = lambda: client.current_pattern
    p.jumpToPattern = lambda i: setattr(client, "current_pattern", i)

    def clone(source, destination):
        client.pattern_values[destination] = copy.deepcopy(pattern(source))
        for (pat, channel, position), value in list(client.grid.items()):
            if pat == source:
                client.grid[destination, channel, position] = value

    p.clonePattern = clone
    controller.midi = SimpleNamespace(REC_Chan_PianoRoll=16384, EE_PR=1, widPianoRoll=3)
    controller.ui = SimpleNamespace(
        openEventEditor=lambda *args: None,
        showWindow=lambda *args: None,
        setFocused=lambda *args: None,
        getVisible=lambda *args: True,
        getFocusedFormCaption=lambda: "Piano roll - Simulated channel",
        getFocusedFormID=lambda: 3,
    )
