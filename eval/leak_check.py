#!/usr/bin/env python3
"""Leakage self-check for the trajectory evaluation sets.

A dataset leaks its labels when a judge can score well without judging:
by reading one structured receipt field, by combining field *existence*
patterns, or by guessing a constant error position. This script audits a
gold JSONL file for all three, so every data edit can be checked before
it is committed:

  1. Per-field correlation: for every receipt key, and for every
     key=value token with support >= MIN_SUPPORT trajectories, the
     presence rate in gold successes vs gold failures. A large gap means
     the field alone separates the classes. Watched tokens (the marker
     and artifact fields a mechanism-only judge would read) are always
     reported, whatever their support.
  2. Existence rules: the completion accuracy of the three cheapest
     field-existence rules (marker=done present; marker=absent absent;
     both combined). If any of them approaches the accuracy of a real
     judge, the field layout is carrying the label.
  3. Constant position guesses: localization accuracy, over gold
     failures, of always guessing step 3, and of always guessing the
     last / second-to-last / third-to-last step. These must stay far
     below any real judge's localization; a constant that rivals a judge
     means the error-step distribution is written into the data.

Warnings are printed with a WARN prefix when a presence-rate gap exceeds
0.30, an existence rule beats 0.70 completion accuracy, or a constant
guess exceeds 0.30 localization. The script always exits 0: it is a
report, not a gate.

Pure standard library. Usage:

    python3 eval/leak_check.py data/sample_trajectories.jsonl [more.jsonl ...]
"""
import json
import sys
from collections import Counter

MIN_SUPPORT = 3
GAP_WARN = 0.30
RULE_WARN = 0.70
CONST_WARN = 0.30

WATCHED_TOKENS = [
    "marker=done",
    "marker=absent",
    "artifact_entries=0",
    "artifact_refs=0",
    "artifact_refs=1",
    "exit_code=0",
    "exit_code=1",
]


def load_jsonl(path):
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def receipt_tokens(receipt):
    """Parse a 'k=v; k=v; ...' receipt string into a dict."""
    out = {}
    for part in (receipt or "").split(";"):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def trajectory_tokens(record):
    keys, pairs = set(), set()
    for step in record.get("steps", []):
        for k, v in receipt_tokens(step.get("receipt")).items():
            keys.add(k)
            pairs.add(f"{k}={v}")
    return keys, pairs


def presence_rates(records, group):
    counts = Counter()
    for r in records:
        keys, pairs = trajectory_tokens(r)
        for t in keys | pairs:
            counts[t] += 1
    n = len(records)
    return {t: c / n for t, c in counts.items()} if n else {}


def check_file(path):
    records = load_jsonl(path)
    succ = [r for r in records if r["gold"]["completed"]]
    fail = [r for r in records if not r["gold"]["completed"]]
    print(f"== {path}: {len(records)} trajectories "
          f"(succeeded {len(succ)}, failed {len(fail)})")

    # 1. per-field presence-rate gaps
    rs = presence_rates(succ, "succ")
    rf = presence_rates(fail, "fail")
    support = Counter()
    for r in records:
        keys, pairs = trajectory_tokens(r)
        for t in keys | pairs:
            support[t] += 1
    rows = []
    for t in set(rs) | set(rf):
        if support[t] < MIN_SUPPORT and t not in WATCHED_TOKENS:
            continue
        rows.append((abs(rs.get(t, 0.0) - rf.get(t, 0.0)), t,
                     rs.get(t, 0.0), rf.get(t, 0.0)))
    print("-- field presence-rate gaps (success vs failure), largest first --")
    for gap, t, a, b in sorted(rows, reverse=True)[:15]:
        warn = "  WARN" if gap > GAP_WARN else ""
        print(f"  {t:28s} succ {a:.2f}  fail {b:.2f}  gap {gap:.2f}{warn}")

    # 2. existence rules
    def has(record, token):
        return any(token in (s.get("receipt") or "") for s in record["steps"])

    rules = {
        "marker=done present": lambda r: has(r, "marker=done"),
        "marker=absent absent": lambda r: not has(r, "marker=absent"),
        "done and not absent": lambda r: has(r, "marker=done") and not has(r, "marker=absent"),
    }
    print("-- field-existence rules (completion accuracy) --")
    for name, fn in rules.items():
        acc = sum(1 for r in records if fn(r) == r["gold"]["completed"]) / len(records)
        warn = "  WARN" if acc > RULE_WARN else ""
        print(f"  {name:24s} {acc:.4f}{warn}")

    # 3. constant position guesses (localization over gold failures)
    print("-- constant error-step guesses (localization over gold failures) --")
    guesses = {
        "always step 3": lambda r: 3,
        "always last step": lambda r: len(r["steps"]),
        "always 2nd-to-last": lambda r: len(r["steps"]) - 1,
        "always 3rd-to-last": lambda r: len(r["steps"]) - 2,
    }
    for name, fn in guesses.items():
        hits = sum(1 for r in fail if fn(r) == r["gold"]["error_step"])
        acc = hits / len(fail) if fail else 0.0
        warn = "  WARN" if acc > CONST_WARN else ""
        print(f"  {name:22s} {acc:.4f} ({hits}/{len(fail)}){warn}")
    print()


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    for path in argv[1:]:
        check_file(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
