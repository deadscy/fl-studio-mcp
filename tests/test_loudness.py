import json
import math
import sys
import wave
from pathlib import Path

import pytest

from flstudio_mcp.loudness import LoudnessAnalyzer, parse_input_stats, run_bounded
from flstudio_mcp.wav_validation import file_fingerprint


def stats(**changes):
    return {"input_i": "-23.05", "input_tp": "-20.00", "input_lra": "0.00",
            "input_thresh": "-33.05", "output_i": "-1.00", **changes}


def test_input_only_never_reports_normalized_output():
    result = parse_input_stats("diagnostic\n" + json.dumps(stats()) + "\nfooter")
    assert result["integrated_lufs"] == -23.05 and result["true_peak_dbtp"] == -20
    assert result["status"] == "measured" and "output_i" not in result


@pytest.mark.parametrize("field,value", [
    ("input_i", "nan"), ("input_tp", "inf"), ("input_tp", None),
    ("input_lra", "-inf"), ("input_lra", True), ("input_i", "1; rm"),
    ("input_thresh", "1000"), ("input_i", "-999"),
])
def test_invalid_engine_values_rejected(field, value):
    with pytest.raises(ValueError):
        parse_input_stats(json.dumps(stats(**{field: value})))


def test_silence_and_ambiguous_or_missing_report():
    result = parse_input_stats(json.dumps(stats(input_i="-inf", input_tp="-inf")))
    assert result["status"] == "silent_or_below_gate"
    assert result["integrated_lufs"] is None and result["true_peak_dbtp"] is None
    assert not result["true_peak_or_loudness_measured"]
    for text in ("no json", json.dumps(stats()) * 2):
        with pytest.raises(ValueError, match="exactly one"):
            parse_input_stats(text)


def test_subprocess_log_limit_timeout_and_nonzero_exit():
    with pytest.raises(ValueError, match="diagnostic limit"):
        run_bounded([sys.executable, "-c", "print('x'*70000)"])
    with pytest.raises(ValueError, match="timed out"):
        run_bounded([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.05)
    with pytest.raises(ValueError, match="exit 7"):
        run_bounded([sys.executable, "-c", "raise SystemExit(7)"])


def test_missing_or_relative_executable_has_honest_capability(tmp_path):
    for configured in (tmp_path / "missing.exe", Path("relative.exe")):
        report = LoudnessAnalyzer(configured).capabilities()
        assert not report["available"] and not report["normalizes_file"]


def tone(path, channels=1, amplitude=0.1, frequency=1000, phase=0, fade=False):
    rate, frames = 48000, 48000 * 4
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 3, rate, 0, "NONE", "not compressed"))
        block = bytearray()
        for i in range(frames):
            envelope = min(1, i / 4800, (frames - 1 - i) / 4800) if fade else 1
            value = round(amplitude * envelope * math.sin(i * 2 * math.pi * frequency / rate
                                                         + phase) * (2**23 - 1))
            block.extend(value.to_bytes(3, "little", signed=True) * channels)
        out.writeframes(block)


@pytest.fixture(scope="module")
def real_analyzer():
    analyzer = LoudnessAnalyzer()
    if not analyzer.capabilities()["available"]:
        pytest.skip("Install analysis extra for real FFmpeg reference fixtures")
    return analyzer


def test_real_engine_reference_gain_stereo_and_silence(tmp_path, real_analyzer):
    values = []
    for channels, amplitude in ((1, 0.1), (2, 0.1), (1, 0.2), (1, 0)):
        path = tmp_path / (str(len(values)) + ".wav")
        tone(path, channels, amplitude)
        before = file_fingerprint(path)
        result = real_analyzer.analyze(path, before)
        assert file_fingerprint(path) == before and not result["listened"]
        values.append(result)
    assert values[0]["integrated_lufs"] == pytest.approx(-23.05, abs=0.15)
    assert values[0]["true_peak_dbtp"] == pytest.approx(-20, abs=0.1)
    assert values[1]["integrated_lufs"] - values[0]["integrated_lufs"] == pytest.approx(
        3.01, abs=0.06)
    assert values[2]["integrated_lufs"] - values[0]["integrated_lufs"] == pytest.approx(
        6.02, abs=0.06)
    assert values[3]["status"] == "silent_or_below_gate"
    assert values[3]["true_peak_dbtp"] is None


def test_real_intersample_peak_is_distinct_from_sample_peak(tmp_path, real_analyzer):
    path = tmp_path / "intersample.wav"
    # Fs/4 with pi/4 phase: interior sample peak A/sqrt(2), reconstructed peak A.
    tone(path, amplitude=0.9, frequency=12000, phase=math.pi / 4, fade=True)
    result = real_analyzer.analyze(path, file_fingerprint(path))
    assert result["sample_peak_dbfs"] == pytest.approx(-3.925, abs=0.01)
    assert result["true_peak_dbtp"] == pytest.approx(-0.915, abs=0.15)
    assert result["true_peak_minus_sample_peak_db"] > 2.8


def test_modified_input_rejected_before_engine(tmp_path):
    path = tmp_path / "changed.wav"
    tone(path)
    with pytest.raises(ValueError, match="changed after collection"):
        LoudnessAnalyzer(tmp_path / "never-executed.exe").analyze(
            path, {"bytes": 1, "sha256": "0" * 64})
