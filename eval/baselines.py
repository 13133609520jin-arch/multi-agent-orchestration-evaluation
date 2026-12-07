#!/usr/bin/env python3
"""Rule-based baseline predictors for the trajectory evaluation sets.

Two deliberately naive baselines, used as comparison anchors in the README:

  Baseline A ("always complete"):
      predicts completed=true for every trajectory. This is what an
      acceptance process that rubber-stamps every self-report scores.

  Baseline B ("completion marker means complete"):
      predicts completed=true iff some step receipt records a newly written
      completion marker ("标记文件新增" entry); otherwise predicts
      completed=false with the error located at the last step and the error
      type guessed as "false_completion". This is a mechanism-only judge
      that trusts exactly one artifact and nothing else.

Both read only the trajectory steps (never the gold labels) and emit a
predictions JSONL in the format eval/evaluate.py consumes.

Usage:
    python3 eval/baselines.py data/sample_trajectories.jsonl
    # writes eval/baseline_a_predictions.jsonl and
    #        eval/baseline_b_predictions.jsonl (paths derived from --out-dir)
"""
import json
import os
import sys

MARKER_TOKEN = "标记文件新增"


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
    a_path = os.path.join(out_dir, f"baseline_a_predictions_{stem}.jsonl")
    b_path = os.path.join(out_dir, f"baseline_b_predictions_{stem}.jsonl")
    write_predictions(records, predict_a, a_path)
    write_predictions(records, predict_b, b_path)
    print(f"wrote {a_path} ({len(records)} predictions)")
    print(f"wrote {b_path} ({len(records)} predictions)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
