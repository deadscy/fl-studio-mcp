import asyncio
import copy
import hashlib
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from flstudio_mcp.artifacts import ArtifactBridge
from flstudio_mcp.desktop_driver import AgentDesktop, DesktopError, file_dialog
from flstudio_mcp.desktop_jobs import DesktopWorkflow
from flstudio_mcp.server import create_server
from flstudio_mcp.simulation import SimulatedClient


class Host:
    def __init__(self):
        self.playing = self.recording = False
        self.changed = 0
        self.calls = []

    def request(self, op, args=None):
        self.calls.append(op)
        state = {
            "playing": self.playing,
            "recording": self.recording,
            "changed_flag": self.changed,
            "mode": 1,
            "song_length_ms": 1000,
            "selection_start_raw": -1,
            "selection_end_raw": -1,
        }
        return {"state": state, "token": "0" * 64} if op == "read_arrangement" else state


def node(identity, role, **values):
    return {"native_id": {"kind": "automation_id", "value": identity}, "role": role, **values}


def dialog_snapshot(title="Save As", extension="flp", filename="trial.flp"):
    return {
        "complete": True,
        "app": "FL64.exe",
        "ref_count": 3,
        "window": {"id": "w-2", "title": title},
        "tree": {
            "name": title,
            "role": "window",
            "states": ["modal"],
            "children": [
                node(
                    "1148" if title == "Open" else "FileNameControlHost",
                    "combobox",
                    children=[
                        node(
                            "1148" if title == "Open" else "1001",
                            "textfield",
                            value=filename,
                            ref_id="@sabc:e1",
                            available_actions=["SetValue"],
                        )
                    ],
                ),
                node(
                    "1136" if title == "Open" else "FileTypeControlHost",
                    "combobox",
                    value="Files (*." + extension + ")",
                ),
                node(
                    "1",
                    "button",
                    name="Open" if title == "Open" else "Save",
                    ref_id="@sabc:e2",
                    available_actions=["Click"],
                ),
            ],
        },
    }


class Driver:
    def __init__(self, root):
        self.root = root
        self.root.mkdir()
        self.title, self.dialog_title = "trial.flp - FL Studio 2026", "Save As"
        self.instance = "process-generation-1"
        self.filename, self.extension = "trial.flp", "flp"
        self.dialog_open = True
        self.actions = []
        self.crash_on = self.fail_on = None
        self.output = None

    def status(self):
        return {"enabled": True}

    def windows(self):
        common = {
            "app_name": "FL64.exe",
            "pid": 123,
            "process_instance": self.instance,
            "accessible": True,
            "visible": True,
            "minimized": False,
        }
        values = [{**common, "id": "w-1", "title": self.title}]
        if self.dialog_open:
            values.append({**common, "id": "w-2", "title": self.dialog_title})
        return values

    def snapshot(self, window_id):
        if window_id == "w-1":
            return {"ref_count": 0, "complete": True, "tree": {"role": "window"}}
        return dialog_snapshot(self.dialog_title, self.extension, self.filename)

    def act(self, command, ref, value=None):
        self.actions.append(command)
        if command == "set-value":
            self.filename = value
        else:
            self.dialog_open = False
            self.title = "project.flp - FL Studio 2026"
            if self.output:
                self.output.write_bytes(b"unit fixture; not a real FLP")
        if self.crash_on == command:
            raise SystemExit(42)
        if self.fail_on == command:
            raise DesktopError("desktop_delivery_unknown", "Fault after dispatch")
        return {"disposition": {"delivery": "delivered_unverified", "retry": "unsafe"}}


@pytest.fixture
def workflow(tmp_path):
    host, driver = Host(), Driver(tmp_path / "UI")
    artifacts = ArtifactBridge(tmp_path / "artifacts", host, now=lambda: 100)
    service = DesktopWorkflow(driver, artifacts, host, now=lambda: 100)
    prepared = artifacts.prepare_project_copy("desktop-fixture")
    driver.output = Path(prepared["save_as_path"])
    return service, driver, host, prepared


def stage(workflow):
    service, driver, _, prepared = workflow
    return service.stage("save_project", prepared["job_id"], driver.title, "Observed owned trial")


def test_save_uses_separate_explicit_submit_and_independent_collector(workflow):
    service, driver, host, prepared = workflow
    operation = stage(workflow)
    assert driver.actions == ["set-value"] and not driver.output.exists()
    assert operation["filename_readback_verified"] and operation["phase"] == "staged"
    result = service.submit(operation["operation_id"])
    assert driver.actions == ["set-value", "click"]
    assert result["phase"] == "file_collected" and result["result"]["file_verified"]
    assert not result["content_verified"] and not result["source_identity_machine_verified"]
    assert service.status()["active"] is None
    before = driver.output.read_bytes()
    with pytest.raises(DesktopError, match="not a staged"):
        service.submit(operation["operation_id"])
    assert driver.output.read_bytes() == before and driver.actions.count("click") == 1
    assert set(host.calls) <= {"state", "read_arrangement"}
    assert service.artifacts.load(prepared["job_id"], "project_copy")["phase"] == "collected"


@pytest.mark.parametrize(
    "problem", ["preset", "playing", "recording", "exists", "partial", "twins"]
)
def test_guards_refuse_before_any_ui_delivery(workflow, problem, monkeypatch):
    service, driver, host, _ = workflow
    if problem == "preset":
        driver.extension = "fst"
    elif problem in ("playing", "recording"):
        setattr(host, problem, True)
    elif problem == "exists":
        driver.output.write_bytes(b"preserve")
    else:
        original = driver.snapshot

        def changed(window):
            value = original(window)
            if problem == "partial":
                value["tree"]["states"] = []
            else:
                value["tree"]["children"].append(copy.deepcopy(value["tree"]["children"][0]))
            return value

        monkeypatch.setattr(driver, "snapshot", changed)
    with pytest.raises((DesktopError, ValueError)):
        stage(workflow)
    assert not driver.actions
    if problem == "exists":
        assert driver.output.read_bytes() == b"preserve"


@pytest.mark.parametrize("change", ["filename", "instance", "job", "destination", "expired"])
def test_fresh_submit_guards_prevent_click_after_intervening_change(workflow, change):
    service, driver, _, prepared = workflow
    operation = stage(workflow)
    if change == "filename":
        driver.filename = "unrelated.flp"
    elif change == "instance":
        driver.instance = "new-generation"
    elif change == "job":
        path = service.artifacts.path(prepared["job_id"], "job.json")
        value = json.loads(path.read_text())
        value["label"] = "changed"
        path.write_text(json.dumps(value))
    elif change == "destination":
        driver.output.write_bytes(b"other writer")
    else:
        service.now = lambda: 1000
    with pytest.raises((DesktopError, ValueError)):
        service.submit(operation["operation_id"])
    assert driver.actions == ["set-value"]


@pytest.mark.parametrize("command", ["set-value", "click"])
def test_crash_intent_survives_restart_and_is_not_replayed(workflow, command):
    service, driver, host, _ = workflow
    driver.crash_on = command
    if command == "set-value":
        with pytest.raises(SystemExit):
            stage(workflow)
    else:
        operation = stage(workflow)
        with pytest.raises(SystemExit):
            service.submit(operation["operation_id"])
    restarted = DesktopWorkflow(driver, service.artifacts, host)
    pending = restarted.status()["active"]
    assert pending["phase"] == ("stage_pending" if command == "set-value" else "submit_pending")
    count = len(driver.actions)
    with pytest.raises(DesktopError, match="not a staged"):
        restarted.submit(pending["operation_id"])
    with pytest.raises(DesktopError, match="active UI"):
        stage((restarted, driver, host, workflow[3]))
    reviewed = restarted.review(pending["operation_id"], "Operator inspected fixture outcome")
    assert not reviewed["review"]["outcome_proven"] and not reviewed["review"]["replayed"]
    assert len(driver.actions) == count and restarted.status()["active"] is None


def test_unknown_response_blocks_following_ui_actions(workflow):
    service, driver, _, _ = workflow
    driver.fail_on = "set-value"
    with pytest.raises(DesktopError):
        stage(workflow)
    assert service.status()["active"]["phase"] == "needs_review"
    assert driver.actions == ["set-value"]


def test_failed_durable_intent_prevents_delivery(workflow, monkeypatch):
    service, driver, _, _ = workflow
    monkeypatch.setattr(service, "_store", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        stage(workflow)
    assert driver.actions == []


def test_open_copy_refuses_unsaved_context_and_modified_source(workflow):
    service, driver, host, prepared = workflow
    service.submit(stage(workflow)["operation_id"])
    driver.dialog_open, driver.dialog_title, driver.output = True, "Open", None
    host.changed = 1
    with pytest.raises(DesktopError, match="Save the current"):
        service.stage("open_project", prepared["job_id"], driver.title, "Observed copy")
    host.changed = 0
    result = service.stage("open_project", prepared["job_id"], driver.title, "Observed copy")
    Path(result["destination"]).write_bytes(b"modified")
    with pytest.raises(ValueError, match="changed"):
        service.submit(result["operation_id"])
    assert driver.actions.count("click") == 1


def test_open_copy_observes_metadata_without_claiming_content(workflow):
    service, driver, _, prepared = workflow
    service.submit(stage(workflow)["operation_id"])
    driver.dialog_open, driver.dialog_title, driver.output = True, "Open", None
    operation = service.stage(
        "open_project", prepared["job_id"], driver.title, "Observed saved copy"
    )
    result = service.submit(operation["operation_id"])
    assert result["phase"] == "reopened_observed" and "arrangement" in result
    assert result["content_verified"] is False


def test_wav_submission_only_hands_off_never_starts_or_collects_render(workflow):
    service, driver, _, prepared = workflow
    service.submit(stage(workflow)["operation_id"])
    render = service.artifacts.prepare_render(prepared["job_id"], 44100, 2, 1)
    driver.dialog_open, driver.extension, driver.output = True, "wav", None
    operation = service.stage(
        "export_wav", render["job_id"], driver.title, "Observed export dialog"
    )
    result = service.submit(operation["operation_id"])
    assert result["phase"] == "handoff_required" and not result["render_started_by_backend"]
    assert not Path(render["export_path"]).exists()
    assert service.artifacts.load(render["job_id"], "render")["phase"] == "prepared"


def test_native_driver_pins_hash_and_refuses_shell_or_unknown_commands(tmp_path):
    binary = tmp_path / "native.exe"
    binary.write_bytes(b"fixture; never executable")
    driver = AgentDesktop(binary, hashlib.sha256(binary.read_bytes()).hexdigest(), tmp_path / "UI")
    binary.write_bytes(b"replaced")
    with pytest.raises(DesktopError, match="binary changed"):
        driver.run("version")
    for command in [("press", "ctrl+s"), ("click", "@sabc:e1", "--headed")]:
        with pytest.raises(ValueError):
            driver.run(*command)
    with pytest.raises(ValueError, match="qualified ref"):
        driver.act("click", "@e1")


@pytest.mark.parametrize("fault", ["timeout", "malformed", "wrong_protocol", "oversized"])
def test_native_runner_limits_fail_closed(tmp_path, monkeypatch, fault):
    binary = tmp_path / "native.exe"
    binary.write_bytes(b"fixture; not executed")
    driver = AgentDesktop(binary, hashlib.sha256(binary.read_bytes()).hexdigest(), tmp_path / "UI")

    def run(*_, **kwargs):
        assert kwargs["shell"] is False and kwargs["timeout"] == 12
        if fault == "timeout":
            raise subprocess.TimeoutExpired("fixture", 12)
        raw = (
            b"bad"
            if fault == "malformed"
            else b"x" * (4 * 1024 * 1024 + 1)
            if fault == "oversized"
            else b'{"version":"old","command":"version","ok":true,"data":{}}'
        )
        kwargs["stdout"].write(raw)
        return subprocess.CompletedProcess([], 0)

    monkeypatch.setattr("flstudio_mcp.desktop_driver.subprocess.run", run)
    with pytest.raises(DesktopError):
        driver.run("version")


def test_partial_snapshot_cannot_supply_refs_for_action(tmp_path, monkeypatch):
    binary = tmp_path / "native.exe"
    binary.write_bytes(b"fixture")
    driver = AgentDesktop(binary, hashlib.sha256(binary.read_bytes()).hexdigest(), tmp_path / "UI")
    value = dialog_snapshot()
    value["complete"] = False
    monkeypatch.setattr(driver, "run", lambda *_: value)
    with pytest.raises(DesktopError, match="Complete pinned"):
        driver.snapshot("w-2")


def test_dialog_filter_does_not_confuse_preset_and_project():
    with pytest.raises(DesktopError, match="expected file type"):
        file_dialog(dialog_snapshot(extension="fst"), "save_project")


def test_mcp_ui_tools_are_explicit_opt_in_and_not_generic_desktop(workflow):
    async def check():
        base = create_server(SimulatedClient())
        enabled = create_server(SimulatedClient(), desktop=workflow[0])
        default = {tool.name for tool in await base.list_tools()}
        extra = {tool.name: tool for tool in await enabled.list_tools() if tool.name not in default}
        assert len(default) == 64 and len(extra) == 5
        assert set(extra) == {
            "fl_desktop_status",
            "fl_desktop_observe",
            "fl_desktop_stage_file",
            "fl_desktop_submit_file",
            "fl_desktop_review",
        }
        properties = extra["fl_desktop_stage_file"].inputSchema["properties"]
        assert "path" not in properties and "ref" not in properties and "command" not in properties
        assert extra["fl_desktop_status"].annotations.readOnlyHint
        assert not extra["fl_desktop_submit_file"].annotations.idempotentHint

    asyncio.run(check())
