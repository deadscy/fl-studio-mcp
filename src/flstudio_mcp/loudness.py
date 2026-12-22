"""Read-only first-pass FFmpeg loudnorm input measurements, with bounded execution."""

import json
import math
import os
import shutil
import subprocess
import threading
from pathlib import Path

from .wav_validation import file_fingerprint, inspect_pcm_wav

MAX_LOG_BYTES = 65536
TIMEOUT_SECONDS = 120
FILTER = "loudnorm=I=-23:TP=-1:LRA=7:linear=false:dual_mono=false:print_format=json"


def run_bounded(arguments, timeout=TIMEOUT_SECONDS):
    """No shell, stdin, progress output, window, or unbounded captured stderr."""
    process = subprocess.Popen(
        arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    chunks, exceeded = [], threading.Event()

    def consume():
        total = 0
        while block := process.stdout.read(4096):
            total += len(block)
            if total > MAX_LOG_BYTES:
                exceeded.set()
                process.kill()
                return
            chunks.append(block)

    reader = threading.Thread(target=consume, daemon=True)
    reader.start()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise ValueError("FFmpeg analysis timed out; no audio file was changed") from exc
    finally:
        reader.join(timeout=5)
        process.stdout.close()
    if reader.is_alive() or exceeded.is_set():
        raise ValueError("FFmpeg output exceeded the bounded diagnostic limit")
    output = b"".join(chunks).decode("utf-8", errors="replace")
    if process.returncode:
        raise ValueError("FFmpeg failed (exit %s): %s" % (process.returncode, output[-2000:]))
    return output


def parse_input_stats(output):
    # Ignore progress/headers and output_*: those describe discarded normalized audio.
    matches = []
    for offset, char in enumerate(output):
        if char != "{":
            continue
        try:
            data, _ = json.JSONDecoder().raw_decode(output[offset:])
        except ValueError:
            continue
        if isinstance(data, dict) and "input_i" in data:
            matches.append(data)
    if len(matches) != 1:
        raise ValueError("Expected exactly one FFmpeg loudnorm input statistics object")
    data = matches[0]

    def number(key, low, high, allow_negative_infinity=False):
        value = data.get(key)
        if allow_negative_infinity and value == "-inf":
            return None
        if type(value) not in (str, float, int):
            raise ValueError("Invalid FFmpeg statistic: " + key)
        try:
            parsed = float(value)
        except ValueError as exc:
            raise ValueError("Invalid FFmpeg statistic: " + key) from exc
        if not math.isfinite(parsed) or not low <= parsed <= high:
            raise ValueError("Non-finite/out-of-range FFmpeg statistic: " + key)
        return parsed

    integrated = number("input_i", -120, 20, True)
    peak = number("input_tp", -200, 40, True)
    return {
        "integrated_lufs": integrated,
        "true_peak_dbtp": peak,
        "loudness_range_lu": number("input_lra", 0, 120),
        "gating_threshold_lufs": number("input_thresh", -120, 20),
        "integrated_loudness_measured": integrated is not None,
        "true_peak_measured": peak is not None,
        "true_peak_or_loudness_measured": integrated is not None or peak is not None,
        "status": "measured" if integrated is not None else "silent_or_below_gate",
    }


class LoudnessAnalyzer:
    def __init__(self, executable=None):
        self.executable = executable

    def resolve(self):
        if self.executable is not None:
            path = Path(self.executable).expanduser()
            if not path.is_absolute():
                raise ValueError("FL_MCP_FFMPEG must be an absolute executable path")
        else:
            found = shutil.which("ffmpeg")
            if not found:
                try:
                    import imageio_ffmpeg

                    found = imageio_ffmpeg.get_ffmpeg_exe()
                except (ImportError, RuntimeError) as exc:
                    raise ValueError(
                        "FFmpeg unavailable: install the analysis extra or set FL_MCP_FFMPEG"
                    ) from exc
            path = Path(found)
        path = path.resolve(strict=True)
        if not path.is_file():
            raise ValueError("FFmpeg executable is not a file")
        return path

    def capabilities(self):
        try:
            path = self.resolve()
            before = file_fingerprint(path)
            version = run_bounded([str(path), "-hide_banner", "-version"], timeout=10)
            help_text = run_bounded(
                [str(path), "-hide_banner", "-h", "filter=loudnorm"], timeout=10
            )
            if not version.startswith("ffmpeg version ") or not all(
                word in help_text for word in ("loudnorm", "print_format", "dual_mono", "linear")
            ):
                raise ValueError("Configured executable lacks the required loudnorm filter")
            if file_fingerprint(path) != before:
                raise ValueError("FFmpeg executable changed during capability probe")
            return {
                "available": True, "engine": "ffmpeg/loudnorm",
                "executable": str(path), "executable_file": before,
                "version": version.splitlines()[0], "filter": FILTER,
                "method": "EBU R128; dynamic loudnorm input stats, 192 kHz true-peak detection",
                "normalizes_file": False, "conformance_certified": False,
                "mono_policy": "one channel; dual_mono=false",
                "limits": {"seconds": 600, "bytes": 512 * 1024 * 1024,
                           "timeout_seconds": TIMEOUT_SECONDS, "log_bytes": MAX_LOG_BYTES},
            }
        except (OSError, ValueError) as exc:
            return {"available": False, "reason": str(exc), "normalizes_file": False}

    def analyze(self, path, expected_file):
        stats = inspect_pcm_wav(path)
        before = {key: stats[key] for key in ("bytes", "sha256")}
        if before != expected_file:
            raise ValueError("Render changed after collection; refusing loudness analysis")
        engine = self.capabilities()
        if not engine["available"]:
            raise ValueError(engine["reason"])
        output = run_bounded([
            engine["executable"], "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info",
            "-i", str(path), "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-af", FILTER, "-f", "null", "-",
        ])
        measured = parse_input_stats(output)
        if file_fingerprint(path) != before:
            raise ValueError("Render changed during loudness analysis")
        if file_fingerprint(Path(engine["executable"])) != engine["executable_file"]:
            raise ValueError("FFmpeg executable changed during analysis")
        return {
            **measured, "file": before, "engine": engine,
            "sample_peak_dbfs": stats["peak_dbfs"],
            "true_peak_minus_sample_peak_db": (
                measured["true_peak_dbtp"] - stats["peak_dbfs"]
                if measured["true_peak_dbtp"] is not None and stats["peak_dbfs"] is not None
                else None
            ),
            "true_peak_below_zero_dbtp": (
                measured["true_peak_dbtp"] < 0 if measured["true_peak_dbtp"] is not None else None
            ),
            "listened": False, "mastering_approved": False,
        }
