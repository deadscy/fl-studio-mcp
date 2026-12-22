"""Generate bounded synthetic PCM sanity fixtures and retain engine measurement evidence."""

import argparse
import json
import math
import wave
from pathlib import Path

from flstudio_mcp.config import Config
from flstudio_mcp.loudness import LoudnessAnalyzer
from flstudio_mcp.wav_validation import file_fingerprint


def main(folder):
    analyzer = LoudnessAnalyzer(Config.from_env().ffmpeg_path)
    engine = analyzer.capabilities()
    if not engine["available"]:
        raise ValueError(engine["reason"])
    folder.mkdir(parents=True, exist_ok=False)
    measurements = {}
    for name, channels, amplitude, frequency, phase, fade in (
        ("mono", 1, 0.1, 1000, 0, False),
        ("stereo", 2, 0.1, 1000, 0, False),
        ("gain", 1, 0.2, 1000, 0, False),
        ("silence", 1, 0, 1000, 0, False),
        ("intersample", 1, 0.9, 12000, math.pi / 4, True),
    ):
        path = folder / (name + ".wav")
        rate, frames = 48000, 192000
        with wave.open(str(path), "wb") as output:
            output.setparams((channels, 3, rate, 0, "NONE", "not compressed"))
            for start in range(0, frames, 4096):
                block = bytearray()
                for i in range(start, min(frames, start + 4096)):
                    envelope = min(1, i / 4800, (frames - 1 - i) / 4800) if fade else 1
                    value = round(amplitude * envelope * math.sin(
                        i * 2 * math.pi * frequency / rate + phase) * (2**23 - 1))
                    block.extend(value.to_bytes(3, "little", signed=True) * channels)
                output.writeframes(block)
        before = file_fingerprint(path)
        measurements[name] = analyzer.analyze(path, before)
        assert file_fingerprint(path) == before
    mono, stereo, gain, silence, inter = (measurements[k] for k in (
        "mono", "stereo", "gain", "silence", "intersample"))
    checks = {
        "mono_1khz_lufs": abs(mono["integrated_lufs"] + 23.05) <= 0.15,
        "mono_peak": abs(mono["true_peak_dbtp"] + 20) <= 0.1,
        "stereo_energy": abs(stereo["integrated_lufs"] - mono["integrated_lufs"] - 3.01) <= 0.06,
        "double_amplitude": abs(gain["integrated_lufs"] - mono["integrated_lufs"] - 6.02) <= 0.06,
        "silent_is_not_finite_lufs": silence["integrated_lufs"] is None,
        "intersample_reconstruction": abs(inter["true_peak_dbtp"] + 0.915) <= 0.15,
        "intersample_not_sample_peak": inter["true_peak_minus_sample_peak_db"] > 2.8,
    }
    report = {"engine": engine, "checks": checks, "measurements": measurements,
              "sanity_checks_only": True, "ebu_conformance_certified": False}
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert all(checks.values())
    print(json.dumps(checks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="New directory only; existing evidence is never overwritten")
    main(parser.parse_args().output_dir)
