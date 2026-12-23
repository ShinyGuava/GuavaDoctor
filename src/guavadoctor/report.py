"""Build the diagnosis report (JSON is the source of truth) and its Markdown summary."""

from __future__ import annotations

import copy
import re
import time
from fractions import Fraction
from pathlib import Path

from . import __version__, checks, expectations, frames, probe, rules
from .ffmpeg import Tools

SCHEMA_VERSION = "0.1"
MAX_EVIDENCE_FRAMES = 12
STDOUT_LIMIT_PER_CODE = 20
CHECK_IDS = ["media.probe", "video.decode", "audio.decode", "video.black", "video.freeze",
             "audio.silence", "audio.loudness"]


def _round(value):
    return None if value is None else round(value, 3)


def diagnose(path: Path, tools: Tools, mode: str = "full", expected: dict | None = None,
             timeout: float = 1800, evidence: bool = False) -> tuple[dict, dict[str, bytes]]:
    """Return (report, {relative path: JPEG bytes}). The input is only ever opened for reading."""
    expected = expected or {}
    deadline = time.monotonic() + timeout
    status: dict[str, tuple[str, str | None]] = {}
    findings: list[dict] = []
    name = path.name.encode("utf-8", "replace").decode("utf-8")
    report = {
        "schema_version": SCHEMA_VERSION,
        "tool": {"name": "GuavaDoctor", "version": __version__, "developer": "ShinyGuava",
                 "homepage": "https://shinyguava.com/",
                 "ffmpeg": tools.ffmpeg_version, "ffprobe": tools.ffprobe_version},
        "input": {"name": name, "size_bytes": path.stat().st_size},
        "media": None,
        "scope": {"mode": mode, "selected_streams": [], "not_covered": []},
        "configuration": {"ruleset": rules.RULESET, "timeout_s": timeout},
        "measurements": {"audio_loudness": None},
    }

    def add(code, check, severity, message, *, impact=None, recommendation=None, stream=None,
            start=None, end=None, method, measured=None) -> dict:
        location = None
        if stream is not None or start is not None:
            location = {"stream_index": stream, "start_s": _round(start), "end_s": _round(end)}
        finding = {
            "id": f"F{len(findings) + 1:03d}", "code": code, "check_id": check, "severity": severity,
            "certainty": {"error": "confirmed", "warning": "possible"}.get(severity),
            "message": message, "impact": impact, "location": location,
            "evidence": {"method": method, "measured": measured or {}, "artifact_ids": []},
            "recommendation": recommendation, "related_ids": [],
        }
        findings.append(finding)
        return finding

    info = None
    try:
        info = probe.probe(tools, path, timeout)
        status["media.probe"] = ("completed", None)
    except probe.Unreadable:
        status["media.probe"] = ("failed", "MEDIA_UNREADABLE")
        add("MEDIA_UNREADABLE", "media.probe", "error",
            "The file could not be read as audio or video.",
            impact="No content could be checked.", recommendation=rules.UNREADABLE_RECOMMENDATION,
            method="ffprobe")
    except probe.ProbeTimeout:
        status["media.probe"] = ("failed", "TIMEOUT")

    video = info["video"] if info else None
    audio = info["audio"] if info else None
    kinds = {"video": video, "audio": audio}
    for check in CHECK_IDS[1:]:
        kind = check.split(".")[0]
        if info is None:
            status[check] = ("skipped", "PROBE_FAILED")
        elif kinds[kind] is None:
            status[check] = ("not_applicable", f"NO_{kind.upper()}_STREAM")
        else:
            status[check] = ("skipped", "MODE_QUICK")

    limits = expectations.limits(expected)
    config = checks.effective_config(rules.DEFAULTS, limits, video)
    segments: dict[str, list[dict]] = {"black": [], "freeze": [], "silence": []}
    segment_findings: dict[str, list[tuple[dict, dict]]] = {}

    if info:
        media = report["media"] = info["media"]
        scope = report["scope"]
        scope["selected_streams"] = [s["index"] for s in (video, audio) if s]
        for stream in media["streams"]:
            if stream["index"] not in scope["selected_streams"]:
                reason = "COVER_ART" if stream.get("attached_picture") else "NOT_SELECTED"
                scope["not_covered"].append(
                    {"item": f"stream:{stream['index']}:{stream['type']}", "reason": reason})
        if mode == "quick":
            scope["not_covered"].append({"item": "decoded_content", "reason": "MODE_QUICK"})

    if info and mode == "full":
        report["configuration"].update(config)
        runs = {}
        if video:
            runs["video"] = checks.check_video(tools, path, video, config, deadline)
            segments["black"], segments["freeze"] = runs["video"]["black"], runs["video"]["freeze"]
        if audio:
            runs["audio"] = checks.check_audio(tools, path, audio, config, deadline)
            segments["silence"] = runs["audio"]["silence"]
            if runs["audio"]["loudness"]:
                report["measurements"]["audio_loudness"] = {
                    "stream_index": audio["index"], **runs["audio"]["loudness"],
                    "method": "ffmpeg.ebur128", "note": rules.LOUDNESS_NOTE}
        for kind, run in runs.items():
            status.update(run["checks"])
            raw = run["run"]
            decode_failed = raw.error_count or run["checks"][f"{kind}.decode"][1] in (
                "DECODE_FAILED", "DECODE_INTERRUPTED")
            if decode_failed and not raw.filter_error:
                add("MEDIA_DECODE_ERROR", f"{kind}.decode", "error",
                    f"FFmpeg reported errors while decoding the {kind} stream.",
                    impact="Parts of the stream may be missing or damaged during playback.",
                    recommendation=rules.DECODE_RECOMMENDATION, stream=kinds[kind]["index"],
                    method="ffmpeg.decode",
                    measured={"error_count": raw.error_count,
                              "decoded_until_s": _round(raw.end_time_s),
                              "samples": raw.error_samples})

        spans = {k: r["span"] for k, r in runs.items()}
        measured = spans.get("video") if video else spans.get("audio")
        declared = media["duration_s"]["container"]
        media["duration_s"]["measured"] = _round(measured)
        media["duration_s"]["measured_from"] = "video" if video else "audio"
        ends = [r["run"].end_time_s for r in runs.values()]
        # The container covers its longest stream, so compare it only if all ends are known.
        others = [s["duration_s"] or 0 for s in media["streams"]
                  if s["index"] not in report["scope"]["selected_streams"]]
        if declared and all(ends) and all(spans.values()):
            longest = max(ends + others)
            tolerance = config["duration_consistency_tolerance_s"]
            if abs(declared - longest) > tolerance:
                add("MEDIA_DURATION_INCONSISTENT", "media.probe", "warning",
                    "The container duration differs from the decoded duration.",
                    impact="Players may show a wrong length, or part of the content may be missing.",
                    recommendation=rules.DURATION_RECOMMENDATION, method="comparison",
                    measured={"container_s": _round(declared), "decoded_s": _round(longest),
                              "tolerance_s": tolerance})

        for kind, rule in rules.SEGMENTS.items():
            segment_findings[kind] = []
            stream = audio if kind == "silence" else video
            for segment in segments[kind]:
                covering = None
                if kind == "freeze":
                    margin = rules.OVERLAP_MARGIN_S
                    covering = next((f for s, f in segment_findings["black"]
                                     if s["start"] - margin <= segment["start"]
                                     and segment["end"] <= s["end"] + margin), None)
                neutral = covering is not None or kind in limits
                finding = add(rule["code"], rule["check"], "info" if neutral else "warning",
                              rule["message"], impact=None if neutral else rule["impact"],
                              recommendation=None if neutral else rule["recommendation"],
                              stream=stream["index"], start=segment["start"], end=segment["end"],
                              method=rule["method"],
                              measured={"duration_s": _round(segment["end"] - segment["start"]),
                                        "closed_at_end_of_stream": segment["closed_at_end"]})
                if covering:
                    finding["message"] += " It lies inside a black segment and is not counted separately."
                    finding["related_ids"].append(covering["id"])
                    covering["related_ids"].append(finding["id"])
                else:
                    segment_findings[kind].append((segment, finding))

    facts = _facts(info, mode, status, segment_findings, report)
    results = expectations.evaluate(expected, facts)
    for entry in results:
        if entry["status"] != "fail":
            continue
        code, message, advice = rules.EXPECTED[entry["key"]]
        kind = expectations.LIMIT_KEYS.get(entry["key"])
        where, related = {}, []
        if kind:
            pairs = segment_findings[kind]
            segment, _ = max(pairs, key=lambda p: p[0]["end"] - p[0]["start"])
            where = {"start": segment["start"], "end": segment["end"],
                     "stream": (audio if kind == "silence" else video)["index"]}
            related = [f for s, f in pairs
                       if s["end"] - s["start"] > entry["expected"] + rules.LIMIT_EPSILON_S]
        finding = add(code, rules.SEGMENTS[kind]["check"] if kind else "media.probe", "error", message,
                      impact="The file does not meet the stated requirement.", recommendation=advice,
                      method="expectation",
                      measured={"expected": entry["expected"], "actual": entry["actual"]}, **where)
        entry["finding_id"] = finding["id"]
        for other in related:
            finding["related_ids"].append(other["id"])
            other["related_ids"].append(finding["id"])

    artifacts, images = [], {}
    if evidence and video and mode == "full":
        artifacts, images = _evidence(path, tools, video, findings, deadline)

    counts = {s: sum(f["severity"] == s for f in findings) for s in ("error", "warning", "info")}
    planned = [status[c] for c in CHECK_IDS if status[c][1] not in
               ("MODE_QUICK", "NO_VIDEO_STREAM", "NO_AUDIO_STREAM")]
    if status["media.probe"][0] == "failed":
        execution = "failed"
    else:
        execution = "complete" if all(s == "completed" for s, _ in planned) else "partial"
    outcomes = {e["status"] for e in results}
    expectation = ("not_requested" if not results else "fail" if "fail" in outcomes
                   else "unknown" if "unknown" in outcomes else "pass")
    if counts["error"] or counts["warning"]:
        review = "review_required"
    else:
        review = "unknown" if execution != "complete" or mode == "quick" else "clear"
    report["summary"] = {"execution_status": execution, "expectation_status": expectation,
                         "review_status": review, "counts": counts, "truncated": False}
    report["expectations"] = results
    report["checks"] = [{"id": c, "status": status[c][0], "reason": status[c][1]} for c in CHECK_IDS]
    report["findings"] = findings
    report["artifacts"] = artifacts
    return report, images


def _facts(info, mode, status, segment_findings, report) -> dict:
    if info is None:
        return {k: (None, "PROBE_FAILED") for k in expectations.KEYS}
    video, audio = info["video"], info["audio"]
    duration = report["media"]["duration_s"]
    facts = {
        "duration": ((duration["container"], None) if mode == "quick" else
                     (duration["measured"], "DURATION_NOT_MEASURED")),
        "audio": ("present" if audio else "absent", None),
    }
    for key, field in (("width", "display_width"), ("height", "display_height")):
        facts[key] = (video[field], None) if video else (None, "NO_VIDEO_STREAM")
    rate = video["avg_fps"] if video else None
    facts["fps"] = (round(float(Fraction(rate)), 6) if rate else None,
                    None if video else "NO_VIDEO_STREAM")
    for key, kind in expectations.LIMIT_KEYS.items():
        state, reason = status[rules.SEGMENTS[kind]["check"]]
        pairs = segment_findings.get(kind, [])
        longest = max((s["end"] - s["start"] for s, _ in pairs), default=0.0)
        complete = state == "completed"
        facts[key] = (_round(longest) if complete or pairs else None,
                      None if complete else reason)
    return facts


def _evidence(path, tools, video, findings, deadline) -> tuple[list, dict]:
    artifacts, images, by_range = [], {}, {}
    # Problems first, so that they are illustrated even when the image limit is reached.
    order = {"error": 0, "warning": 1, "info": 2}
    for finding in sorted(findings, key=lambda f: order[f["severity"]]):
        where = finding["location"]
        if finding["check_id"] not in ("video.black", "video.freeze") or not where:
            continue
        key = (where["start_s"], where["end_s"])
        if key not in by_range:
            if len(artifacts) >= MAX_EVIDENCE_FRAMES or time.monotonic() >= deadline:
                continue
            middle = round((key[0] + key[1]) / 2, 3)
            image = frames.extract(tools, path, video, middle, deadline - time.monotonic())
            if image is None:
                continue
            artifact = {"id": f"A{len(artifacts) + 1:03d}", "type": "frame",
                        "path": f"frames/{finding['id']}.jpg", "time_s": middle}
            artifacts.append(artifact)
            images[artifact["path"]] = image
            by_range[key] = artifact["id"]
        finding["evidence"]["artifact_ids"].append(by_range[key])
    return artifacts, images


def exit_code(report: dict, fail_on: str) -> int:
    summary = report["summary"]
    counts = summary["counts"]
    if summary["expectation_status"] == "fail" or counts["error"] or (
            fail_on == "warning" and counts["warning"]):
        return 1
    if summary["execution_status"] != "complete" or summary["expectation_status"] == "unknown":
        return 5
    return 0


def for_stdout(report: dict) -> dict:
    """Limit the number of findings per code; totals in summary.counts stay complete."""
    seen: dict[str, int] = {}
    kept = []
    for finding in report["findings"]:
        seen[finding["code"]] = seen.get(finding["code"], 0) + 1
        if seen[finding["code"]] <= STDOUT_LIMIT_PER_CODE:
            kept.append(finding)
    if len(kept) == len(report["findings"]):
        return report
    short = copy.deepcopy(report)
    short["findings"] = kept
    short["summary"]["truncated"] = True
    ids = {f["id"] for f in kept}
    for finding in short["findings"]:
        finding["related_ids"] = [i for i in finding["related_ids"] if i in ids]
    for entry in short["expectations"]:
        if entry["finding_id"] not in ids:
            entry["finding_id"] = None
    return short


def _md(value) -> str:
    """Escape untrusted text (file names, codec names, log samples) for Markdown."""
    if value is None:
        return "n/a"
    text = "".join(c if c.isprintable() else " " for c in str(value))
    return re.sub(r"([\\`*_\[\]<>|#~!&])", r"\\\1", text)


def _clock(finding: dict) -> str:
    where = finding["location"]
    if not where or where["start_s"] is None:
        return "whole file"
    return f"{where['start_s']:.3f}-{where['end_s']:.3f} s"


def to_markdown(report: dict) -> str:
    summary, media = report["summary"], report["media"]
    lines = [f"# GuavaDoctor report: {_md(report['input']['name'])}", "",
             f"- Execution: **{summary['execution_status']}** (mode: {report['scope']['mode']})",
             f"- Expectations: **{summary['expectation_status']}**",
             f"- Review: **{summary['review_status']}**",
             "- Findings: {error} error, {warning} warning, {info} info".format(**summary["counts"]), ""]
    if media:
        duration = media["duration_s"]
        lines += ["## Media", "",
                  f"- Container: {_md(media['container'])}, {report['input']['size_bytes']} bytes",
                  f"- Duration: container {_md(duration['container'])} s, "
                  f"measured {_md(duration['measured'])} s", ""]
        lines += ["| Stream | Type | Codec | Details |", "|---:|---|---|---|"]
        for s in media["streams"]:
            detail = ""
            if s["type"] == "video":
                detail = (f"{s['display_width']}x{s['display_height']} display, "
                          f"{_md(s['avg_fps'])} fps average, rotation {s['rotation_deg']}")
            elif s["type"] == "audio":
                detail = f"{_md(s['channels'])} channel(s), {_md(s['sample_rate'])} Hz"
            lines.append(f"| {s['index']} | {_md(s['type'])} | {_md(s['codec'])} | {detail} |")
        lines.append("")
    if report["expectations"]:
        lines += ["## Expectations", "", "| Requirement | Expected | Actual | Status |", "|---|---|---|---|"]
        for e in report["expectations"]:
            state = e["status"] + (f" ({e['reason']})" if e["reason"] else "")
            lines.append(f"| {_md(e['key'])} | {_md(e['expected'])} | {_md(e['actual'])} | {_md(state)} |")
        lines.append("")
    lines += ["## Findings", ""]
    if not report["findings"]:
        lines += ["No findings within the checked scope.", ""]
    for f in report["findings"]:
        certainty = f", {f['certainty']}" if f["certainty"] else ""
        lines += [f"### {f['id']} {f['code']} ({f['severity']}{certainty})", "",
                  f"- Where: {_clock(f)}", f"- {f['message']}"]
        measured = ", ".join(f"{k}={_md(v)}" for k, v in f["evidence"]["measured"].items())
        if measured:
            lines.append(f"- Measured: {measured}")
        if f["impact"]:
            lines.append(f"- Impact: {f['impact']}")
        if f["recommendation"]:
            lines.append(f"- Recommendation: {f['recommendation']}")
        if f["related_ids"]:
            lines.append(f"- Related: {', '.join(f['related_ids'])}")
        paths = {a["id"]: a["path"] for a in report["artifacts"]}
        for artifact in f["evidence"]["artifact_ids"]:
            lines.append(f"- Evidence: [{paths[artifact]}]({paths[artifact]})")
        lines.append("")
    if summary["truncated"]:
        lines += ["Some findings were omitted here. Use `--out` to save the complete list.", ""]
    loudness = report["measurements"]["audio_loudness"]
    if loudness:
        def unit(key, suffix):
            return "n/a" if loudness[key] is None else f"{loudness[key]:.1f} {suffix}"
        lines += ["## Audio measurements", "",
                  f"- Integrated loudness: {unit('integrated_lufs', 'LUFS')}",
                  f"- Loudness range: {unit('loudness_range_lu', 'LU')}",
                  f"- True peak: {unit('true_peak_dbtp', 'dBTP')}",
                  f"- Sample peak: {unit('sample_peak_dbfs', 'dBFS')}",
                  f"- {loudness['note']}", ""]
    lines += ["## Scope", "", "| Check | Status | Reason |", "|---|---|---|"]
    lines += [f"| {c['id']} | {c['status']} | {c['reason'] or ''} |" for c in report["checks"]]
    lines.append("")
    if report["scope"]["not_covered"]:
        lines += ["Not covered:", ""]
        lines += [f"- {_md(n['item'])} ({n['reason']})" for n in report["scope"]["not_covered"]]
        lines.append("")
    tool = report["tool"]
    lines += ["No findings does not mean that the media is free of defects.", "",
              f"GuavaDoctor {tool['version']}, FFmpeg {_md(tool['ffmpeg'])}. "
              "Developed by ShinyGuava, https://shinyguava.com/", ""]
    return "\n".join(lines)
