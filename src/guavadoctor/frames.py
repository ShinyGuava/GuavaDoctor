"""Extract JPEG frames. Images are returned as bytes; FFmpeg never writes files itself."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .checks import frame_interval
from .ffmpeg import Tools, _NO_WINDOW, input_args

MAX_EDGE = 1280
SCALE = (f"scale=w='if(gte(iw,ih),min({MAX_EDGE},iw),-2)':h='if(gte(iw,ih),-2,min({MAX_EDGE},ih))'")


def extract(tools: Tools, path: Path, stream: dict, time_s: float, timeout: float = 120) -> bytes | None:
    """Return the first frame at or after time_s; near the end, the last available frame."""
    interval = frame_interval(stream) or 0.04
    for seek in dict.fromkeys([max(0.0, time_s), max(0.0, time_s - 1.5 * interval)]):
        args = [tools.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-ss", f"{seek:.6f}",
                *input_args(path), "-map", f"0:{stream['index']}", "-frames:v", "1",
                "-vf", SCALE, "-pix_fmt", "yuvj420p", "-c:v", "mjpeg", "-q:v", "3",
                "-f", "image2pipe", "pipe:1"]
        try:
            done = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                  timeout=max(0.1, timeout), creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired:
            return None
        if done.stdout.startswith(b"\xff\xd8"):
            return done.stdout
    return None


def even_times(count: int, duration: float) -> list[float]:
    """Centres of equal slices, which avoids the first and last frame."""
    return [round((i + 0.5) * duration / count, 3) for i in range(count)]
