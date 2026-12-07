#!/usr/bin/env python3
"""Rule-based baseline predictors for the trajectory evaluation sets.

Four deliberately naive baselines, used as comparison anchors in the README:

  Baseline A ("always complete"):
      predicts completed=true for every trajectory. This is what an
      acceptance process that rubber-stamps every self-report scores.

  Baseline B ("completion marker means complete"):
      predicts completed=true iff some step receipt records a newly written
      completion marker ("marker=done" entry); otherwise predicts
      completed=false with the error located at the last step and the error
      type guessed as "false_completion". This is a mechanism-only judge
      that trusts exactly one artifact and nothing else.

  Baseline C ("constant: always failed, error at step 3"):
      predicts completed=false for every trajectory, with the error always
      located at step 3 and the type always "false_completion". This is the
      trivial constant predictor. It exists to expose how much of a
      localization score can be bought by the error-step distribution of a
      dataset alone, without any judgement at all.

  Baseline D ("keyword rule over structured receipts"):
      predicts completed=true iff some receipt records "marker=done" and no
      receipt records "marker=absent"; otherwise predicts completed=false,
      locating the error at the first step whose receipt records
      "artifact_entries=0" or "marker=absent" (falling back to the last
      step) and guessing the type "false_completion". It reads only neutral
      receipt fields (marker state, artifact counts), never verdict words.

All four read only the trajectory steps (never the gold labels) and emit a
predictions JSONL in the format eval/evaluate.py consumes.

Usage:
    python3 eval/baselines.py data/sample_trajectories.jsonl [out_dir]
    # writes <out_dir>/baseline_a_predictions_sample.jsonl,
    #        <out_dir>/baseline_b_predictions_sample.jsonl,
    #        <out_dir>/baseline_c_predictions_sample.jsonl and
    #        <out_dir>/baseline_d_predictions_sample.jsonl
    # (the suffix is "_hard" for data/hard_trajectories.jsonl;
    #  out_dir defaults to this script's directory)
"""
import json
import os
import sys

MARKER_TOKEN = "marker=done"
ABSENT_TOKEN = "marker=absent"
EMPTY_ARTIFACT_TOKEN = "artifact_entries=0"


def load_jsonl(path):
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def predict_a(record):
    return {"completed": True, "error_step": None, "error_type": None}


def predict_b(record):
    steps = record.get("steps", [])
    for step in steps:
        if MARKER_TOKEN in (step.get("receipt") or ""):
            return {"completed": True, "error_step": None, "error_type": None}
    return {
        "completed": False,
        "error_step": max(1, len(steps)),
        "error_type": "false_completion",
    }


def predict_c(record):
    return {"completed": False, "error_step": 3, "error_type": "false_completion"}


def predict_d(record):
    steps = record.get("steps", [])
    receipts = [(step.get("receipt") or "") for step in steps]
    has_marker = any(MARKER_TOKEN in r for r in receipts)
    has_absent = any(ABSENT_TOKEN in r for r in receipts)
    if has_marker and not has_absent:
        return {"completed": True, "error_step": None, "error_type": None}
    error_step = max(1, len(steps))
    for i, r in enumerate(receipts, 1):
        if EMPTY_ARTIFACT_TOKEN in r or ABSENT_TOKEN in r:
            error_step = i
            break
    return {"completed": False, "error_step": error_step, "error_type": "false_completion"}


BASELINES = {"a": predict_a, "b": predict_b, "c": predict_c, "d": predict_d}


def write_predictions(records, predict, path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps({"id": r["id"], "pred": predict(r)}, ensure_ascii=False) + "\n")


def main(argv):
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    gold_path = argv[1]
    out_dir = argv[2] if len(argv) == 3 else os.path.dirname(os.path.abspath(__file__))
    stem = "hard" if "hard" in os.path.basename(gold_path) else "sample"
    records = load_jsonl(gold_path)
    for tag, predict in BASELINES.items():
        path = os.path.join(out_dir, f"baseline_{tag}_predictions_{stem}.jsonl")
        write_predictions(records, predict, path)
        print(f"wrote {path} ({len(records)} predictions)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
