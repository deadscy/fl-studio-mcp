import json
import math
import struct
import wave
from pathlib import Path

import pytest

from flstudio_mcp.artifacts import ArtifactBridge
from flstudio_mcp.wav_validation import file_fingerprint, inspect_pcm_wav


def write_wav(path, width=2, channels=2, rate=8000, silent=False, fullscale=False):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        scale = 2 ** (width * 8 - 1)
        samples = [
            0 if silent else round(math.sin(i * 2 * math.pi * 440 / rate) * scale / 4)
            for i in range(rate)
        ]
        if fullscale:
            samples[100] = scale - 1
        out.writeframes(
            b"".join(v.to_bytes(width, "little", signed=True) * channels for v in samples)
        )


class Host:
    def __init__(self):
        self.state = {
            "playing": False,
            "recording": False,
            "mode": 1,
            "changed_flag": 0,
            "song_length_ms": 1000,
            "selection_start_raw": -1,
            "selection_end_raw": -1,
        }

    def request(self, op, args):
        assert op == "read_arrangement"
        return {"state": self.state.copy(), "token": "0" * 64}


@pytest.fixture
def outputs(tmp_path):
    return ArtifactBridge(tmp_path / "owned", Host(), now=lambda: 100)


def saved_copy(bridge):
    prepared = bridge.prepare_project_copy("unit-demo")
    path = Path(prepared["save_as_path"])
    assert not prepared["executed"] and not path.exists()
    path.write_bytes(b"example file bytes, not a valid FL project")
    result = bridge.collect_project_copy(prepared["job_id"])
    assert result["file_verified"] and not result["content_verified"]
    return prepared


def test_assisted_paths_unique_and_collect_does_not_claim_fl_content(outputs):
    prepared = saved_copy(outputs)
    assert outputs.prepare_project_copy("unit-demo")["save_as_path"] != prepared["save_as_path"]
    original = Path(prepared["save_as_path"]).read_bytes()
    outputs.collect_project_copy(prepared["job_id"])
    assert Path(prepared["save_as_path"]).read_bytes() == original
    Path(prepared["save_as_path"]).write_bytes(b"modified")
    with pytest.raises(ValueError, match="changed"):
        outputs.collect_project_copy(prepared["job_id"])


def test_failed_manifest_update_preserves_manifest_and_collected_file(outputs, monkeypatch):
    prepared = saved_copy(outputs)
    path = outputs.path(prepared["job_id"], "job.json")
    original = path.read_bytes()
    project = outputs.path(prepared["job_id"], "project.flp").read_bytes()

    def fail(*_):
        raise OSError("injected replace failure")

    monkeypatch.setattr("flstudio_mcp.storage.os.replace", fail)
    with pytest.raises(OSError, match="injected"):
        outputs.collect_project_copy(prepared["job_id"])
    assert path.read_bytes() == original
    assert outputs.path(prepared["job_id"], "project.flp").read_bytes() == project


def test_render_numeric_checks_and_collected_integrity(outputs):
    project = saved_copy(outputs)
    prepared = outputs.prepare_render(project["job_id"], 8000, 2, 0.5)
    path = Path(prepared["export_path"])
    assert not path.exists() and not prepared["executed"]
    write_wav(path)
    result = outputs.collect_render(prepared["job_id"])
    assert result["audio_verified"] and all(result["checks"].values())
    assert not result["target_machine_verified"] and not result["content_matches_project_verified"]
    assert not result["audio"]["listened"]
    write_wav(path, silent=True)
    with pytest.raises(ValueError, match="changed"):
        outputs.collect_render(prepared["job_id"])


@pytest.mark.parametrize("problem", ["silence", "fullscale", "rate", "duration"])
def test_bad_render_returns_measurements_with_failed_criteria(outputs, problem):
    project = saved_copy(outputs)
    job = outputs.prepare_render(project["job_id"], 16000 if problem == "rate" else 8000, 2, 0.5)
    if problem == "duration":
        manifest = outputs.path(job["job_id"], "job.json")
        data = json.loads(manifest.read_text())
        data["expected"]["duration_seconds"] = 2
        manifest.write_text(json.dumps(data))
    write_wav(
        Path(job["export_path"]), silent=problem == "silence", fullscale=problem == "fullscale"
    )
    result = outputs.collect_render(job["job_id"])
    assert not result["audio_verified"] and not all(result["checks"].values())


@pytest.mark.parametrize(
    "field,value",
    [
        ("playing", True),
        ("recording", True),
        ("mode", 0),
        ("changed_flag", 1),
        ("song_length_ms", 0),
        ("selection_start_raw", 0),
    ],
)
def test_render_host_preconditions(outputs, field, value):
    project = saved_copy(outputs)
    outputs.client.state[field] = value
    if field == "selection_start_raw":
        outputs.client.state["selection_end_raw"] = 384
    with pytest.raises(ValueError):
        outputs.prepare_render(project["job_id"], 8000, 2, 2.0)


def test_no_arbitrary_paths_expired_jobs_and_symlink_redirection(outputs, tmp_path):
    with pytest.raises(ValueError):
        outputs.collect_project_copy("../outside")
    with pytest.raises(ValueError):
        outputs.prepare_project_copy("../outside")
    job = saved_copy(outputs)
    outputs.now = lambda: 3701
    with pytest.raises(ValueError, match="expired"):
        outputs.collect_project_copy(job["job_id"])
    outputs.now = lambda: 100
    target = outputs.path(job["job_id"], "project.flp")
    target.unlink()
    outside = tmp_path / "outside.flp"
    outside.write_bytes(b"outside file")
    try:
        target.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable on this Windows configuration")
    with pytest.raises(ValueError, match="redirected"):
        outputs.collect_project_copy(job["job_id"])
    assert outside.read_bytes() == b"outside file"


@pytest.mark.parametrize("width", [2, 3, 4])
def test_pcm_bit_depths_exact_frames_levels_and_silence(tmp_path, width):
    path = tmp_path / "audio.wav"
    write_wav(path, width=width)
    result = inspect_pcm_wav(path)
    assert result["frames"] == 8000 and result["duration_seconds"] == 1
    assert result["bits_per_sample"] == width * 8 and 0.24 < result["peak"] < 0.26
    assert 0.17 < result["rms"] < 0.18 and not result["integer_full_scale_samples"]
    assert result["longest_silence_seconds"] < 0.001


def test_truncation_compressed_float_and_empty_files_rejected(tmp_path):
    path = tmp_path / "bad.wav"
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        file_fingerprint(path)
    write_wav(path)
    data = path.read_bytes()
    path.write_bytes(data[:-20])
    with pytest.raises(ValueError, match="shorter"):
        inspect_pcm_wav(path)
    data = bytearray(data)
    struct.pack_into("<H", data, 20, 3)  # Public RIFF WAVE format tag: IEEE float.
    path.write_bytes(data)
    with pytest.raises(ValueError, match="Unsupported"):
        inspect_pcm_wav(path)


@pytest.mark.parametrize("tail_mode,duration,passes", [
    ("cut", 1, True), ("cut", 2, False), ("leave", 1, True),
    ("leave", 2, True), ("leave", 4, False), ("leave", 0.8, False),
    ("wrap", 1, True), ("wrap", 2, False),
])
def test_tail_profile_duration_bounds(outputs, tail_mode, duration, passes):
    project = saved_copy(outputs)
    job = outputs.prepare_render(project["job_id"], 8000, 2, 2, tail_mode, 2)
    path = Path(job["export_path"])
    write_wav(path)
    # Resize real PCM, maintaining valid wave headers; never edit the expected duration.
    with wave.open(str(path), "rb") as source:
        block = source.readframes(source.getnframes())
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
        out.writeframes((block * 4)[:round(duration * 8000) * 4])
    result = outputs.collect_render(job["job_id"])
    assert result["audio_verified"] is passes
    assert not result["render_profile"]["tail_mode_machine_verified"]
    assert not result["render_profile"]["tail_complete_verified"]


@pytest.mark.parametrize("mode,seconds", [("unknown", 2), ("leave", True), ("leave", 0),
                                          ("leave", 61), ("leave", float("nan"))])
def test_invalid_tail_profile_and_total_limit(outputs, mode, seconds):
    project = saved_copy(outputs)
    with pytest.raises(ValueError):
        outputs.prepare_render(project["job_id"], 8000, 2, 2, mode, seconds)
    outputs.client.state["song_length_ms"] = 599000
    with pytest.raises(ValueError, match="600 second"):
        outputs.prepare_render(project["job_id"], 8000, 2, 2, "leave", 2)


def test_legacy_render_manifest_defaults_to_cut(outputs):
    project = saved_copy(outputs)
    prepared = outputs.prepare_render(project["job_id"], 8000, 2, 2)
    job = outputs.load(prepared["job_id"], "render")
    del job["expected"]["tail_mode"], job["expected"]["max_tail_seconds"]
    outputs.store(job)
    write_wav(Path(prepared["export_path"]))
    assert outputs.collect_render(job["job_id"])["audio_verified"]


def test_archived_analysis_preserves_job_and_rejects_changed_input(outputs):
    class Analyzer:
        def analyze(self, path, expected):
            assert file_fingerprint(path) == expected
            return {"status": "unit-only", "file": expected}

    outputs.analyzer = Analyzer()
    project = saved_copy(outputs)
    prepared = outputs.prepare_render(project["job_id"], 8000, 2, 2)
    identity = prepared["job_id"]
    with pytest.raises(ValueError, match="Collect"):
        outputs.analyze_render(identity)

    path = Path(prepared["export_path"])
    write_wav(path)
    outputs.collect_render(identity)
    original = outputs.path(identity, "job.json").read_bytes()
    outputs.now = lambda: 3701
    result = outputs.analyze_render(identity)
    assert result["status"] == "unit-only"
    assert outputs.path(identity, "job.json").read_bytes() == original
    assert json.loads(outputs.path(identity, "analysis.json").read_text()) == result
    with pytest.raises(ValueError, match="expired"):
        outputs.collect_render(identity)
    # Real analyzer must enforce the collected hash before invoking any engine.
    from flstudio_mcp.loudness import LoudnessAnalyzer

    outputs.analyzer = LoudnessAnalyzer(Path("never-executed.exe"))
    write_wav(path, silent=True)
    with pytest.raises(ValueError, match="changed after collection"):
        outputs.analyze_render(identity)
    write_wav(path)
    Path(project["save_as_path"]).write_bytes(b"changed source")
    with pytest.raises(ValueError, match="provenance"):
        outputs.analyze_render(identity)


def test_manifest_and_recorded_analysis_validation(outputs):
    project = saved_copy(outputs)
    prepared = outputs.prepare_render(project["job_id"], 8000, 2, 2)
    identity = prepared["job_id"]
    assert outputs.recorded_analysis(identity) is None
    write_wav(Path(prepared["export_path"]))
    result = outputs.collect_render(identity)
    report = {"job_id": identity, "source_copy_sha256": result["source_copy_sha256"],
              "file": {k: result["audio"][k] for k in ("bytes", "sha256")},
              "true_peak_or_loudness_measured": False}
    path = outputs.path(identity, "analysis.json")
    path.write_text(json.dumps(report))
    assert outputs.recorded_analysis(identity) == report
    report["file"]["sha256"] = "0" * 64
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="does not match"):
        outputs.recorded_analysis(identity)
    for content in ("[]", "{" + " " * 16384):
        path.write_text(content)
        with pytest.raises(ValueError):
            outputs.recorded_analysis(identity)
    outputs.path(identity, "job.json").write_text("{" + " " * 65536)
    with pytest.raises(ValueError, match="manifest exceeds"):
        outputs.load(identity, "render")


@pytest.mark.parametrize("mode", ["cut", "leave", "wrap"])
def test_selection_uses_operator_duration_not_tempo_or_raw_units(outputs, mode):
    project = saved_copy(outputs)
    outputs.client.state.update(song_length_ms=100000, selection_start_raw=777,
                                selection_end_raw=999)
    prepared = outputs.prepare_render(
        project["job_id"], 8000, 2, 2, mode, 2,
        render_scope="selection", expected_token="0" * 64, selection_duration_seconds=1,
    )
    expected = prepared["expected"]
    assert expected["duration_seconds"] == 1
    assert expected["duration_source"] == "operator_expectation"
    assert expected["selection_raw"] == {"start": 777, "end": 999}
    assert expected["render_scope"] == "selection"
    assert any("Song selection" in step for step in prepared["ui_steps"])
    write_wav(Path(prepared["export_path"]))
    result = outputs.collect_render(prepared["job_id"])
    assert result["audio_verified"]
    assert not result["render_profile"]["scope_machine_verified"]
    assert not result["render_profile"]["loop_seam_listened"]


@pytest.mark.parametrize("duration", [True, 0, -1, 601, float("inf"), float("nan"), "1"])
def test_selection_invalid_duration_is_rejected_before_host_access(outputs, duration):
    with pytest.raises(ValueError, match="selection_duration_seconds"):
        outputs.prepare_render(
            "0" * 32, 8000, 2, 2, render_scope="selection", expected_token="0" * 64,
            selection_duration_seconds=duration,
        )
    assert not list(outputs.root.glob("*/job.json"))


def test_selection_requires_fresh_context_and_positive_selection(outputs):
    project = saved_copy(outputs)

    def prepare(token="0" * 64):
        return outputs.prepare_render(
            project["job_id"], 8000, 2, 2, render_scope="selection",
            expected_token=token, selection_duration_seconds=1,
        )

    with pytest.raises(ValueError, match="positive timeline"):
        prepare()
    outputs.client.state.update(selection_start_raw=10, selection_end_raw=20)
    with pytest.raises(ValueError, match="context changed"):
        prepare("1" * 64)
    for token in (None, "x" * 64, "0" * 63):
        with pytest.raises(ValueError, match="expected_token"):
            prepare(token)
    outputs.client.state["changed_flag"] = 1
    with pytest.raises(ValueError, match="Save"):
        prepare()
    assert len(list(outputs.root.glob("*/job.json"))) == 1


def test_selection_arguments_cannot_silently_change_whole_song_contract(outputs):
    with pytest.raises(ValueError, match="only valid"):
        outputs.prepare_render("0" * 32, 8000, 2, 2, selection_duration_seconds=1)
    with pytest.raises(ValueError, match="render_scope"):
        outputs.prepare_render("0" * 32, 8000, 2, 2, render_scope="pattern")
