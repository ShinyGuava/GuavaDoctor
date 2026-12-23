"""Media information and stream selection, based on FFprobe."""

from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path

from .ffmpeg import Tools, _NO_WINDOW, input_args

PLAYLIST_FORMATS = {"hls", "dash", "concat", "concatf", "imf", "sdp", "rtsp"}


class UnsupportedInput(Exception):
    """The input is a type that GuavaDoctor deliberately refuses."""


class Unreadable(Exception):
    """FFprobe could not identify usable media."""


class ProbeTimeout(Exception):
    pass


def reject_playlists(path: Path) -> None:
    """Refuse playlist-like text files before FFprobe can follow their references."""
    with open(path, "rb") as handle:
        head = handle.read(4096).lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith((b"#EXTM3U", b"ffconcat", b"[playlist]")) or b"<MPD" in head[:2048]:
        raise UnsupportedInput("Playlists are not supported; pass a single local media file.")


def _number(value, cast=float):
    try:
        return cast(value)
    except (TypeError, ValueError):
        return None


def _rational(value) -> str | None:
    try:
        ratio = Fraction(str(value).replace(":", "/"))
    except (ValueError, ZeroDivisionError):
        return None
    return f"{ratio.numerator}/{ratio.denominator}" if ratio > 0 else None


def probe(tools: Tools, path: Path, timeout: float) -> dict:
    """Return {'media': public info, 'video': stream|None, 'audio': stream|None}."""
    args = [tools.ffprobe, "-v", "error", "-of", "json", "-show_format", "-show_streams",
            *input_args(path)]
    try:
        done = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=max(0.1, timeout), creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ProbeTimeout() from None
    try:
        raw = json.loads(done.stdout.decode("utf-8", "replace") or "{}")
    except json.JSONDecodeError:
        raw = {}
    fmt = raw.get("format") or {}
    names = set((fmt.get("format_name") or "").split(","))
    if names & PLAYLIST_FORMATS:
        raise UnsupportedInput("Playlists are not supported; pass a single local media file.")
    if any(n == "image2" or n.endswith("_pipe") for n in names):
        raise UnsupportedInput("Still images are not supported in this version.")
    streams = [_stream(s) for s in raw.get("streams") or []]
    if done.returncode != 0 or "tty" in names or not any(
            s["type"] in ("video", "audio") for s in streams):
        raise Unreadable()

    start = _number(fmt.get("start_time")) or 0.0
    for stream in streams:
        own = stream.pop("_start")
        stream["start_offset_s"] = round(max(0.0, own - start), 6) if own is not None else None
    media = {
        "container": fmt.get("format_name"),
        "duration_s": {"container": _number(fmt.get("duration")), "measured": None},
        "bit_rate": _number(fmt.get("bit_rate"), int),
        "streams": streams,
    }
    return {"media": media, "video": _select(streams, "video"), "audio": _select(streams, "audio")}


def _stream(raw: dict) -> dict:
    disposition = raw.get("disposition") or {}
    out = {
        "index": raw.get("index"),
        "type": raw.get("codec_type") or "unknown",
        "codec": raw.get("codec_name"),
        "default": bool(disposition.get("default")),
        "bit_rate": _number(raw.get("bit_rate"), int),
        "duration_s": _number(raw.get("duration")),
        "_start": _number(raw.get("start_time")),
    }
    if out["type"] == "video":
        width, height = _number(raw.get("width"), int), _number(raw.get("height"), int)
        rotation = 0
        for side in raw.get("side_data_list") or []:
            if "rotation" in side:
                rotation = int(_number(side["rotation"]) or 0)
        swap = rotation % 180 == 90
        sar = _rational(raw.get("sample_aspect_ratio"))
        out.update({
            "attached_picture": bool(disposition.get("attached_pic")
                                     or disposition.get("timed_thumbnails")),
            "coded_width": width, "coded_height": height,
            "display_width": height if swap else width,
            "display_height": width if swap else height,
            "rotation_deg": rotation,
            "sample_aspect_ratio": sar,
            "square_pixels": None if sar is None else sar == "1/1",
            "avg_fps": _rational(raw.get("avg_frame_rate")),
            "pixel_format": raw.get("pix_fmt"),
        })
    elif out["type"] == "audio":
        out.update({"channels": _number(raw.get("channels"), int),
                    "channel_layout": raw.get("channel_layout"),
                    "sample_rate": _number(raw.get("sample_rate"), int)})
    return out


def _select(streams: list[dict], kind: str) -> dict | None:
    """Prefer the default stream, then the first. Cover art is never selected."""
    usable = [s for s in streams if s["type"] == kind and not s.get("attached_picture")]
    return next((s for s in usable if s["default"]), usable[0] if usable else None)
