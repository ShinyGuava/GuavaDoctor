"""Run GuavaDoctor on the dataset and compare it with the construction ground truth.

Usage: python scripts/evaluate_dataset.py [--dataset dataset] [--out evaluation/results.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from fractions import Fraction
from pathlib import Path

from guavadoctor import __version__, expectations
from guavadoctor.ffmpeg import Tools
from guavadoctor.report import diagnose
from guavadoctor.rules import DEFAULTS

CODES = {"black": "VIDEO_BLACK_SEGMENT", "freeze": "VIDEO_FREEZE_SEGMENT",
         "silence": "AUDIO_SILENCE_SEGMENT"}


def overlap(a: dict, b: dict) -> float:
    return min(a["end_s"], b["end_s"]) - max(a["start_s"], b["start_s"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="dataset")
    parser.add_argument("--out", default="evaluation/results.json")
    options = parser.parse_args()
    root, tools = Path(options.dataset), Tools.locate()
    rows = []
    totals = {k: {"planted": 0, "detected": 0, "below_threshold": 0, "unexpected": 0,
                  "max_boundary_error_s": 0.0} for k in CODES}
    for truth in json.loads((root / "annotations.json").read_text(encoding="utf-8")):
        path = (root / truth["file_name"]).resolve()
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        wanted = [f"{k}={v}" for k, v in (truth["requirements"] or {}).items()]
        started = time.perf_counter()
        report, _ = diagnose(path, tools, "full", expectations.parse(wanted, "full"))
        elapsed = time.perf_counter() - started
        media = report["media"]
        video = next((s for s in media["streams"] if s["type"] == "video"), {})
        audio = any(s["type"] == "audio" for s in media["streams"])
        want = truth["media"]
        info_ok = (("present" if audio else "absent") == want["audio"]
                   and all(video.get(f"display_{k}") == want[k] for k in ("width", "height") if k in want)
                   and ("fps" not in want or Fraction(video["avg_fps"]) == Fraction(want["fps"]))
                   and (want["duration_s"] is None
                        or abs(media["duration_s"]["measured"] - want["duration_s"]) <= 0.1))
        row = {"file_name": truth["file_name"], "media_info_correct": info_ok, "segments": {},
               "unchanged": hashlib.sha256(path.read_bytes()).hexdigest() == before == truth["sha256"],
               "decode_error_reported": any(f["code"] == "MEDIA_DECODE_ERROR" for f in report["findings"]),
               "damaged": truth["damaged"],
               "violations_reported": [e["key"] for e in report["expectations"] if e["status"] == "fail"],
               "violations_expected": truth["violated_requirements"],
               "loudness": None, "elapsed_s": round(elapsed, 2)}
        for kind, code in CODES.items():
            found = [f["location"] for f in report["findings"] if f["code"] == code]
            total = totals[kind]
            details = []
            for planted in truth["segments"][kind]:
                total["planted"] += 1
                match = max(found, key=lambda f: overlap(f, planted), default=None)
                if match is None or overlap(match, planted) <= 0:
                    short = planted["end_s"] - planted["start_s"] < DEFAULTS[kind]["min_duration_s"]
                    total["below_threshold"] += short
                    details.append({"planted": planted, "detected": None, "below_threshold": short})
                    continue
                found.remove(match)
                error = max(abs(match["start_s"] - planted["start_s"]), abs(match["end_s"] - planted["end_s"]))
                total["detected"] += 1
                total["max_boundary_error_s"] = max(total["max_boundary_error_s"], round(error, 3))
                details.append({"planted": planted, "detected": [match["start_s"], match["end_s"]],
                                "boundary_error_s": round(error, 3)})
            total["unexpected"] += len(found)
            if details or found:
                row["segments"][kind] = {"matches": details, "unexpected": found}
        measured = report["measurements"]["audio_loudness"]
        if truth["audio_reference"]:
            row["loudness"] = {k: {"reference": v, "measured": measured[k]}
                               for k, v in truth["audio_reference"].items()}
        rows.append(row)
    result = {
        "environment": {"guavadoctor": __version__, "ffmpeg": tools.ffmpeg_version,
                        "python": platform.python_version(), "system": platform.platform()},
        "summary": {
            "files": len(rows), "media_info_correct": sum(r["media_info_correct"] for r in rows),
            "files_unchanged": sum(r["unchanged"] for r in rows),
            "requirement_results_correct": sum(
                sorted(r["violations_reported"]) == sorted(r["violations_expected"]) for r in rows),
            "decode_errors_correct": sum(r["damaged"] == r["decode_error_reported"] for r in rows),
            "segments": totals, "total_elapsed_s": round(sum(r["elapsed_s"] for r in rows), 2)},
        "files": rows,
    }
    out = Path(options.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
