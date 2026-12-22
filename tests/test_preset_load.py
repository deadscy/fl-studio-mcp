from pathlib import Path

import pytest

from flstudio_mcp.artifacts import ArtifactBridge
from flstudio_mcp.desktop_jobs import DesktopWorkflow
from flstudio_mcp.plugin_catalog import PluginCatalog
from flstudio_mcp.preset_load import PresetLoad
from tests.test_desktop import Driver, Host
from tests.test_plugin_catalog import preset

GENERATOR = "Generators/Keys/Serum 2.fst"
EFFECT = "Effects/Reverb/ValhallaSupermassive.fst"
NOTE = "Observed the I6 copy and exact destination"


class LiveFixture(Host):
    def __init__(self):
        super().__init__()
        self.channels = [("Kick", None), ("Main synth", "Serum 2")]
        self.slots = {(2, 0): "Fruity Balance"}

    def request(self, op, args=None):
        if op == "read_arrangement":
            result = super().request(op, args)
            result["state"].update(project_title="", ppq=192, ticks_per_bar=768)
            return result
        self.calls.append(op)
        if op == "list_channels":
            start = args["start"]
            items = [{"index": index, "name": name, "target_mixer_index": 1}
                     for index, (name, _) in enumerate(self.channels) if index == start]
            return {"items": items, "total": len(self.channels),
                    "next_start": start + 1 if start + 1 < len(self.channels) else None}
        assert op == "read_plugin"
        scope, index, slot = args["scope"], args["index"], args["slot"]
        if scope == "channel":
            name, plugin = self.channels[index]
            count = len(self.channels)
        else:
            name, plugin, count = f"Insert {index}", self.slots.get((index, slot)), 18
        state = {**args, "target_name": name, "target_count": count, "valid": plugin is not None}
        if plugin:
            state.update(name=plugin, user_name=name, parameter_count=1)
        return {"state": state}


@pytest.fixture
def run(tmp_path):
    host, driver = LiveFixture(), Driver(tmp_path / "UI")
    driver.title = "project.flp - FL Studio 2026"
    driver.dialog_open = False
    artifacts = ArtifactBridge(tmp_path / "artifacts", host)
    project = artifacts.prepare_project_copy("trial")
    Path(project["save_as_path"]).write_bytes(b"FLP fixture")
    artifacts.collect_project_copy(project["job_id"])
    catalog = PluginCatalog(tmp_path / "catalog")
    preset(catalog.root, GENERATOR)
    preset(catalog.root, EFFECT)
    service = PresetLoad(tmp_path / "loads", catalog, DesktopWorkflow(driver, artifacts, host))
    return service, project["job_id"], host, driver


def test_new_channel_verified_after_reopening_journal(run):
    service, job, host, driver = run
    entry = service.prepare(job, GENERATOR, NOTE)
    assert entry["target"] == {"scope": "channel", "index": 2, "slot": -1}
    host.channels.append(("Serum 2 #2", "Serum 2"))
    service = PresetLoad(service.root, service.catalog, service.desktop)
    assert service.status()["active"]["load_id"] == entry["load_id"]
    found = service.verify(entry["load_id"], NOTE)
    assert found["phase"] == "verified" and found["plugin_metadata_verified"]
    assert not found["preset_state_verified"] and not found["project_path_machine_verified"]
    assert service.status()["active"] is None
    assert set(host.calls) == {"list_channels", "read_arrangement", "read_plugin"}
    assert driver.actions == []


def test_mixer_occupied_absent_and_wrong_slot_then_verified(run):
    service, job, host, driver = run
    with pytest.raises(ValueError, match="already contains"):
        service.prepare(job, EFFECT, NOTE, mixer_index=2, slot=0)
    with pytest.raises(ValueError, match="absent"):
        service.prepare(job, "Effects/Not installed.fst", NOTE, mixer_index=2, slot=1)
    entry = service.prepare(job, EFFECT, NOTE, mixer_index=2, slot=1)
    assert entry["target"]["ui_slot"] == 2
    host.slots[2, 2] = "ValhallaSupermassive"
    review = service.verify(entry["load_id"], NOTE)
    assert review["phase"] == "needs_review"
    assert "Another Mixer slot" in review["observation"]["reason"]
    with pytest.raises(ValueError, match="active preset"):
        service.prepare(job, GENERATOR, NOTE)
    assert service.abandon(entry["load_id"], NOTE)["phase"] == "abandoned"
    assert host.slots[2, 2] == "ValhallaSupermassive"  # Abandon does not undo the UI.
    entry = service.prepare(job, EFFECT, NOTE, mixer_index=2, slot=1)
    host.slots[2, 1] = "ValhallaSupermassive"
    assert service.verify(entry["load_id"], NOTE)["phase"] == "verified"
    assert not driver.actions


@pytest.mark.parametrize("change", ["preset", "window", "file", "wrong_name", "unreadable"])
def test_uncertainty_never_verifies_or_dispatches(run, change):
    service, job, host, driver = run
    entry = service.prepare(job, GENERATOR, NOTE)
    host.channels.append(("New channel", "Serum 2"))
    if change == "preset":
        (service.catalog.root / GENERATOR).write_bytes(b"different opaque preset")
    elif change == "window":
        driver.instance = "new-process"
    elif change == "file":
        Path(entry["project"]["path"]).write_bytes(b"new project bytes")
    elif change == "wrong_name":
        host.channels[-1] = ("New channel", "Sytrus")
    else:
        host.channels[-1] = ("New channel", None)
    found = service.verify(entry["load_id"], NOTE)
    assert found["phase"] == "needs_review" and found["observation"]["reason"]
    assert not found["plugin_metadata_verified"] and not driver.actions
