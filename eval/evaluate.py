#!/usr/bin/env python3
"""Trajectory evaluation metrics for multi-agent orchestration.

Reads a gold JSONL file and a predictions JSONL file and computes the
metrics defined in docs/evaluation-protocol.md:

  - completion accuracy
  - error localization accuracy
  - step+type joint accuracy (both the error step and the error type right)
  - error type accuracy (over gold failures predicted as failed), with a
    gold-type x predicted-type confusion matrix
  - false pass rate (with a Wilson score 95% confidence interval)
  - false fail rate
  - format compliance rate

A prediction that fails the schema check (section 2.4 of the protocol)
counts as wrong on every metric: it cannot score a completion hit, a
localization hit or a type hit, whatever its `completed` field says.
Duplicate prediction ids are an error, not a silent overwrite.

It also reports the error-type distribution of the gold failures and of the
predictions made on those failures, so an aggregate false pass rate cannot
hide a single dominant error class.

Pure standard library. Usage:

    python3 eval/evaluate.py data/sample_trajectories.jsonl eval/sample_predictions.jsonl

Gold record:        {"id": ..., "gold": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}, ...}
Prediction record:  {"id": ..., "pred": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}}
Extra fields in either file are ignored (gold may carry e.g. a rationale).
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
    """preds: dict mapping record id -> pred dict (or None).

    A schema-invalid prediction counts as wrong everywhere: no completion
    hit, no localization hit, no type hit. On a gold failure it is neither
    a false pass nor a predicted failure; on a gold success it is not a
    false fail either (it made no consumable judgement at all) — it is
    only visible in the format compliance rate and as a missed hit.
    """
    n = len(gold_records)
    failed = [r for r in gold_records if not r["gold"]["completed"]]
    f = len(failed)
    succeeded = n - f

    completion_hits = 0
    format_hits = 0
    localization_hits = 0
    joint_hits = 0
    type_hits = 0
    type_denominator = 0
    false_passes = 0
    false_fails = 0
    gold_type_dist = Counter()
    pred_type_dist = Counter()
    confusion = Counter()  # (gold_type, pred_type) over gold failures predicted failed

    for r in gold_records:
        gold = r["gold"]
        pred = preds.get(r["id"])
        valid = is_valid_pred(pred)
        if valid:
            format_hits += 1
        if not gold["completed"]:
            gold_type_dist[gold["error_type"]] += 1
        if not valid:
            continue
        if pred["completed"] == gold["completed"]:
            completion_hits += 1
        if not gold["completed"]:
            if pred["completed"] is True:
                false_passes += 1
            else:
                type_denominator += 1
                pred_type_dist[pred.get("error_type")] += 1
                confusion[(gold["error_type"], pred.get("error_type"))] += 1
                if pred.get("error_type") == gold["error_type"]:
                    type_hits += 1
                if pred.get("error_step") == gold["error_step"]:
                    localization_hits += 1
                    if pred.get("error_type") == gold["error_type"]:
                        joint_hits += 1
        else:
            if pred["completed"] is False:
                false_fails += 1

    return {
        "n": n,
        "gold_failed": f,
        "gold_succeeded": succeeded,
        "completion_hits": completion_hits,
        "localization_hits": localization_hits,
        "joint_hits": joint_hits,
        "type_hits": type_hits,
        "type_denominator": type_denominator,
        "false_passes": false_passes,
        "false_fails": false_fails,
        "format_hits": format_hits,
        "false_pass_wilson95": wilson_interval(false_passes, f),
        "gold_error_type_distribution": dict(sorted(gold_type_dist.items())),
        "pred_error_type_distribution_on_failed": dict(sorted(pred_type_dist.items())),
        "error_type_confusion": {f"{g}->{p}": c for (g, p), c in sorted(confusion.items())},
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
    preds = {}
    for r in pred_records:
        rid = r["id"]
        if rid in preds:
            print(f"error: duplicate prediction id: {rid}", file=sys.stderr)
            return 1
        preds[rid] = r.get("pred")

    m = compute_metrics(gold_records, preds)
    lo, hi = m["false_pass_wilson95"]

    print(f"samples: {m['n']} (gold_failed: {m['gold_failed']})")
    print(f"completion_accuracy: {_fmt(m['completion_hits'], m['n'])}")
    print(f"error_localization_accuracy: {_fmt(m['localization_hits'], m['gold_failed'])}")
    print(f"step_type_joint_accuracy: {_fmt(m['joint_hits'], m['gold_failed'])}")
    print(f"error_type_accuracy: {_fmt(m['type_hits'], m['type_denominator'])}")
    print(f"false_pass_rate: {_fmt(m['false_passes'], m['gold_failed'])}")
    if m["gold_failed"]:
        print(f"false_pass_rate_wilson95: [{lo:.4f}, {hi:.4f}]")
    print(f"false_fail_rate: {_fmt(m['false_fails'], m['gold_succeeded'])}")
    print(f"format_compliance_rate: {_fmt(m['format_hits'], m['n'])}")
    print(f"gold_error_type_distribution: {_fmt_dist(m['gold_error_type_distribution'])}")
    print(f"pred_error_type_distribution_on_failed: {_fmt_dist(m['pred_error_type_distribution_on_failed'])}")
    print(f"error_type_confusion: {_fmt_dist(m['error_type_confusion'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
