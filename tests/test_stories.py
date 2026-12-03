"""SECTION 1 of 4 - Stories.

Open Stories, then play its lessons like a student: video (plays, every language, timeline
dragged to the end) -> quiz (star animation, stars added) -> next lesson. Afterwards the
lesson tiles must show a tick and the star total must include what was earned.
Rules: tests/section_checks.py. Flow: screens/topics_flow.py. Report: reports/stories_report.md.

How many lessons: 3 by default; `--all-lessons` plays every lesson of every topic;
`--lessons N` or STORIES_LESSONS=N picks a number. STORIES_TOPIC picks the topic (default 1).

`--ten-attempts` (also part of --all-lessons) adds the ten-attempt rule: one lesson is replayed
until the app says stars are no longer given, and from then on no stars may be added.
"""
import os

import pytest

from screens.home_screen import HomeScreen
from screens.topics_flow import StoriesFlow
from tests import section_checks as checks


@pytest.mark.content
@pytest.mark.stories
def test_stories_lessons_videos_quizzes_stars_ticks(alt, request):
    count = checks.lesson_count(request.config, "STORIES_LESSONS")
    flow = StoriesFlow(alt)
    lessons = checks.play_section(alt, flow, count)
    found = checks.problems(flow, lessons)

    if count >= checks.ALL_LESSONS:                      # every other topic too
        for number in range(2, len(flow.topics) + 1):
            other = StoriesFlow(alt, topic_number=number)
            other.REPORT_MD, other.REPORT_JSON = f"stories_report_topic{number}.md", f"stories_report_topic{number}.json"
            found += checks.problems(other, checks.play_section(alt, other, count))

    assert not found, f"Stories: {len(found)} problem(s):\n- " + "\n- ".join(found)


@pytest.mark.content
@pytest.mark.stories
@pytest.mark.ten_attempts
def test_stories_stars_stop_after_ten_attempts(alt, request):
    if not (request.config.getoption("--ten-attempts") or request.config.getoption("--all-lessons")):
        pytest.skip("ten-attempt rule runs with --ten-attempts or --all-lessons (it replays one lesson up to 12 times)")

    previous = os.environ.get("VIDEO_LANGUAGES")
    os.environ["VIDEO_LANGUAGES"] = "off"               # languages are covered by the lesson test
    attempts = []                                        # [(stars gained, animation seen, limit message)]
    try:
        for number in range(1, 13):
            flow = StoriesFlow(alt)
            flow.REPORT_MD, flow.REPORT_JSON = "stories_ten_attempts.md", "stories_ten_attempts.json"
            lesson = checks.play_section(alt, flow, 1)[0]
            assert not lesson.ended.startswith("stuck"), f"attempt {number}: {lesson.ended}"
            gained = sum(q.stars_gained or 0 for q in lesson.questions)
            animation = any(q.star_animation for q in lesson.questions)
            attempts.append((gained, animation, lesson.star_limit_notice))
            print(f"[ten attempts] attempt {number} of {lesson.name!r}: +{gained} stars, "
                  f"animation={animation}, message={lesson.star_limit_notice!r}, "
                  f"list total {flow.stars_start} -> {flow.stars_end}")
            if lesson.star_limit_notice:
                assert gained == 0 and not animation, \
                    f"attempt {number}: the app said the star limit was reached but still gave +{gained} stars"
                assert flow.stars_end == flow.stars_start, \
                    f"attempt {number}: star total changed {flow.stars_start} -> {flow.stars_end} after the limit"
                break
    finally:
        if previous is None:
            os.environ.pop("VIDEO_LANGUAGES", None)
        else:
            os.environ["VIDEO_LANGUAGES"] = previous
        HomeScreen(alt).ensure_home()

    assert attempts[-1][2], f"no 'stars will not be added' message after {len(attempts)} attempts of one lesson"
    earlier = attempts[:-1]
    assert all(gained > 0 for gained, _, _ in earlier), \
        f"an attempt before the limit gave no stars: {[g for g, _, _ in earlier]}"
