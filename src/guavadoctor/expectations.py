"""Parse and evaluate user expectations given as key=value."""

from __future__ import annotations

import math
from fractions import Fraction

from .rules import LIMIT_EPSILON_S

LIMIT_KEYS = {"max_black_duration": "black", "max_freeze_duration": "freeze",
              "max_silence_duration": "silence"}
TOLERANCES = {"duration_tolerance": ("duration", 0.1), "fps_tolerance": ("fps", 0.01)}
KEYS = ["duration", "duration_tolerance", "width", "height", "fps", "fps_tolerance", "audio",
        *LIMIT_KEYS]


class ExpectationError(ValueError):
    pass


def parse(items: list[str], mode: str) -> dict:
    out: dict = {}
    for item in items:
        key, sep, text = item.partition("=")
        key, text = key.strip(), text.strip()
        if not sep or key not in KEYS:
            raise ExpectationError(f"Unknown expectation {item!r}. Valid keys: {', '.join(KEYS)}")
        if key in out:
            raise ExpectationError(f"Expectation {key!r} was given more than once.")
        out[key] = _value(key, text)
    for tolerance, (base, _) in TOLERANCES.items():
        if tolerance in out and base not in out:
            raise ExpectationError(f"{tolerance} requires {base}.")
    if mode == "quick" and any(k in out for k in LIMIT_KEYS):
        raise ExpectationError("max_* expectations need content analysis; use --mode full.")
    if out.get("audio") == "absent" and "max_silence_duration" in out:
        raise ExpectationError("audio=absent conflicts with max_silence_duration.")
    return out


def _value(key: str, text: str):
    if key == "audio":
        if text not in ("present", "absent"):
            raise ExpectationError("audio must be 'present' or 'absent'.")
        return text
    try:
        if key in ("width", "height"):
            number = int(text)
        elif key == "fps":
            number = float(Fraction(text))
        else:
            number = float(text)
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ExpectationError(f"Invalid value for {key}: {text!r}") from None
    must_be_positive = key in ("duration", "width", "height", "fps")
    if not math.isfinite(number) or number < 0 or (must_be_positive and number == 0):
        raise ExpectationError(f"Invalid value for {key}: {text!r}")
    return number


def limits(expected: dict) -> dict:
    return {kind: expected[key] for key, kind in LIMIT_KEYS.items() if key in expected}


def evaluate(expected: dict, facts: dict) -> list[dict]:
    """Compare with facts: {key: (actual or None, reason when it cannot be verified)}."""
    results = []
    for key in KEYS:
        if key not in expected or key in TOLERANCES:
            continue
        want = expected[key]
        actual, reason = facts[key]
        entry = {"key": key, "expected": want, "actual": actual, "status": "unknown",
                 "reason": None, "finding_id": None}
        tolerance = 0.0
        for name, (base, default) in TOLERANCES.items():
            if base == key:
                tolerance = entry["tolerance"] = expected.get(name, default)
        if key in LIMIT_KEYS:
            exceeded = actual is not None and actual > want + LIMIT_EPSILON_S
            # An observed excess is conclusive even if the rest of the file was not analysed.
            entry["status"] = "fail" if exceeded else "unknown" if reason else "pass"
        elif actual is not None:
            if key == "audio":
                ok = actual == want
            else:
                ok = abs(actual - want) <= tolerance + 1e-6
            entry["status"] = "pass" if ok else "fail"
        if entry["status"] == "unknown":
            entry["reason"] = reason or "VALUE_UNAVAILABLE"
        results.append(entry)
    return results
