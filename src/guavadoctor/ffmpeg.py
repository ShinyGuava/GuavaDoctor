"""Locate and run FFmpeg/FFprobe safely (argument arrays, timeouts, no shell)."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_FILTERS = {
    "blackdetect": "black segment detection",
    "freezedetect": "frozen picture detection",
    "silencedetect": "silence detection",
    "ebur128": "loudness and peak measurement",
    "metadata": "black and freeze detection",
    "ametadata": "silence detection",
    "scale": "frame extraction",
}
MAX_ERROR_SAMPLES = 5
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ToolMissing(Exception):
    def __init__(self, name: str):
        super().__init__(f"{name} was not found. Install FFmpeg or pass --ffmpeg-dir.")
        self.name = name


def find_tool(name: str, ffmpeg_dir: str | None = None) -> str | None:
    """Search --ffmpeg-dir, or PATH. The current directory is never searched implicitly."""
    exe = name + (".exe" if os.name == "nt" else "")
    if ffmpeg_dir:
        dirs = [Path(ffmpeg_dir), Path(ffmpeg_dir) / "bin"]
    else:
        entries = (e.strip('"') for e in os.environ.get("PATH", "").split(os.pathsep))
        dirs = [Path(e) for e in entries if e and os.path.isabs(e)]
    for directory in dirs:
        candidate = directory / exe
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.resolve())
    return None


@dataclass
class Tools:
    ffmpeg: str | None
    ffprobe: str | None
    ffmpeg_version: str | None = None
    ffprobe_version: str | None = None
    filters: set[str] = field(default_factory=set)

    @classmethod
    def locate(cls, ffmpeg_dir: str | None = None) -> "Tools":
        tools = cls(find_tool("ffmpeg", ffmpeg_dir), find_tool("ffprobe", ffmpeg_dir))
        if tools.ffmpeg:
            tools.ffmpeg_version = _version(tools.ffmpeg)
            listing = _capture([tools.ffmpeg, "-hide_banner", "-filters"])
            tools.filters = {m.group(1) for m in re.finditer(r"^\s*[A-Z.|]{2,3}\s+(\w+)\s", listing, re.M)}
        if tools.ffprobe:
            tools.ffprobe_version = _version(tools.ffprobe)
        return tools

    def missing_filters(self) -> list[str]:
        return [f for f in REQUIRED_FILTERS if f not in self.filters]


def _capture(args: list[str]) -> str:
    try:
        done = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                              creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", "replace")


def _version(path: str) -> str | None:
    match = re.search(r"version (\S+)", _capture([path, "-version"]))
    return match.group(1) if match else None


def input_args(path: Path) -> list[str]:
    """Input arguments that restrict FFmpeg to local files."""
    return ["-protocol_whitelist", "file", "-i", "file:" + str(path)]


@dataclass
class RunResult:
    returncode: int | None
    timed_out: bool
    stdout_lines: list[str]
    log_lines: list[str]       # info-level tail, used for the ebur128 summary
    error_count: int
    error_samples: list[str]
    filter_error: bool
    end_time_s: float | None   # last processed output time


_LOG_LEVEL = re.compile(r"\[(error|fatal|panic)\]\s*(.*)$")


def analyse(tools: Tools, path: Path, stream_index: int, filter_flag: str, filters: str,
            deadline: float) -> RunResult:
    """Decode one stream to the null muxer, collecting metadata, errors and progress."""
    args = [tools.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "level+info", "-nostats",
            "-progress", "pipe:2", "-max_error_rate", "1", *input_args(path),
            "-map", f"0:{stream_index}"]
    if filters:
        args += [filter_flag, filters]
    if filter_flag == "-vf":
        args += ["-fps_mode", "passthrough"]
    args += ["-f", "null", "-"]

    result = RunResult(None, False, [], [], 0, [], False, None)
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, creationflags=_NO_WINDOW)

    def read_stdout() -> None:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("lavfi."):
                result.stdout_lines.append(line)

    def read_stderr() -> None:
        for raw in proc.stderr:
            line = raw.decode("utf-8", "replace").rstrip()
            if line.startswith("out_time_us="):
                value = line.partition("=")[2]
                if value.lstrip("-").isdigit():
                    result.end_time_s = int(value) / 1e6
                continue
            match = _LOG_LEVEL.search(line)
            if match:
                # Timestamp complaints from the null muxer do not concern the input media.
                if "[null @" in line or "/null @" in line:
                    continue
                if "[AVFilterGraph" in line or "[Parsed_" in line:
                    result.filter_error = True
                result.error_count += 1
                sample = match.group(2).replace(str(path), path.name)
                if sample not in result.error_samples and len(result.error_samples) < MAX_ERROR_SAMPLES:
                    result.error_samples.append(sample[:300])
            else:
                result.log_lines.append(line)
                del result.log_lines[:-80]

    readers = [threading.Thread(target=t, daemon=True) for t in (read_stdout, read_stderr)]
    for reader in readers:
        reader.start()
    try:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        result.timed_out = True
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for reader in readers:
            reader.join(timeout=10)
    result.returncode = proc.returncode
    return result
