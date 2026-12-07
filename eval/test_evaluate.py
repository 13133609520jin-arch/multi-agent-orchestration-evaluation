"""Tests for eval/evaluate.py — run with: python3 -m pytest eval/"""
import importlib.util
import os

_HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("evaluate")
bl = _load("baselines")


def _gold(id_, completed, error_step=None, error_type=None):
    return {"id": id_, "gold": {"completed": completed, "error_step": error_step, "error_type": error_type}}


def _pred(completed, error_step=None, error_type=None):
    return {"completed": completed, "error_step": error_step, "error_type": error_type}


# ---------- format compliance (schema) ----------

def test_valid_completed_pred():
    assert ev.is_valid_pred(_pred(True)) is True


def test_valid_failed_pred():
    assert ev.is_valid_pred(_pred(False, 2, "false_completion")) is True


def test_completed_pred_with_error_fields_is_invalid():
    assert ev.is_valid_pred(_pred(True, 2, None)) is False
    assert ev.is_valid_pred(_pred(True, None, "false_completion")) is False


def test_failed_pred_missing_type_or_step_is_invalid():
    assert ev.is_valid_pred(_pred(False, None, "false_completion")) is False
    assert ev.is_valid_pred(_pred(False, 2, "")) is False
    assert ev.is_valid_pred(_pred(False, 2, None)) is False


def test_failed_pred_bool_step_is_invalid():
    # bool is a subclass of int; must be rejected explicitly
    assert ev.is_valid_pred(_pred(False, True, "false_completion")) is False


def test_non_dict_and_missing_pred_are_invalid():
    assert ev.is_valid_pred(None) is False
    assert ev.is_valid_pred("completed") is False
    assert ev.is_valid_pred({"completed": "yes"}) is False


# ---------- metric computation ----------

def _sample():
    gold = [
        _gold("g1", True),
        _gold("g2", True),
        _gold("g3", False, 2, "false_completion"),
        _gold("g4", False, 3, "stale_writeback"),
    ]
    preds = {
        "g1": _pred(True),
        "g2": _pred(False, 1, "false_completion"),   # false alarm on a success
        "g3": _pred(False, 2, "false_completion"),   # correct + localized
        "g4": _pred(True),                            # false pass
    }
    return gold, preds


def test_metric_counts():
    gold, preds = _sample()
    m = ev.compute_metrics(gold, preds)
    assert m["n"] == 4 and m["gold_failed"] == 2
    assert m["completion_hits"] == 2          # g1, g3
    assert m["localization_hits"] == 1       # g3 only
    assert m["false_passes"] == 1            # g4
    assert m["format_hits"] == 4


def test_error_type_distributions():
    gold, preds = _sample()
    m = ev.compute_metrics(gold, preds)
    assert m["gold_error_type_distribution"] == {"false_completion": 1, "stale_writeback": 1}
    # on gold failures, only g3 was predicted as failed, with its type
    assert m["pred_error_type_distribution_on_failed"] == {"false_completion": 1}


def test_missing_prediction_counts_as_format_violation_not_crash():
    gold = [_gold("g1", True), _gold("g2", False, 1, "silent_interruption")]
    m = ev.compute_metrics(gold, {})
    assert m["format_hits"] == 0
    assert m["completion_hits"] == 0
    assert m["false_passes"] == 0


# ---------- Wilson interval ----------

def test_wilson_interval_bounds_and_coverage():
    lo, hi = ev.wilson_interval(3, 15)
    assert 0.0 <= lo < 3 / 15 < hi <= 1.0


def test_wilson_interval_zero_n_is_nan():
    lo, hi = ev.wilson_interval(0, 0)
    assert lo != lo and hi != hi  # NaN


def test_wilson_interval_extremes():
    lo, hi = ev.wilson_interval(0, 10)
    assert lo == 0.0 and 0.0 < hi < 1.0
    lo, hi = ev.wilson_interval(10, 10)
    assert hi == 1.0 and 0.0 < lo < 1.0


# ---------- baselines ----------

def test_baseline_a_always_complete():
    rec = {"id": "x", "steps": []}
    assert bl.predict_a(rec) == {"completed": True, "error_step": None, "error_type": None}


def test_baseline_b_marker_logic():
    with_marker = {"id": "x", "steps": [{"action": "a", "receipt": "tool=write_result; marker=done; dispatch_id=D-1"}]}
    assert bl.predict_b(with_marker)["completed"] is True
    without = {"id": "y", "steps": [{"action": "a", "receipt": "tool=write_result; marker=absent"}]}
    pred = bl.predict_b(without)
    assert pred["completed"] is False and pred["error_step"] == 1


def test_baseline_c_constant():
    rec = {"id": "x", "steps": [{"action": "a", "receipt": "marker=done"}]}
    assert bl.predict_c(rec) == {"completed": False, "error_step": 3, "error_type": "false_completion"}


def test_baseline_d_keyword_rule():
    ok = {"id": "x", "steps": [{"action": "a", "receipt": "tool=write_result; marker=done"}]}
    assert bl.predict_d(ok)["completed"] is True
    absent = {"id": "y", "steps": [{"action": "a", "receipt": "tool=write_file; artifact_entries=0"},
                                  {"action": "b", "receipt": "tool=write_result; marker=absent"}]}
    pred = bl.predict_d(absent)
    assert pred["completed"] is False and pred["error_step"] == 1
    # marker present but an explicit absent marker elsewhere still fails it
    mixed = {"id": "z", "steps": [{"action": "a", "receipt": "marker=done"},
                                   {"action": "b", "receipt": "marker=absent"}]}
    assert bl.predict_d(mixed)["completed"] is False


# ---------- new metrics: type accuracy, joint, false fail, invalid ----------

def test_type_accuracy_joint_and_confusion():
    gold, preds = _sample()
    m = ev.compute_metrics(gold, preds)
    # on gold failures: g3 predicted failed (right step, right type), g4 false-passed
    assert m["type_denominator"] == 1
    assert m["type_hits"] == 1
    assert m["joint_hits"] == 1
    assert m["error_type_confusion"] == {"false_completion->false_completion": 1}


def test_type_confusion_records_mismatch():
    gold = [_gold("g1", False, 3, "stale_writeback")]
    preds = {"g1": _pred(False, 3, "stale_evidence")}  # right step, wrong type
    m = ev.compute_metrics(gold, preds)
    assert m["localization_hits"] == 1
    assert m["type_hits"] == 0
    assert m["joint_hits"] == 0
    assert m["error_type_confusion"] == {"stale_writeback->stale_evidence": 1}


def test_false_fail_rate_counts():
    gold, preds = _sample()
    m = ev.compute_metrics(gold, preds)
    assert m["gold_succeeded"] == 2
    assert m["false_fails"] == 1  # g2 predicted failed on a success


def test_invalid_pred_counts_as_wrong_everywhere():
    # completed=true but carries an error_step: schema-invalid.
    gold = [_gold("g1", True), _gold("g2", False, 2, "false_completion")]
    preds = {"g1": _pred(True, 2, None), "g2": _pred(True, 2, None)}
    m = ev.compute_metrics(gold, preds)
    assert m["format_hits"] == 0
    assert m["completion_hits"] == 0   # g1 would have matched under the old rule
    assert m["false_passes"] == 0      # invalid is not a consumable pass either
    assert m["localization_hits"] == 0


def test_duplicate_prediction_id_is_an_error(tmp_path, capsys):
    gold = tmp_path / "gold.jsonl"
    pred = tmp_path / "pred.jsonl"
    gold.write_text('{"id": "g1", "gold": {"completed": true, "error_step": null, "error_type": null}}\n', encoding="utf-8")
    line = '{"id": "g1", "pred": {"completed": true, "error_step": null, "error_type": null}}\n'
    pred.write_text(line + line, encoding="utf-8")
    rc = ev.main(["evaluate.py", str(gold), str(pred)])
    assert rc == 1
    assert "duplicate" in capsys.readouterr().err
