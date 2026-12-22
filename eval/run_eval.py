# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Run the local evaluation harness (no AWS/Bedrock required).

Usage:
    python eval/run_eval.py                 # regex baseline + leak rate
    python eval/run_eval.py --detector oracle
    python eval/run_eval.py --predictions preds.json
    python eval/run_eval.py --json

``preds.json`` maps case id -> [{"content": ..., "type": ...}, ...],
e.g. detections captured from a real model run.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import run_eval  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detector", choices=["regex", "oracle"], default="regex")
    parser.add_argument("--predictions", help="JSON file: case id -> detections")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()

    predictions = None
    if args.predictions:
        predictions = json.loads(Path(args.predictions).read_text())
    result = run_eval(predictions_by_id=predictions, detector=args.detector)

    if args.json:
        print(json.dumps(result, indent=2))
        return

    det = result["detection"]
    print(f"Cases: {result['cases']}  Detector: {result['detector']}")
    print(f"{'type':<16}{'P':>8}{'R':>8}{'F1':>8}{'TP':>5}{'FP':>5}{'FN':>5}")
    for pii_type, m in det["per_type"].items():
        print(
            f"{pii_type:<16}{m['precision']:>8.3f}{m['recall']:>8.3f}"
            f"{m['f1']:>8.3f}{m['tp']:>5}{m['fp']:>5}{m['fn']:>5}"
        )
    m = det["overall"]
    print(
        f"{'OVERALL':<16}{m['precision']:>8.3f}{m['recall']:>8.3f}"
        f"{m['f1']:>8.3f}{m['tp']:>5}{m['fp']:>5}{m['fn']:>5}"
    )
    e2e = result["end_to_end"]
    print(
        f"End-to-end leak rate: {e2e['leaked']}/{e2e['total_expected']} "
        f"= {e2e['leak_rate']:.3f}"
    )
    for leak in e2e["leaks"]:
        print(f"  LEAK {leak['case']}: {leak['content']}")


if __name__ == "__main__":
    main()
