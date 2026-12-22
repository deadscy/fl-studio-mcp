import copy
from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import encode_frame
from flstudio_mcp.installer import controller_source
from flstudio_mcp.simulation import SimulatedClient

from .conftest import request


@pytest.fixture
def plugin():
    client = SimulatedClient()
    client.controller.now = lambda: 100
    serial = 0

    def call(op, args=None, error=False):
        nonlocal serial
        serial += 1
        response = client.controller.handle(request(op, args, identity=f"{serial:032x}"))
        if error:
            return response
        assert response["ok"], response
        return response["result"]

    client.call = call
    return client


@pytest.mark.parametrize("scope,index,slot", [("channel", 0, -1), ("mixer", 1, 0)])
def test_metadata_parameters_explicit_indices_and_restore(plugin, scope, index, slot):
    ref = dict(scope=scope, index=index, slot=slot)
    info = plugin.call("read_plugin", ref)
    page = plugin.call(
        "list_plugin_params", dict(**ref, start=0, limit=1, expected_token=info["token"])
    )
    assert page["returned"] == 1 and page["items"][0]["value"] == 0.5
    before = plugin.call("read_plugin_param", dict(**ref, parameter=0))
    changed = plugin.call(
        "set_plugin_param", dict(**ref, parameter=0, value=0.625, expected_token=before["token"])
    )
    assert changed["verified"] and changed["state"]["value"] == 0.625
    assert plugin.call("read_plugin_param", dict(**ref, parameter=0))["state"] == changed["state"]
    restored = plugin.call("revert_edit", {"edit_id": changed["edit_id"]})
    assert restored["state"] == before["state"] and restored["edit_id"] is None
    assert changed["edit_id"] not in plugin.controller.edits


def test_absent_or_inaccessible_plugin_does_not_call_metadata_getter(plugin):
    put = plugin.controller.plugins.getPluginName = Mock(side_effect=RuntimeError("empty"))
    result = plugin.call("read_plugin", dict(scope="mixer", index=1, slot=9))
    assert result["state"]["valid"] is False
    put.assert_not_called()
    error = plugin.call(
        "read_plugin_param", dict(scope="mixer", index=1, slot=9, parameter=0), True
    )
    assert error["error"]["code"] == "plugin_unavailable"


def test_optional_display_error_is_null(plugin):
    plugin.controller.plugins.getParamValueString = Mock(side_effect=RuntimeError("unsupported"))
    result = plugin.call("read_plugin_param", dict(scope="channel", index=0, slot=-1, parameter=0))
    assert result["display"] is None and result["state"]["value"] == 0.5


@pytest.mark.parametrize("raw", [-1.25, 1.25])
def test_legacy_preset_out_of_range_value_remains_visible_and_cannot_be_written(plugin, raw):
    plugin.plugin_values[0, -1]["params"][0]["value"] = raw
    ref = dict(scope="channel", index=0, slot=-1)
    info = plugin.call("read_plugin", ref)
    page = plugin.call(
        "list_plugin_params", dict(**ref, start=0, limit=16, expected_token=info["token"])
    )
    assert page["returned"] == 2 and page["next_start"] is None
    row = page["items"][0]
    assert row["value"] is None and row["raw_value"] == raw and row["writable"] is False
    assert page["items"][1]["value"] == 0.25
    before = plugin.call("read_plugin_param", dict(**ref, parameter=0))
    assert before["state"]["raw_value"] == raw
    put = plugin.controller.plugins.setParamValue = Mock()
    error = plugin.call(
        "set_plugin_param",
        dict(**ref, parameter=0, value=0.5, expected_token=before["token"]),
        True,
    )
    assert error["error"]["code"] == "invalid_state"
    put.assert_not_called()


def test_stale_token_on_replacement_rename_reorder_and_project_epoch(plugin):
    ref = dict(scope="channel", index=0, slot=-1, parameter=0)
    before = plugin.call("read_plugin_param", ref)
    plugin.plugin_values[0, -1]["name"] = "Replacement"
    error = plugin.call(
        "set_plugin_param", dict(**ref, value=0.625, expected_token=before["token"]), True
    )
    assert error["error"]["code"] == "conflict"
    assert plugin.plugin_values[0, -1]["params"][0]["value"] == 0.5
    current = plugin.call("read_plugin_param", ref)
    plugin.controller.workflow_epoch += 1
    assert (
        plugin.call(
            "set_plugin_param", dict(**ref, value=0.625, expected_token=current["token"]), True
        )["error"]["code"]
        == "conflict"
    )


def test_human_parameter_edit_blocks_receipt_restore(plugin):
    ref = dict(scope="channel", index=0, slot=-1, parameter=0)
    before = plugin.call("read_plugin_param", ref)
    edit = plugin.call("set_plugin_param", dict(**ref, value=0.625, expected_token=before["token"]))
    plugin.plugin_values[0, -1]["params"][0]["value"] = 0.75
    assert (
        plugin.call("revert_edit", dict(edit_id=edit["edit_id"]), True)["error"]["code"]
        == "conflict"
    )
    assert plugin.plugin_values[0, -1]["params"][0]["value"] == 0.75


@pytest.mark.parametrize("guard", ["playing", "recording", "busy"])
def test_edit_guards_before_setter(plugin, guard):
    ref = dict(scope="channel", index=0, slot=-1, parameter=0)
    before = plugin.call("read_plugin_param", ref)
    put = plugin.controller.plugins.setParamValue = Mock()
    if guard == "playing":
        plugin.playing = True
    elif guard == "recording":
        plugin.controller.transport.isRecording = lambda: True
    else:
        plugin.controller.general.safeToEdit = lambda: False
    result = plugin.call(
        "set_plugin_param", dict(**ref, value=0.625, expected_token=before["token"]), True
    )
    assert result["error"]["code"] == guard
    put.assert_not_called()


def test_deferred_write_once_and_timeout_has_no_receipt(plugin):
    daw = plugin.controller
    daw.defer_verification = True
    before = plugin.call("read_plugin_param", dict(scope="channel", index=0, slot=-1, parameter=0))
    daw.plugins.setParamValue = Mock()  # host ignores or quantizes requested value
    req = request(
        "set_plugin_param",
        dict(
            scope="channel",
            index=0,
            slot=-1,
            parameter=0,
            value=0.625,
            expected_token=before["token"],
        ),
        identity="f" * 32,
    )
    assert daw.handle(req) is None and daw.handle(req) is None
    assert daw.flush_pending() is None and not daw.edits
    daw.now = lambda: 101
    result = daw.flush_pending()
    assert result["error"]["code"] == "verification_failed" and not daw.edits
    assert daw.handle(req) == result and daw.plugins.setParamValue.call_count == 1


def test_deferred_success_and_noop_do_not_retry(plugin):
    daw = plugin.controller
    ref = dict(scope="channel", index=0, slot=-1, parameter=0)
    before = plugin.call("read_plugin_param", ref)
    put = Mock(wraps=daw.plugins.setParamValue)
    daw.plugins.setParamValue = put
    assert not plugin.call(
        "set_plugin_param", dict(**ref, value=0.5, expected_token=before["token"])
    )["changed"]
    put.assert_not_called()
    daw.defer_verification = True
    req = request(
        "set_plugin_param",
        dict(**ref, value=0.625, expected_token=before["token"]),
        identity="e" * 32,
    )
    assert daw.handle(req) is None and not daw.edits
    result = daw.flush_pending()
    assert result["ok"] and len(daw.edits) == 1 and put.call_count == 1
    assert daw.handle(req) == result


def test_oversized_unicode_preflight_and_pages(plugin):
    plugin.plugin_values[0, -1]["params"][0]["name"] = "界" * 100
    ref = dict(scope="channel", index=0, slot=-1)
    # A shorter read may fit while a receipt result would exceed the verified wire budget.
    state = plugin.controller.plugin_parameter(dict(**ref, parameter=0))
    before = copy.deepcopy(plugin.plugin_values)
    result = plugin.call(
        "set_plugin_param",
        dict(
            **ref, parameter=0, value=0.625, expected_token=plugin.controller.workflow_token(state)
        ),
        True,
    )
    assert result["error"]["code"] == "response_too_large" and plugin.plugin_values == before
    plugin.plugin_values[0, -1]["params"][0]["name"] = "界" * 200
    info = plugin.call("read_plugin", ref)
    error = plugin.call(
        "list_plugin_params", dict(**ref, start=0, limit=16, expected_token=info["token"]), True
    )
    assert error["error"]["code"] == "response_too_large"


def test_parameter_pages_follow_cursor_under_budget(plugin):
    plugin.plugin_values[0, -1]["params"] = [
        {"name": f"音量 {i}" * 3, "value": 0.5} for i in range(20)
    ]
    ref = dict(scope="channel", index=0, slot=-1)
    info = plugin.call("read_plugin", ref)
    cursor, items = 0, []
    while cursor is not None:
        result = plugin.call(
            "list_plugin_params", dict(**ref, start=cursor, limit=16, expected_token=info["token"])
        )
        assert len(encode_frame(dict(kind="response", id="0" * 32, ok=True, result=result))) <= 1024
        items.extend(result["items"])
        cursor = result["next_start"]
    assert [row["index"] for row in items] == list(range(20))


@pytest.mark.parametrize(
    "patch",
    [
        {"slot": True},
        {"index": -1},
        {"value": float("nan")},
        {"value": True},
        {"parameter": 65536},
        {"extra": 1},
    ],
)
def test_invalid_schema_never_writes(plugin, patch):
    args = dict(
        scope="channel", index=0, slot=-1, parameter=0, value=0.625, expected_token="0" * 64
    )
    put = plugin.controller.plugins.setParamValue = Mock()
    assert (
        plugin.call("set_plugin_param", {**args, **patch}, True)["error"]["code"]
        == "invalid_request"
    )
    put.assert_not_called()


def test_caps_budget_gating_and_standalone(plugin):
    response = plugin.call("capabilities", error=True)
    assert response["ok"] and len(encode_frame(response)) <= 1024
    extension = plugin.call("plugin_caps")
    assert extension["operations"]["set_plugin_param"] and not extension["policy"]["load_plugin"]
    del plugin.controller.plugins.setParamValue
    assert not plugin.call("plugin_caps")["operations"]["set_plugin_param"]
    namespace = {"__name__": "installed_test"}
    source = controller_source()
    assert b"from .plugin_runtime" not in source
    exec(compile(source, "installed.py", "exec"), namespace)
    assert "PluginMixin" in namespace


def test_open_and_meter_are_bounded_and_do_not_claim_audio_capture(plugin):
    ref = dict(scope="channel", index=0, slot=-1)
    info = plugin.call("read_plugin", ref)
    result = plugin.call("open_plugin", dict(**ref, expected_token=info["token"]))
    assert result["open_requested"] and not result["target_machine_verified"]
    assert plugin.plugin_open_calls == [(0, -1)]
    assert plugin.call("read_audio_levels", dict(index=0))["left"] == 0
    plugin.playing = True
    meter = plugin.call("read_audio_levels", dict(index=0))
    assert meter["left"] > 0 and not meter["audio_capture"]
