"""Content checks: decoding, black, freeze, silence, loudness."""

from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path

from .ffmpeg import RunResult, Tools, analyse
from .rules import MIN_SILENCE_S

METADATA = "mode=print:file=-:direct=1"


def frame_interval(stream: dict) -> float | None:
    return float(1 / Fraction(stream["avg_fps"])) if stream.get("avg_fps") else None


def effective_config(defaults: dict, limits: dict, video: dict | None) -> dict:
    """Lower minimum durations to a user's limit, but not below what can be measured."""
    config = {k: dict(v) if isinstance(v, dict) else v for k, v in defaults.items()}
    interval = (frame_interval(video) if video else None) or 0.04
    # freezedetect compares neighbouring frames, so one frame interval is never a freeze.
    floors = {"black": 0.0, "freeze": 1.5 * interval, "silence": MIN_SILENCE_S}
    for kind, floor in floors.items():
        limit = limits.get(kind)
        if limit is not None:
            entry = config[kind]
            entry["min_duration_s"] = round(max(floor, min(entry["min_duration_s"], limit)), 6)
    return config


def _segments(lines: list[str], prefix: str, end_time: float | None, minimum: float) -> list[dict]:
    found, start = [], None
    for line in lines:
        key, _, value = line.partition("=")
        if key == prefix + "_start":
            start = max(0.0, float(value))
        elif key == prefix + "_end" and start is not None:
            found.append({"start": start, "end": float(value), "closed_at_end": False})
            start = None
    if start is not None and end_time is not None and end_time > start:
        found.append({"start": start, "end": end_time, "closed_at_end": True})
    return [s for s in found if s["end"] - s["start"] >= minimum - 1e-6]


def _status(run: RunResult) -> tuple[str, str | None]:
    if run.timed_out:
        return ("partial" if run.end_time_s else "failed"), "TIMEOUT"
    if run.filter_error:
        return "failed", "FILTER_FAILED"
    if not run.end_time_s:
        return "failed", "DECODE_FAILED"
    if run.returncode != 0:
        return "partial", "DECODE_INTERRUPTED"
    return "completed", None


def _run(tools: Tools, path: Path, stream: dict, kind: str, parts: dict[str, str],
         needs: dict[str, tuple[str, ...]], deadline: float) -> dict:
    missing = {c for c, filters in needs.items() if any(f not in tools.filters for f in filters)}
    chain = [parts[c] for c in needs if c not in missing]
    if kind == "video" and chain:
        chain.append(f"metadata={METADATA}")
    run = analyse(tools, path, stream["index"], "-vf" if kind == "video" else "-af",
                  ",".join(chain), deadline)
    status, reason = _status(run)
    checks = {f"{kind}.decode": (status, reason)}
    for check in needs:
        if check in missing:
            checks[check] = ("failed", "FILTER_MISSING")
        elif status == "completed" and run.error_count:
            checks[check] = ("partial", "DECODE_ERRORS")
        else:
            checks[check] = (status, reason)
    span = None
    if run.end_time_s and not run.timed_out:
        span = max(0.0, run.end_time_s - (stream.get("start_offset_s") or 0.0))
    return {"run": run, "checks": checks, "span": span}


def check_video(tools: Tools, path: Path, stream: dict, config: dict, deadline: float) -> dict:
    black, freeze = config["black"], config["freeze"]
    out = _run(tools, path, stream, "video", {
        "video.black": f"blackdetect=d={black['min_duration_s']}:pic_th={black['picture_ratio']}"
                       f":pix_th={black['pixel_threshold']}",
        "video.freeze": f"freezedetect=n={freeze['noise_db']}dB:d={freeze['min_duration_s']}",
    }, {"video.black": ("blackdetect", "metadata"), "video.freeze": ("freezedetect", "metadata")},
        deadline)
    run = out["run"]
    out["black"] = _segments(run.stdout_lines, "lavfi.black", run.end_time_s, black["min_duration_s"])
    out["freeze"] = _segments(run.stdout_lines, "lavfi.freezedetect.freeze", run.end_time_s,
                              freeze["min_duration_s"])
    return out


def check_audio(tools: Tools, path: Path, stream: dict, config: dict, deadline: float) -> dict:
    silence = config["silence"]
    out = _run(tools, path, stream, "audio", {
        "audio.silence": f"silencedetect=n={silence['noise_db']}dB:d={silence['min_duration_s']}"
                         f",ametadata={METADATA}",
        "audio.loudness": "ebur128=peak=true+sample:framelog=quiet",
    }, {"audio.silence": ("silencedetect", "ametadata"), "audio.loudness": ("ebur128",)}, deadline)
    run = out["run"]
    out["silence"] = _segments(run.stdout_lines, "lavfi.silence", run.end_time_s,
                               silence["min_duration_s"])
    out["loudness"] = _loudness(run.log_lines)
    if out["loudness"] is None and out["checks"]["audio.loudness"][0] == "completed":
        out["checks"]["audio.loudness"] = ("inconclusive", "NO_MEASUREMENT")
    return out


def _loudness(log: list[str]) -> dict | None:
    """Parse the ebur128 end summary. Values without a finite measurement become None."""
    text = "\n".join(log)
    position = text.rfind("Integrated loudness:")
    if position < 0:
        return None
    text = text[position:]

    def value(pattern: str) -> float | None:
        match = re.search(pattern, text, re.S)
        if not match or "inf" in match.group(1) or "nan" in match.group(1):
            return None
        return float(match.group(1))

    integrated = value(r"\bI:\s*(\S+) LUFS")
    # ebur128 reports -70 LUFS (its absolute gate) when no block was loud or long enough.
    gated = integrated is None or integrated <= -70.0
    return {
        "integrated_lufs": None if gated else integrated,
        "loudness_range_lu": None if gated else value(r"LRA:\s*(\S+) LU\b"),
        "true_peak_dbtp": value(r"True peak:.*?Peak:\s*(\S+) dBFS"),
        "sample_peak_dbfs": value(r"Sample peak:.*?Peak:\s*(\S+) dBFS"),
        "below_measurement_gate": gated,
    }
