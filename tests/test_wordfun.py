"""SECTION 2 of 4 - Word Fun.

Open Word Fun, then play its lessons and trophies like a student: video (plays, every
language, timeline dragged to the end) -> quiz (star animation, stars added) -> next lesson.
Trophies are a quiz only: no star animation, they end on the result page with its Question
Review, and the stars are in the total when you come back. Afterwards every tile played
must show a tick.
Rules: tests/section_checks.py. Flow: screens/topics_flow.py. Report: reports/wordfun_report.md.

How many lessons: 3 by default (the list alternates lesson, trophy, lesson ...);
`--all-lessons` plays every lesson of every topic; `--lessons N` or WORDFUN_LESSONS=N picks a
number. WORDFUN_TOPIC picks the topic (default 1).
"""
import pytest

from screens.topics_flow import WordFunFlow
from tests import section_checks as checks


@pytest.mark.content
@pytest.mark.wordfun
def test_wordfun_lessons_trophies_videos_quizzes_stars_ticks(alt, request):
    count = checks.lesson_count(request.config, "WORDFUN_LESSONS")
    flow = WordFunFlow(alt)
    lessons = checks.play_section(alt, flow, count)
    found = checks.problems(flow, lessons)

    if count >= checks.ALL_LESSONS:                      # every other topic too
        for number in range(2, len(flow.topics) + 1):
            other = WordFunFlow(alt, topic_number=number)
            other.REPORT_MD, other.REPORT_JSON = f"wordfun_report_topic{number}.md", f"wordfun_report_topic{number}.json"
            found += checks.problems(other, checks.play_section(alt, other, count))

    assert not found, f"Word Fun: {len(found)} problem(s):\n- " + "\n- ".join(found)
