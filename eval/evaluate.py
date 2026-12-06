#!/usr/bin/env python3
"""Trajectory evaluation metrics for multi-agent orchestration.

Reads a gold JSONL file and a predictions JSONL file and computes the four
metrics defined in docs/evaluation-protocol.md:

  - completion accuracy
  - error localization accuracy
  - false pass rate
  - format compliance rate

Pure standard library. Usage:

    python3 eval/evaluate.py data/sample_trajectories.jsonl eval/sample_predictions.jsonl

Gold record:        {"id": ..., "gold": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}, ...}
Prediction record:  {"id": ..., "pred": {"completed": bool,
                     "error_step": int|null, "error_type": str|null}}
Extra fields in either file are ignored.
"""
import json
import sys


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


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    gold_records = load_jsonl(argv[1])
    pred_records = load_jsonl(argv[2])
    preds = {r["id"]: r.get("pred") for r in pred_records}

    n = len(gold_records)
    failed = [r for r in gold_records if not r["gold"]["completed"]]
    f = len(failed)

    completion_hits = 0
    format_hits = 0
    localization_hits = 0
    false_passes = 0

    for r in gold_records:
        gold = r["gold"]
        pred = preds.get(r["id"])
        if is_valid_pred(pred):
            format_hits += 1
        pred_completed = pred.get("completed") if isinstance(pred, dict) else None
        if pred_completed == gold["completed"]:
            completion_hits += 1
        if not gold["completed"]:
            if pred_completed is True:
                false_passes += 1
            elif pred_completed is False and pred.get("error_step") == gold["error_step"]:
                localization_hits += 1

    def fmt(num, den):
        if den == 0:
            return "n/a"
        return f"{num / den:.4f} ({num}/{den})"

    print(f"samples: {n} (gold_failed: {f})")
    print(f"completion_accuracy: {fmt(completion_hits, n)}")
    print(f"error_localization_accuracy: {fmt(localization_hits, f)}")
    print(f"false_pass_rate: {fmt(false_passes, f)}")
    print(f"format_compliance_rate: {fmt(format_hits, n)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
