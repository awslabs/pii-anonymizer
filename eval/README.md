# Evaluation harness

Local, deterministic evaluation on labeled synthetic seed cases. No
AWS/Bedrock required.

```bash
python eval/run_eval.py                    # regex baseline + leak rate
python eval/run_eval.py --detector oracle  # replacement-stage upper bound
python eval/run_eval.py --predictions preds.json --json
```

- **Detection**: per-type and overall precision/recall/F1, exact match on
  (normalized content, type). The built-in `regex` detector is a harness
  baseline only, not the product detector. Score real model output by
  passing `--predictions` (case id → `[{"content", "type"}, ...]`).
- **End-to-end leak rate**: share of expected values still present after
  replacement with each case's synthetic mapping, checked with the
  variant-aware matcher (case/format variants count as leaks).

Seed cases (`seed_cases.py`) cover txt, xlsx numeric cells, JSON
keys/numeric values, DOCX header/footer text, replacement variants, and
benign controls. All values are synthetic. Add cases there; keep labels
exact so regressions show up as metric movement.
