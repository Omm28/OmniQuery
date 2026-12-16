import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "run_eval", Path(__file__).resolve().parent.parent / "eval" / "run_eval.py"
)
run_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_eval)
matches = run_eval.matches
grade = run_eval.grade


def test_whole_word_matching_avoids_false_positives():
    assert matches("The symbol is Au.", [["au"]])
    assert not matches("Because it is shiny.", [["au"]])
    assert matches("Jordan won 6 titles", [["6", "six"]])
    assert not matches("Jordan won 16 titles", [["6", "six"]])


def test_all_groups_must_match():
    groups = [["india"], ["new zealand"]]
    assert matches("India beat New Zealand by 96 runs", groups)
    assert not matches("India won the final", groups)


def test_accents_and_case_are_ignored():
    assert matches("KYLIAN MBAPPÉ", [["mbappe"]])
    assert matches("Spain won 1–0", [["1-0", "1–0"]])


def test_reject_phrase_fails_an_answer_that_also_matches():
    q = {"answers": [["manchester united"]], "reject": ["inter milan"]}
    assert grade("Next: Manchester United on 20 December", q)
    assert not grade("Next: Inter Milan on Dec 16. Later: Manchester United.", q)
