"""The judging rules of scripts/eval_pathways.py. Running the eval itself needs a live stack."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "eval_pathways.py"
spec = importlib.util.spec_from_file_location("eval_pathways", SCRIPT)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def _step(title="Threat modelling", goal="Find risks", key_points=("List assets",), hours=4, urls=()):
    return {"title": title, "goal": goal, "key_points": list(key_points), "hours": hours,
            "resources": [{"kind": "reading", "title": "t", "url": u} for u in urls], "problem_sets": []}


def _result(name="x", steps=None, **more):
    return {"name": name, "expect": "generated", "kind": "generated", "status": "ready", "course_id": None,
            "steps": steps if steps is not None else [_step()], "books": [], "budget_note": None,
            "first_step_s": 4.0, "done_s": 9.0, "all_steps_s": 8.0, "dead": [], "unconfirmed": [], "error": None,
            **more}


def _failed(rules):
    return [rule for rule, ok, _ in rules if not ok]


def test_r1_passes_a_clean_security_pathway():
    assert _failed(ev.judge_r1(_result(steps=[_step("Secure Python services", urls=["https://a.example"])]))) == []


@pytest.mark.parametrize("step", [
    _step("Python basics"), _step("Harden a Django app"), _step("Flask security"),
    _step("SQL for analysts"), _step("Threats", key_points=["Introduction to Python"]),
])
def test_r1_fails_what_the_learner_already_knows(step):
    assert "teaches no Python basics, Django, Flask or SQL" in _failed(ev.judge_r1(_result(steps=[step])))


@pytest.mark.parametrize("step", [
    _step("Memory safety in C programming"), _step("Fuzzing", goal="Use Rust tools"),
    _step("Injection", key_points=["Stop SQL injection"]), _step("Bugs", key_points=["Pointer errors in C"]),
])
def test_r1_fails_another_language(step):
    assert "names no language other than Python or one in the background" in _failed(ev.judge_r1(_result(steps=[step])))


def test_r1_fails_a_repeated_url():
    steps = [_step(urls=["https://a.example"]), _step(urls=["https://a.example"])]
    assert _failed(ev.judge_r1(_result(steps=steps))) == ["no URL repeats"]


def test_r1_fails_a_pathway_that_did_not_build():
    assert _failed(ev.judge_r1(_result(status="failed", steps=[], error="boom")))


@pytest.mark.parametrize("hours, note, passes", [(143, None, True), (144, None, False), (200, "needs 40 weeks", True)])
def test_r2_fits_the_time_or_says_so(hours, note, passes):
    rules = ev.judge_r2(_result(steps=[_step(hours=hours)], budget_note=note))
    assert (not _failed(rules)) == passes


@pytest.mark.parametrize("change, problem", [
    ({}, None),
    ({"kind": "anchored"}, "expected generated"),
    ({"first_step_s": 10.5}, "first step"),
    ({"dead": ["https://d.example"]}, "dead"),
    ({"unconfirmed": ["A Book"]}, "unconfirmed"),
    ({"status": "failed", "error": "boom"}, "failed"),
])
def test_each_request_is_held_to_its_expectations(change, problem):
    found = ev.problems(_result(**change))
    assert (not found) if problem is None else any(problem in p for p in found)


def test_an_anchored_request_must_have_every_step_in_two_seconds():
    ok = _result(expect="anchored", kind="anchored", all_steps_s=1.9)
    assert ev.problems(ok) == [] and ev.problems({**ok, "all_steps_s": 2.1})


def test_the_report_puts_r1_and_r2_first():
    report = ev.render([_result(name="calculus"), _result(name="R1"), _result(name="R2")], "2026-12-16")
    assert report.index("## R1") < report.index("## R2") < report.index("## Summary") < report.index("## calculus")
    assert "PASS" in report


def test_the_fifteen_requests_and_two_rules_are_all_there():
    assert len(ev.REQUESTS) == 17 and [r[0] for r in ev.REQUESTS[-2:]] == ["R1", "R2"]
    assert sum(expect == "anchored" for _, expect, _ in ev.REQUESTS) == 8
    assert dict((n, b) for n, _, b in ev.REQUESTS)["R2"] == {
        "text": "data analyst", "background": "career switcher, no programming yet", "hours_per_week": 5, "weeks": 26}


def test_r1_allows_the_languages_in_the_learners_background():
    """Owner decision, 2026-12-16: Q2 lets a step name what the learner already works in."""
    body = {"background": "I work as a backend developer (Python, Django, SQL)"}
    steps = [_step("Injection", key_points=["SQL injection prevention"])]
    assert _failed(ev.judge_r1(_result(steps=steps, body=body))) == []
    # Still not a language from nowhere, and still no SQL lessons.
    steps = [_step("Fuzzing", goal="Use Rust tools"), _step("SQL basics")]
    assert _failed(ev.judge_r1(_result(steps=steps, body=body))) == [
        "teaches no Python basics, Django, Flask or SQL",
        "names no language other than Python or one in the background"]
