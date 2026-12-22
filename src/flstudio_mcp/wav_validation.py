"""Bounded PCM WAV measurements using Python's public wave module."""

import hashlib
import math
import os
import struct
import wave

MAX_AUDIO_BYTES = 512 * 1024 * 1024
MAX_DURATION_SECONDS = 600


def file_fingerprint(path, maximum=MAX_AUDIO_BYTES):
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not 0 < before.st_size <= maximum:
            raise ValueError("Output is empty or exceeds supported file size")
        digest = hashlib.sha256()
        total = 0
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            total += len(block)
            if total > maximum:
                raise ValueError("Output grew beyond supported file size")
            digest.update(block)
        after = os.fstat(stream.fileno())

    def identity(row):
        return row.st_size, row.st_mtime_ns, row.st_ino

    if identity(before) != identity(after) or identity(after) != identity(path.stat()):
        raise ValueError("Output changed while being read; collect after export finishes")
    return {"bytes": after.st_size, "sha256": digest.hexdigest()}


def inspect_pcm_wav(path):
    before = file_fingerprint(path)
    try:
        with wave.open(str(path), "rb") as source:
            channels, width, rate, frames = (
                source.getnchannels(),
                source.getsampwidth(),
                source.getframerate(),
                source.getnframes(),
            )
            if source.getcomptype() != "NONE" or width not in (2, 3, 4) or channels not in (1, 2):
                raise ValueError("Supported WAV: integer PCM16/24/32, mono/stereo")
            if not 8000 <= rate <= 192000 or not 0 < frames / rate <= MAX_DURATION_SECONDS:
                raise ValueError("Unsupported sample rate or duration (maximum 600 seconds)")
            scale, peak, energy, fullscale, seen = 2 ** (8 * width - 1), 0.0, 0.0, 0, 0
            channel_peaks, leading, trailing, longest, quiet_run = [0.0] * channels, 0, 0, 0, 0
            has_signal = False
            while True:
                block = source.readframes(4096)
                if not block:
                    break
                if len(block) % (width * channels):
                    raise ValueError("Truncated PCM frame")
                values = (
                    (row[0] for row in struct.iter_unpack("<h" if width == 2 else "<i", block))
                    if width in (2, 4)
                    else (
                        int.from_bytes(block[i : i + 3], "little", signed=True)
                        for i in range(0, len(block), 3)
                    )
                )
                frame_peak = 0.0
                for i, sample in enumerate(values):
                    magnitude = abs(sample) / scale
                    peak = max(peak, magnitude)
                    channel_peaks[i % channels] = max(channel_peaks[i % channels], magnitude)
                    energy += (sample / scale) ** 2
                    fullscale += sample in (-scale, scale - 1)
                    frame_peak = max(frame_peak, magnitude)
                    if (i + 1) % channels == 0:
                        seen += 1
                        if frame_peak <= 1e-4:
                            quiet_run += 1
                            if not has_signal:
                                leading += 1
                            longest = max(longest, quiet_run)
                        else:
                            has_signal = True
                            quiet_run = 0
                        frame_peak = 0.0
            trailing = quiet_run
            if seen != frames:
                raise ValueError("WAV data shorter than declared frame count")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Unsupported or incomplete PCM WAV: " + str(exc)) from exc
    after = file_fingerprint(path)
    if before != after:
        raise ValueError("WAV changed during analysis; collect after export finishes")
    rms = math.sqrt(energy / (frames * channels))
    return {
        **after,
        "sample_rate": rate,
        "channels": channels,
        "bits_per_sample": width * 8,
        "frames": frames,
        "duration_seconds": frames / rate,
        "peak": peak,
        "channel_peaks": channel_peaks,
        "rms": rms,
        "peak_dbfs": 20 * math.log10(peak) if peak else None,
        "rms_dbfs": 20 * math.log10(rms) if rms else None,
        "integer_full_scale_samples": fullscale,
        "silence_threshold": 1e-4,
        "leading_silence_seconds": leading / rate,
        "trailing_silence_seconds": trailing / rate,
        "longest_silence_seconds": longest / rate,
        "listened": False,
        "true_peak_or_loudness_measured": False,
    }
