"""SECTION 3 of 4 - Fun Learn.

Open the Fun Learn map, then play its lessons and trophies like a student: video (plays,
every language, timeline dragged to the end) -> quiz (star animation, stars added) -> next
lesson. Trophies are a quiz only: no star animation, they end on the result page with its
Question Review, and the stars are in the total when you come back. Afterwards every map
item played must show a tick.
Rules: tests/section_checks.py. Flow: screens/funlearn_flow.py. Report: reports/funlearn_report.md.

How many lessons: 3 by default; `--all-lessons` plays every lesson on the map;
`--lessons N` or FUN_LEARN_LESSONS=N picks a number. FUNLEARN_LESSON starts at a named lesson.
VIDEO_LANGUAGES = all (default here) | first | off.
"""
import pytest

from screens.funlearn_flow import FunLearnFlow
from tests import section_checks as checks


@pytest.mark.content
@pytest.mark.funlearn
def test_funlearn_lessons_trophies_videos_quizzes_stars_ticks(alt, request):
    count = checks.lesson_count(request.config, "FUN_LEARN_LESSONS")
    flow = FunLearnFlow(alt)
    if count >= checks.ALL_LESSONS:
        flow.max_units = 100
    lessons = checks.play_section(alt, flow, count)
    checks.assert_section(flow, lessons)
