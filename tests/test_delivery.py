import asyncio
import wave
from pathlib import Path

import pytest

from flstudio_mcp.artifacts import ArtifactBridge
from flstudio_mcp.delivery import DeliveryWorkflow
from flstudio_mcp.desktop_driver import DesktopError
from flstudio_mcp.desktop_jobs import DesktopWorkflow
from flstudio_mcp.server import create_server
from tests.test_desktop import Driver, Host


class SongHost(Host):
    duration = 1000

    def request(self, op, args=None):
        result = super().request(op, args)
        state = result["state"] if op == "read_arrangement" else result
        state.update(
            project_title="", ppq=192, ticks_per_bar=768, song_length_ticks=768,
            song_length_ms=self.duration,
        )
        return result


@pytest.fixture
def delivery(tmp_path):
    host = SongHost()
    driver = Driver(tmp_path / "UI")
    artifacts = ArtifactBridge(tmp_path / "artifacts", host, now=lambda: 100)
    desktop = DesktopWorkflow(driver, artifacts, host, now=lambda: 100)
    workflow = DeliveryWorkflow(tmp_path / "delivery", desktop)
    run = workflow.start("test", driver.title, "Observed the saved fixture")
    driver.output = Path(run["project_job"]["save_as_path"])
    return workflow, host, driver, run


def step(workflow, run, action):
    return workflow.step(run["run_id"], run["revision"], action, "Observed current UI and files")


def test_whole_delivery_with_a_new_process_at_each_checkpoint(delivery):
    service, host, driver, run = delivery
    for dialog, suffix, expected in (
        ("Save As", "flp", "ready"), ("Open", "flp", "prepare_render"),
        ("Save As", "wav", "render_handoff"),
    ):
        driver.dialog_open, driver.dialog_title, driver.extension = True, dialog, suffix
        run = step(service, run, "stage")
        desktop = DesktopWorkflow(driver, service.artifacts, host, now=lambda: 100)
        service = DeliveryWorkflow(service.root, desktop)
        loaded = service.status(run["run_id"])
        assert loaded["revision"] == run["revision"] and loaded["phase"] == "staged"
        run = step(service, loaded, "submit")
        assert run["phase"] == expected
        driver.output = None
        if expected == "prepare_render":
            run = step(service, run, "prepare_render")
    assert driver.actions == ["set-value", "click"] * 3
    assert set(run["operations"]) == {"save_project", "open_project", "export_wav"}
    assert not Path(run["render_job"]["export_path"]).exists()
    with wave.open(run["render_job"]["export_path"], "wb") as output:
        output.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
        output.writeframes(b"\x00\x20" * 2 * 44100)
    run = step(service, run, "collect_render")
    assert run["phase"] == "complete" and not run["next_actions"]
    assert all(run["render"]["checks"].values())
    assert not run["machine_project_identity_verified"] and not run["render"]["audio"]["listened"]
    assert set(host.calls) <= {"read_arrangement", "state"}


@pytest.mark.parametrize("fault", ["set-value", "click"])
def test_unknown_dispatch_survives_restart_and_never_replays(delivery, fault):
    service, host, driver, run = delivery
    if fault == "click":
        run = step(service, run, "stage")
    driver.crash_on = fault
    with pytest.raises(SystemExit):
        step(service, run, "stage" if fault == "set-value" else "submit")
    service = DeliveryWorkflow(service.root, service.desktop)
    loaded = service.status(run["run_id"])
    assert loaded["phase"] == "pending"
    assert loaded["desktop_checkpoint"]["phase"] in ("stage_pending", "submit_pending")
    with pytest.raises(ValueError, match="I3 outcome needs review"):
        step(service, loaded, "recover")
    with pytest.raises(ValueError, match="unavailable"):
        step(service, loaded, "submit")
    before = list(driver.actions)
    assert step(service, loaded, "abandon")["phase"] == "abandoned"
    assert service.desktop.operation_status(loaded["operation_id"])[1]
    assert driver.actions == before


def test_recover_can_adopt_completed_i3_operation_after_lost_checkpoint(delivery, monkeypatch):
    service, host, driver, run = delivery
    staged = step(service, run, "stage")

    def crash_after_i3_result(run, operation):
        assert operation["phase"] == "file_collected"
        raise SystemExit(42)

    monkeypatch.setattr(service, "_finish_ui", crash_after_i3_result)
    with pytest.raises(SystemExit):
        step(service, staged, "submit")
    service = DeliveryWorkflow(service.root, service.desktop)
    pending = service.status(run["run_id"])
    host.duration = 1200
    with pytest.raises(ValueError, match="metadata changed"):
        step(service, pending, "recover")
    host.duration = 1000
    recovered = step(service, pending, "recover")
    assert recovered["step"] == "open_project" and recovered["project_copy"]["file_verified"]
    assert driver.actions == ["set-value", "click"]


def test_stale_revision_and_stale_target_block_before_dispatch(delivery):
    service, _, driver, run = delivery
    staged = step(service, run, "stage")
    with pytest.raises(ValueError, match="revision changed"):
        step(service, run, "stage")
    driver.instance = "different-generation"
    with pytest.raises(ValueError, match="FL window/process changed"):
        step(service, staged, "submit")
    assert driver.actions == ["set-value"]


def test_invalid_dialog_can_be_corrected_only_after_explicit_recovery(delivery):
    service, _, driver, run = delivery
    driver.extension = "fst"
    with pytest.raises(DesktopError):
        step(service, run, "stage")
    pending = service.status(run["run_id"])
    assert pending["desktop_checkpoint"]["phase"] is None
    recovered = step(service, pending, "recover")
    assert recovered["phase"] == "ready" and not driver.actions
    driver.extension = "flp"
    assert step(service, recovered, "stage")["phase"] == "staged"


def test_delivery_tool_opt_in_preserves_default_and_i3_inventory(delivery):
    service, host, _, _ = delivery

    async def inventories():
        return [
            {t.name: t.model_dump() for t in await create_server(host, **kwargs).list_tools()}
            for kwargs in ({}, {"desktop": service.desktop}, {
                "desktop": service.desktop, "delivery": service,
            })
        ]

    normal, i3, i4 = asyncio.run(inventories())
    assert (len(normal), len(i3), len(i4)) == (64, 69, 72)
    assert normal == {name: i3[name] for name in normal}
    assert i3 == {name: i4[name] for name in i3}
