# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Local evaluation harness: per-type precision/recall + leak rate.

Runs without AWS/Bedrock. Two baselines ship with the harness:

- ``regex``: a small deterministic recognizer set (email/SSN/phone/date)
  used only to exercise the scoring path locally. It is not the product
  detector; score real LLM detections with ``--predictions``.
- ``oracle``: expected detections, measuring the extraction/replacement
  stages end to end (leak rate should be 0).

Detection scoring is exact match on (normalized content, type).
End-to-end leak rate is the share of expected values still present in
the redacted text, checked with the same variant-aware matcher the
replacer uses, so case/format variants count as leaks.
"""

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.text_replacer import normalize_text, replace_pii_in_text  # noqa: E402
from seed_cases import SEED_CASES  # noqa: E402

_REGEX_RECOGNIZERS = [
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("phone", re.compile(r"\b\d{3}-\d{3}-\d{4}\b")),
    ("dob", re.compile(r"\b\d{4}-\d{2}-\d{2}\b")),
]


def regex_detect(text):
    """Harness-only deterministic baseline detector."""
    detections = []
    for pii_type, pattern in _REGEX_RECOGNIZERS:
        for match in pattern.finditer(text):
            detections.append({"content": match.group(0), "type": pii_type})
    return detections


def _key(detection):
    return (normalize_text(detection["content"]), detection["type"].lower())


def score_detections(cases, predictions_by_id):
    """Per-type and overall precision/recall/F1 (exact content+type)."""
    per_type = defaultdict(Counter)
    for case in cases:
        expected = Counter(_key(d) for d in case["expected"])
        predicted = Counter(
            _key(d) for d in predictions_by_id.get(case["id"], [])
        )
        for key in set(expected) | set(predicted):
            tp = min(expected[key], predicted[key])
            per_type[key[1]]["tp"] += tp
            per_type[key[1]]["fp"] += predicted[key] - tp
            per_type[key[1]]["fn"] += expected[key] - tp

    def metrics(counter):
        tp, fp, fn = counter["tp"], counter["fp"], counter["fn"]
        precision = tp / (tp + fp) if tp + fp else 1.0
        recall = tp / (tp + fn) if tp + fn else 1.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        return {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    overall = Counter()
    for counter in per_type.values():
        overall.update(counter)
    return {
        "per_type": {t: metrics(c) for t, c in sorted(per_type.items())},
        "overall": metrics(overall),
    }


def leak_rate(cases):
    """Share of expected values still present after replacement.

    Uses each case's mapping (oracle detections) and the product
    replacer; a value counts as leaked if the variant-aware matcher
    still finds it in the redacted text.
    """
    total = 0
    leaked = []
    per_format = defaultdict(Counter)
    for case in cases:
        redacted, _, _, _, _ = replace_pii_in_text(
            case["text"], case["mapping"]
        )
        for expected in case["expected"]:
            total += 1
            per_format[case["format"]]["total"] += 1
            _, found, _, _, _ = replace_pii_in_text(
                redacted, {expected["content"]: "X"}
            )
            if found:
                leaked.append(
                    {"case": case["id"], "content": expected["content"]}
                )
                per_format[case["format"]]["leaked"] += 1
    return {
        "total_expected": total,
        "leaked": len(leaked),
        "leak_rate": round(len(leaked) / total, 4) if total else 0.0,
        "leaks": leaked,
        "per_format": {
            fmt: {
                "total": c["total"],
                "leaked": c["leaked"],
                "leak_rate": round(c["leaked"] / c["total"], 4)
                if c["total"]
                else 0.0,
            }
            for fmt, c in sorted(per_format.items())
        },
    }


def run_eval(cases=None, predictions_by_id=None, detector="regex"):
    cases = SEED_CASES if cases is None else cases
    if predictions_by_id is None:
        if detector == "oracle":
            predictions_by_id = {c["id"]: c["expected"] for c in cases}
        else:
            predictions_by_id = {
                c["id"]: regex_detect(c["text"]) for c in cases
            }
    return {
        "detector": detector if predictions_by_id else "predictions",
        "cases": len(cases),
        "detection": score_detections(cases, predictions_by_id),
        "end_to_end": leak_rate(cases),
    }
