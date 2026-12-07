#!/usr/bin/env python3
"""Trajectory evaluation metrics for multi-agent orchestration.

Reads a gold JSONL file and a predictions JSONL file and computes the four
metrics defined in docs/evaluation-protocol.md:

  - completion accuracy
  - error localization accuracy
  - false pass rate (with a Wilson score 95% confidence interval)
  - format compliance rate

It also reports the error-type distribution of the gold failures and of the
predictions made on those failures, so an aggregate false pass rate cannot
hide a single dominant error class.

Pure standard library. Usage:

    python3 eval/evaluate.py data/sample_trajectories.jsonl eval/sample_predictions.jsonl

Gold record:        {"id": ..., "gold": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}, ...}
Prediction record:  {"id": ..., "pred": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}}
Extra fields in either file are ignored.
"""
import json
import math
import sys
from collections import Counter


def load_jsonl(path):
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def is_valid_pred(pred):
    """Schema check per docs/evaluation-protocol.md section 2.4."""
    if not isinstance(pred, dict):
        return False
    completed = pred.get("completed")
    if not isinstance(completed, bool):
        return False
    error_step = pred.get("error_step")
    error_type = pred.get("error_type")
    if completed:
        return error_step is None and error_type is None
    # completed is False: need an int step >= 1 (bool excluded) and a type string
    if isinstance(error_step, bool) or not isinstance(error_step, int) or error_step < 1:
        return False
    return isinstance(error_type, str) and len(error_type) > 0


def wilson_interval(successes, n, z=1.96):
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def compute_metrics(gold_records, preds):
    """preds: dict mapping record id -> pred dict (or None)."""
    n = len(gold_records)
    failed = [r for r in gold_records if not r["gold"]["completed"]]
    f = len(failed)

    completion_hits = 0
    format_hits = 0
    localization_hits = 0
    false_passes = 0
    gold_type_dist = Counter()
    pred_type_dist = Counter()

    for r in gold_records:
        gold = r["gold"]
        pred = preds.get(r["id"])
        if is_valid_pred(pred):
            format_hits += 1
        pred_completed = pred.get("completed") if isinstance(pred, dict) else None
        if pred_completed == gold["completed"]:
            completion_hits += 1
        if not gold["completed"]:
            gold_type_dist[gold["error_type"]] += 1
            if pred_completed is True:
                false_passes += 1
            elif pred_completed is False:
                pred_type_dist[pred.get("error_type")] += 1
                if pred.get("error_step") == gold["error_step"]:
                    localization_hits += 1

    return {
        "n": n,
        "gold_failed": f,
        "completion_hits": completion_hits,
        "localization_hits": localization_hits,
        "false_passes": false_passes,
        "format_hits": format_hits,
        "false_pass_wilson95": wilson_interval(false_passes, f),
        "gold_error_type_distribution": dict(sorted(gold_type_dist.items())),
        "pred_error_type_distribution_on_failed": dict(sorted(pred_type_dist.items())),
    }


def _fmt(num, den):
    if den == 0:
        return "n/a"
    return f"{num / den:.4f} ({num}/{den})"


def _fmt_dist(dist):
    if not dist:
        return "(none)"
    return ", ".join(f"{k}={v}" for k, v in dist.items())


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    gold_records = load_jsonl(argv[1])
    pred_records = load_jsonl(argv[2])
    preds = {r["id"]: r.get("pred") for r in pred_records}

    m = compute_metrics(gold_records, preds)
    lo, hi = m["false_pass_wilson95"]

    print(f"samples: {m['n']} (gold_failed: {m['gold_failed']})")
    print(f"completion_accuracy: {_fmt(m['completion_hits'], m['n'])}")
    print(f"error_localization_accuracy: {_fmt(m['localization_hits'], m['gold_failed'])}")
    print(f"false_pass_rate: {_fmt(m['false_passes'], m['gold_failed'])}")
    if m["gold_failed"]:
        print(f"false_pass_rate_wilson95: [{lo:.4f}, {hi:.4f}]")
    print(f"format_compliance_rate: {_fmt(m['format_hits'], m['n'])}")
    print(f"gold_error_type_distribution: {_fmt_dist(m['gold_error_type_distribution'])}")
    print(f"pred_error_type_distribution_on_failed: {_fmt_dist(m['pred_error_type_distribution_on_failed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
