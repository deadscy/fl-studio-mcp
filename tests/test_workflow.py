import copy
from unittest.mock import Mock

import pytest

from flstudio_mcp.controller import encode_frame
from flstudio_mcp.installer import controller_source
from flstudio_mcp.simulation import SimulatedClient
from flstudio_mcp.simulation_d import attach_workflow_simulation

from .conftest import request


@pytest.fixture
def workflow():
    client = SimulatedClient()
    client.channel_values.append(copy.deepcopy(client.channel_values[0]))
    client.mixer_values.append(copy.deepcopy(client.mixer_values[1]))
    attach_workflow_simulation(client)
    client.controller.general.getVersion = lambda: 45
    client.controller.now = lambda: 100
    client.serial = 0

    def call(op, args=None, allow_error=False):
        client.serial += 1
        result = client.controller.handle(request(op, args, identity=f"{client.serial:032x}"))
        if not allow_error:
            assert result["ok"], result
            return result["result"]
        return result

    client.call = call
    return client


def target(client, scope, index):
    return client.call("read_target", dict(scope=scope, index=index))


@pytest.mark.parametrize("scope,index", [("channel", 0), ("mixer", 1), ("pattern", 1)])
@pytest.mark.parametrize(
    "operation,property,value",
    [("rename_target", "name", "D Nhịp thử"), ("color_target", "rgb", 0xF02060)],
)
def test_metadata_commit_readback_and_restore(workflow, scope, index, operation, property, value):
    before = target(workflow, scope, index)
    result = workflow.call(
        operation,
        dict(scope=scope, index=index, expected_token=before["token"], **{property: value}),
    )
    assert result["verified"] and result["changed"]
    assert target(workflow, scope, index)["state"] == result["state"]
    workflow.call("revert_edit", {"edit_id": result["edit_id"]})
    assert target(workflow, scope, index) == before


def test_token_guards_reload_project_epoch_and_stale_target(workflow):
    before = target(workflow, "channel", 0)
    args = dict(scope="channel", index=0, expected_token=before["token"], name="New")
    workflow.controller.workflow_epoch += 1
    assert workflow.call("rename_target", args, True)["error"]["code"] == "conflict"
    assert workflow.channel_values[0]["name"] == before["state"]["name"]


def test_metadata_noop_and_conflicting_restore(workflow):
    before = target(workflow, "channel", 0)
    args = dict(
        scope="channel", index=0, expected_token=before["token"], name=before["state"]["name"]
    )
    assert workflow.call("rename_target", args)["edit_id"] is None
    result = workflow.call("rename_target", {**args, "name": "New"})
    workflow.channel_values[0]["name"] = "Human edit"
    assert (
        workflow.call("revert_edit", {"edit_id": result["edit_id"]}, True)["error"]["code"]
        == "conflict"
    )
    assert workflow.channel_values[0]["name"] == "Human edit"


@pytest.mark.parametrize("scope,index", [("channel", 0), ("mixer", 1)])
def test_solo_restores_preexisting_mutes_and_refuses_existing_solo(workflow, scope, index):
    rows = workflow.channel_values if scope == "channel" else workflow.mixer_values
    rows[-1]["mute"] = True
    before = workflow.call("read_solo_bank", dict(scope=scope))
    result = workflow.call(
        "solo_target", dict(scope=scope, index=index, expected_token=before["token"])
    )
    current = workflow.call("read_solo_bank", dict(scope=scope))
    assert index in current["solo_indices"]
    assert (
        workflow.call(
            "solo_target", dict(scope=scope, index=index, expected_token=current["token"]), True
        )["error"]["code"]
        == "conflict"
    )
    workflow.call("revert_edit", {"edit_id": result["edit_id"]})
    assert workflow.call("read_solo_bank", dict(scope=scope)) == before


def test_channel_routing_destination_guard_and_restoration(workflow):
    before = target(workflow, "channel", 0)
    args = dict(
        index=0, destination=2, expected_destination_name="Wrong", expected_token=before["token"]
    )
    assert workflow.call("route_channel", args, True)["error"]["code"] == "conflict"
    result = workflow.call("route_channel", {**args, "expected_destination_name": "Insert 2"})
    assert result["state"]["target_mixer_index"] == 2
    workflow.call("revert_edit", {"edit_id": result["edit_id"]})
    assert target(workflow, "channel", 0) == before


def test_step_window_only_current_pattern_changes_and_restores(workflow):
    read_args = dict(channel=0, pattern=1, start=0, length=16)
    workflow.grid[1, 0, 20] = 1
    before = workflow.call("read_steps", read_args)
    steps = [i % 4 == 0 for i in range(16)]
    result = workflow.call(
        "write_steps",
        dict(channel=0, pattern=1, start=0, steps=steps, expected_token=before["token"]),
    )
    assert workflow.grid[1, 0, 20] == 1
    assert workflow.call("read_steps", read_args)["state"]["steps"] == steps
    workflow.current_pattern = 3
    assert (
        workflow.call("revert_edit", {"edit_id": result["edit_id"]}, True)["error"]["code"]
        == "conflict"
    )
    workflow.current_pattern = 1
    workflow.call("revert_edit", {"edit_id": result["edit_id"]})
    assert workflow.call("read_steps", read_args) == before


def test_step_mode_and_native_length_fail_closed(workflow):
    args = dict(channel=0, pattern=1, start=0, length=16)
    workflow.controller.channels.isGridBitAssigned = lambda *args: False
    before = workflow.call("read_steps", args)
    result = workflow.call(
        "write_steps",
        dict(channel=0, pattern=1, start=0, steps=[True] * 16, expected_token=before["token"]),
        True,
    )
    assert result["error"]["code"] == "unsupported" and not workflow.grid


def test_send_graph_feedback_guard_and_undo(workflow):
    args = dict(source=1, destination=2)
    before = workflow.call("read_mixer_route", args)
    result = workflow.call(
        "connect_mixer_route", dict(**args, level=1.0, expected_token=before["token"])
    )
    reverse = workflow.call("read_mixer_route", dict(source=2, destination=1))
    failure = workflow.call(
        "connect_mixer_route",
        dict(source=2, destination=1, level=1.0, expected_token=reverse["token"]),
        True,
    )
    assert failure["error"]["code"] == "conflict"
    workflow.call("revert_edit", {"edit_id": result["edit_id"]})
    assert workflow.call("read_mixer_route", args) == before


def test_create_metadata_reversal_clone_nondefault_destination_and_scope(workflow):
    before = target(workflow, "pattern", 8)
    created = workflow.call(
        "create_pattern", dict(index=8, name="D Test", expected_token=before["token"])
    )
    workflow.call("select_pattern", dict(index=8, expected_current=1, expected_name="D Test"))
    assert workflow.current_pattern == 8
    workflow.call("revert_edit", {"edit_id": created["edit_id"]})
    assert target(workflow, "pattern", 8) == before
    source, dest = target(workflow, "pattern", 1), target(workflow, "pattern", 8)
    result = workflow.call(
        "clone_pattern",
        dict(
            source=1, destination=8, source_token=source["token"], destination_token=dest["token"]
        ),
    )
    assert result["content_verified"] is False and result["edit_id"] is None
    assert workflow.pattern_values[8] is not workflow.pattern_values[1]


def test_open_piano_selects_explicit_targets_without_running_script(workflow):
    result = workflow.call(
        "open_piano",
        dict(
            channel=1,
            pattern=1,
            expected_channel_name="Channel 1",
            expected_pattern_name="Simulated pattern",
        ),
    )
    assert workflow.selected_channel == 1 and result["script_executed"] is False
    assert result["target_machine_verified"] is False


def test_deferred_write_is_called_once_and_receipt_only_after_readback(workflow):
    daw = workflow.controller
    daw.defer_verification = True
    put = Mock(wraps=daw.channels.setChannelName)
    daw.channels.setChannelName = put
    before = target(workflow, "channel", 0)
    req = request(
        "rename_target",
        dict(scope="channel", index=0, name="Deferred", expected_token=before["token"]),
        identity="f" * 32,
    )
    assert daw.handle(req) is None
    assert not daw.edits and daw.handle(req) is None
    response = daw.flush_pending()
    assert response["ok"] and put.call_count == 1
    assert daw.handle(req) == response


@pytest.mark.parametrize(
    "op,args",
    [
        ("read_target", {"scope": "channel", "index": True}),
        (
            "write_steps",
            {"channel": 0, "pattern": 1, "start": 0, "steps": [1], "expected_token": "0" * 64},
        ),
        (
            "rename_target",
            {"scope": "channel", "index": 0, "name": "bad\nname", "expected_token": "0" * 64},
        ),
        ("color_target", {"scope": "mixer", "index": 0, "rgb": True, "expected_token": "0" * 64}),
        ("read_steps", {"channel": 0, "pattern": 1, "start": 63, "length": 2}),
        ("read_target", {"scope": "plugin", "index": 0}),
    ],
)
def test_bad_schema_never_mutates(workflow, op, args):
    before = copy.deepcopy(workflow.channel_values)
    assert workflow.call(op, args, True)["error"]["code"] == "invalid_request"
    assert workflow.channel_values == before


@pytest.mark.parametrize("guard", ["playing", "recording", "busy"])
def test_transport_guards_before_any_workflow_setter(workflow, guard):
    before = target(workflow, "channel", 0)
    if guard == "busy":
        workflow.controller.general.safeToEdit = lambda: False
    elif guard == "playing":
        workflow.playing = True
    else:
        workflow.controller.transport.isRecording = lambda: True
    result = workflow.call(
        "rename_target",
        dict(scope="channel", index=0, name="Blocked", expected_token=before["token"]),
        True,
    )
    assert result["error"]["code"] == guard
    assert workflow.channel_values[0]["name"] == before["state"]["name"]


def test_installed_controller_is_standalone_and_uses_same_workflow(workflow):
    source = controller_source()
    assert b"from .workflow_runtime" not in source
    namespace = {"__name__": "standalone_test"}
    exec(compile(source, "installed_controller.py", "exec"), namespace)
    original = workflow.controller
    controller = namespace["Controller"](
        original.general,
        original.transport,
        original.mixer,
        channels=original.channels,
        patterns=original.patterns,
        now=lambda: 100,
    )
    response = controller.handle(request("read_target", dict(scope="channel", index=0)))
    assert response["ok"] and len(encode_frame(response)) < 1024
    assert isinstance(controller, namespace["WorkflowMixin"])


def test_capability_reply_fits_live_midi_budget(workflow):
    response = workflow.call("capabilities", allow_error=True)
    assert response["ok"] and len(encode_frame(response)) <= 1024


def test_inactive_route_has_no_readable_level(workflow):
    workflow.controller.mixer.getRouteToLevel = Mock(side_effect=RuntimeError("inactive"))
    result = workflow.call("read_mixer_route", dict(source=1, destination=2))
    assert result["level"] is None
    workflow.controller.mixer.getRouteToLevel.assert_not_called()


def test_low_rgb_component_is_rejected_before_setter(workflow):
    before = target(workflow, "channel", 0)
    put = Mock(wraps=workflow.controller.channels.setChannelColor)
    workflow.controller.channels.setChannelColor = put
    response = workflow.call(
        "color_target",
        dict(scope="channel", index=0, rgb=0xFF2000, expected_token=before["token"]),
        True,
    )
    assert response["error"]["code"] == "invalid_request"
    put.assert_not_called()


def test_unicode_result_budget_is_checked_before_mutation(workflow):
    workflow.mixer_values[0]["name"] = "界" * 80
    before = target(workflow, "channel", 0)
    response = workflow.call(
        "rename_target",
        dict(scope="channel", index=0, name="界" * 80, expected_token=before["token"]),
        True,
    )
    assert response["error"]["code"] == "response_too_large"
    assert target(workflow, "channel", 0) == before


def test_unconfirmed_write_times_out_without_retry_or_receipt(workflow):
    daw = workflow.controller
    daw.defer_verification = True
    before = target(workflow, "channel", 0)
    put = Mock()
    daw.channels.setChannelName = put
    req = request(
        "rename_target",
        dict(scope="channel", index=0, name="Lost", expected_token=before["token"]),
        identity="e" * 32,
    )
    assert daw.handle(req) is None and daw.flush_pending() is None
    daw.now = lambda: 101
    result = daw.flush_pending()
    assert result["error"]["code"] == "verification_failed"
    assert not daw.edits and put.call_count == 1
    assert daw.handle(req) == result


def test_repeated_open_leaves_piano_visible_even_if_native_call_toggles(workflow):
    state = {"visible": True}
    ui = workflow.controller.ui
    ui.openEventEditor = lambda *args: state.update(visible=not state["visible"])
    ui.showWindow = lambda *args: state.update(visible=True)
    ui.getVisible = lambda *args: state["visible"]
    args = dict(
        channel=1,
        pattern=1,
        expected_channel_name="Channel 1",
        expected_pattern_name="Simulated pattern",
    )
    for _ in range(2):
        assert workflow.call("open_piano", args)["piano_visible"] is True
