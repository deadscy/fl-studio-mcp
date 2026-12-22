"""Small deterministic plugin model; never substituted for a failed live host."""

from types import SimpleNamespace


def attach_plugin_simulation(client):
    client.plugin_values = {
        (0, -1): {
            "name": "Sim instrument",
            "user_name": "Sim instrument",
            "id": 10,
            "params": [{"name": "Tone", "value": 0.5}, {"name": "Level", "value": 0.25}],
        },
        (1, 0): {
            "name": "Sim effect",
            "user_name": "Sim effect",
            "id": 20,
            "params": [{"name": "Gain", "value": 0.5}],
        },
    }
    client.plugin_open_calls = []
    values = client.plugin_values

    def parameter(p, i, s, g=True):
        assert g is True
        return values[i, s]["params"][p]

    def put(v, p, i, s=-1, pickup=0, g=False):
        assert g is True and pickup == 0
        parameter(p, i, s, g)["value"] = v

    client.controller.plugins = SimpleNamespace(
        isValid=lambda i, s=-1, g=False: (i, s) in values,
        getPluginName=lambda i, s=-1, user=0, g=False: values[i, s][
            "user_name" if user else "name"
        ],
        getParamCount=lambda i, s=-1, g=False: len(values[i, s]["params"]),
        getParamName=lambda p, i, s=-1, g=False: parameter(p, i, s, g)["name"],
        getParamValue=lambda p, i, s=-1, g=False: parameter(p, i, s, g)["value"],
        getParamValueString=lambda p, i, s=-1, g=False: str(parameter(p, i, s, g)["value"]),
        setParamValue=put,
    )
    c, m, midi = client.controller.channels, client.controller.mixer, client.controller.midi
    c.showEditor = lambda i, value=1, g=False: client.plugin_open_calls.append((i, -1))
    c.focusEditor = lambda i, g=False: None
    m.focusEditor = lambda i, s: client.plugin_open_calls.append((i, s))
    m.getTrackPluginId = lambda i, s: values[i, s]["id"]
    m.getTrackPeaks = lambda i, mode: 0.125 if client.playing else 0.0
    midi.PEAK_L, midi.PEAK_R = 0, 1
