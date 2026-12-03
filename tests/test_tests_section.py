"""SECTION 4 of 4 - Tests (assessments).

Open Tests, look at Pending and Completed, attempt one pending assessment to the end, then:
it cannot be attempted again, it is listed under Completed, and it has a tick there.
Flow: screens/tests_flow.py. Report: reports/tests_section_report.md.

Attempting an assessment uses it up for this student. When nothing is pending the attempt
test is skipped (and says so) - a teacher has to assign a new test for the next run.
"""
import pytest

from screens.home_screen import HomeScreen
from screens.tests_flow import TestsFlow


@pytest.fixture(scope="module")
def tests_run(alt):
    HomeScreen(alt).ensure_home()
    flow = TestsFlow(alt)
    try:
        result = flow.run()
    finally:
        print("\n" + flow.write_report())
        try:
            flow.to_tabs()
            HomeScreen(alt).ensure_home()
        except Exception:
            pass
    return result


@pytest.mark.tests_flow
def test_tests_pending_and_completed_lists_open(tests_run):
    # reaching this point means both tabs opened and their rows were read
    for row in tests_run.completed_before:
        assert row["tick"], f"completed test {row['name']!r} has no tick"


@pytest.mark.tests_flow
def test_tests_attempt_a_pending_assessment(tests_run):
    if tests_run.ended == "no pending tests":
        pytest.skip("no pending assessment for this student - ask a teacher to assign one")
    assert tests_run.ended == "result shown", f"assessment was not completed: {tests_run.ended}"
    broken = [f"Q{q.number} {q.type}: {q.outcome}" for q in tests_run.questions if q.outcome.startswith("no ")]
    assert not broken, "question(s) could not be answered: " + "; ".join(broken)


@pytest.mark.tests_flow
def test_tests_review_pages_and_revise_opens_funlearn(tests_run):
    if tests_run.ended != "result shown":
        pytest.skip(f"no assessment was completed in this run ({tests_run.ended})")
    parts, reviews = tests_run.parts, tests_run.part_reviews
    assert len(reviews) >= len(parts) - 1,         f"review page not shown after every part: parts {parts}, reviews {reviews}"
    empty = [r["part"] for r in reviews if not r["rows"]]
    assert not empty, f"review page had no question rows after: {empty}"
    assert tests_run.final_review, f"Review on the result page: {tests_run.revise}"
    assert tests_run.revise == "Fun Learn path opened", f"Revise: {tests_run.revise}"


@pytest.mark.tests_flow
def test_tests_attempted_assessment_cannot_be_taken_again(tests_run):
    if tests_run.ended != "result shown":
        pytest.skip(f"no assessment was completed in this run ({tests_run.ended})")
    assert tests_run.still_pending is False, \
        f"the completed assessment can be attempted again: {tests_run.reattempt}"


@pytest.mark.tests_flow
def test_tests_attempted_assessment_is_under_completed_with_tick(tests_run):
    if tests_run.ended != "result shown":
        pytest.skip(f"no assessment was completed in this run ({tests_run.ended})")
    name = tests_run.attempted.get("name")
    assert tests_run.in_completed, f"{name!r} is not listed under Completed after finishing it"
    assert tests_run.completed_tick, f"{name!r} is under Completed but has no tick"
