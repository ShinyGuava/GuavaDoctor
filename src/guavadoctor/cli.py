"""Command line interface. Standard output carries results only."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from . import __version__, expectations, frames, probe, report
from .ffmpeg import REQUIRED_FILTERS, ToolMissing, Tools


class UsageError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        raise UsageError("INVALID_ARGUMENTS", message)


def _positive(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="guavadoctor", description="Verify and diagnose local media files.",
                    epilog="Developed by ShinyGuava, https://shinyguava.com/")
    parser.add_argument("--version", action="version", version=f"guavadoctor {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    doctor = commands.add_parser("doctor", help="check the FFmpeg installation")
    doctor.add_argument("--json", action="store_true")

    check = commands.add_parser("check", help="diagnose one media file")
    check.add_argument("file")
    check.add_argument("--mode", choices=["full", "quick"], default="full")
    check.add_argument("--expect", action="append", default=[], metavar="KEY=VALUE",
                       help="requirement to verify; repeatable. Keys: " + ", ".join(expectations.KEYS))
    check.add_argument("--out", help="directory for report.json, report.md and evidence frames")
    check.add_argument("--format", choices=["json", "md"], default="json",
                       help="standard output format when --out is not used")
    check.add_argument("--fail-on", choices=["error", "warning"], default="error")
    check.add_argument("--timeout", type=_positive, default=1800, help="total seconds (default 1800)")

    shots = commands.add_parser("frames", help="extract JPEG frames")
    shots.add_argument("file")
    shots.add_argument("--out", required=True)
    which = shots.add_mutually_exclusive_group(required=True)
    which.add_argument("--count", type=int, help="number of evenly spaced frames (1-100)")
    which.add_argument("--at", help="comma separated times in seconds")

    for command in (doctor, check, shots):
        command.add_argument("--ffmpeg-dir", help="directory containing ffmpeg and ffprobe")
    return parser


def _input(text: str) -> Path:
    if "://" in text or text == "-":
        raise UsageError("UNSUPPORTED_INPUT", "Only local files are supported, not URLs or stdin.")
    path = Path(text).absolute()
    if not path.is_file():
        raise UsageError("INPUT_NOT_FOUND", f"Not a regular file: {text}")
    try:
        probe.reject_playlists(path)
    except OSError as error:
        raise UsageError("INPUT_NOT_READABLE", f"Cannot open the input: {error.strerror}") from None
    return path


def _check_output(directory: Path, names: list[str]) -> None:
    if directory.exists() and not directory.is_dir():
        raise UsageError("OUTPUT_CONFLICT", f"Not a directory: {directory}")
    for name in names:
        if (directory / name).exists():
            raise UsageError("OUTPUT_CONFLICT", f"Refusing to overwrite: {directory / name}")


def _write_all(directory: Path, files: dict[str, bytes]) -> None:
    """Create new files only, and remove this run's files if writing is interrupted."""
    written: list[Path] = []
    try:
        for name, data in files.items():
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "xb") as handle:
                written.append(target)
                handle.write(data)
    except BaseException as error:
        for target in written:
            target.unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise UsageError("OUTPUT_NOT_WRITABLE", f"Cannot write output: {error}") from None
        raise


def _print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _require(tools: Tools, *names: str) -> None:
    for name in names:
        if not getattr(tools, name):
            raise ToolMissing(name)


def run_doctor(args) -> int:
    tools = Tools.locate(args.ffmpeg_dir)
    missing = tools.missing_filters() if tools.ffmpeg else []
    affected = []
    if not tools.ffprobe:
        affected.append("all checks")
    if not tools.ffmpeg:
        affected.append("full mode and frame extraction")
    affected += list(dict.fromkeys(REQUIRED_FILTERS[f] for f in missing))
    code = 3 if not (tools.ffmpeg and tools.ffprobe) else 5 if missing else 0
    result = {
        "status": "ready" if code == 0 else "incomplete", "guavadoctor": __version__,
        "python": sys.version.split()[0],
        "ffmpeg": {"path": tools.ffmpeg, "version": tools.ffmpeg_version},
        "ffprobe": {"path": tools.ffprobe, "version": tools.ffprobe_version},
        "missing_filters": missing, "affected": affected,
    }
    if args.json:
        _print_json(result)
    else:
        print(f"GuavaDoctor {__version__} (Python {result['python']}): {result['status']}")
        for name in ("ffmpeg", "ffprobe"):
            tool = result[name]
            print(f"{name}: {tool['version'] or 'NOT FOUND'}" + (f"  {tool['path']}" if tool["path"] else ""))
        if missing:
            print("Missing filters: " + ", ".join(missing))
        if affected:
            print("Affected: " + "; ".join(affected))
        if code == 3:
            print("Install FFmpeg (Windows: winget install Gyan.FFmpeg) or pass --ffmpeg-dir.")
    return code


def run_check(args) -> int:
    expected = expectations.parse(args.expect, args.mode)
    path = _input(args.file)
    out = Path(args.out).absolute() if args.out else None
    if out:
        _check_output(out, ["report.json", "report.md", "frames"])
    tools = Tools.locate(args.ffmpeg_dir)
    _require(tools, "ffprobe", *(["ffmpeg"] if args.mode == "full" else []))
    result, images = report.diagnose(path, tools, args.mode, expected, args.timeout, evidence=bool(out))
    code = report.exit_code(result, args.fail_on)
    if out:
        text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        _write_all(out, {**images, "report.md": report.to_markdown(result).encode("utf-8"),
                         "report.json": text.encode("utf-8")})
        _print_json({"exit_code": code, **result["summary"], "report_json": str(out / "report.json"),
                     "report_md": str(out / "report.md"), "evidence_frames": len(images)})
    elif args.format == "md":
        print(report.to_markdown(report.for_stdout(result)))
    else:
        _print_json(report.for_stdout(result))
    return code


def run_frames(args) -> int:
    path = _input(args.file)
    times: list[float] = []
    if args.at is not None:
        try:
            times = [float(t) for t in args.at.split(",")]
        except ValueError:
            raise UsageError("INVALID_ARGUMENTS", "--at needs comma separated seconds.") from None
        if any(not math.isfinite(t) or t < 0 for t in times):
            raise UsageError("INVALID_ARGUMENTS", "--at needs times of 0 or more.")
    if len(times) > 100 or args.count is not None and not 1 <= args.count <= 100:
        raise UsageError("INVALID_ARGUMENTS", "Between 1 and 100 frames can be extracted.")
    tools = Tools.locate(args.ffmpeg_dir)
    _require(tools, "ffprobe", "ffmpeg")
    try:
        info = probe.probe(tools, path, 120)
    except (probe.Unreadable, probe.ProbeTimeout):
        _print_json({"error": {"code": "MEDIA_UNREADABLE", "message": "The file could not be read."}})
        return 1
    video = info["video"]
    if not video:
        raise UsageError("NO_VIDEO_STREAM", "The file has no video stream to extract frames from.")
    duration = info["media"]["duration_s"]["container"]
    if args.count is not None:
        if not duration:
            raise UsageError("DURATION_UNKNOWN", "The duration is unknown; use --at instead.")
        times = frames.even_times(args.count, video["duration_s"] or duration)
    elif duration and any(t > duration for t in times):
        raise UsageError("INVALID_ARGUMENTS", f"--at is beyond the end of the file ({duration} s).")
    out = Path(args.out).absolute()
    names = [f"frame_{i:03d}_{t:.3f}s.jpg" for i, t in enumerate(times, 1)]
    _check_output(out, names)
    images, results = {}, []
    for name, moment in zip(names, times):
        image = frames.extract(tools, path, video, moment)
        if image:
            images[name] = image
        results.append({"time_s": moment, "path": str(out / name) if image else None})
    _write_all(out, images)
    _print_json({"status": "complete" if len(images) == len(times) else "partial", "frames": results,
                 "note": "Sampled frames do not represent the whole video."})
    return 0 if len(images) == len(times) else 5


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")

    def fail(code: int, name: str, message: str) -> int:
        _print_json({"error": {"code": name, "message": message}})
        return code

    try:
        args = build_parser().parse_args(argv)
        return {"doctor": run_doctor, "check": run_check, "frames": run_frames}[args.command](args)
    except UsageError as error:
        return fail(2, error.code, str(error))
    except expectations.ExpectationError as error:
        return fail(2, "INVALID_EXPECTATION", str(error))
    except probe.UnsupportedInput as error:
        return fail(2, "UNSUPPORTED_INPUT", str(error))
    except ToolMissing as error:
        return fail(3, f"{error.name.upper()}_NOT_FOUND", str(error))
    except KeyboardInterrupt:
        return fail(4, "INTERRUPTED", "Interrupted; no output files were kept.")
    except Exception as error:  # last resort: keep the machine-readable contract
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return fail(4, "INTERNAL_ERROR", type(error).__name__)
