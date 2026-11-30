"""Fun Learn deep flow: play lessons like a student does.

For each lesson: open it from the map, play the video; while it plays open Language,
select every language one by one with Save and check the video plays in each; then drag
the timeline to the end, attempt the quiz, then continue to the next lesson and do the same there.
Every question is identified by type (text MCQ, audio, image question, image answers,
jumble up, speech, guided speech) and handled accordingly; speech questions are skipped
because they need a real voice. A question type the suite does not know fails the test.

Details of every lesson and question land in reports/funlearn_report.md.

Env: VIDEO_LANGUAGES (all | first | off, default all), FUN_LEARN_LESSONS (how many lessons, default 3), FUN_LEARN_LESSON (start at this
lesson name), FUN_LEARN_LESSON_TIMEOUT (seconds per lesson, default 600).
"""
import os

import pytest

from screens.funlearn_flow import FunLearnFlow
from screens.home_screen import HomeScreen


@pytest.mark.content
@pytest.mark.funlearn
def test_funlearn_videos_quizzes_and_next_lessons(alt):
    HomeScreen(alt).ensure_home()
    wanted = int(os.getenv("FUN_LEARN_LESSONS", "3"))
    flow = FunLearnFlow(alt)
    try:
        lessons = flow.play(
            max_lessons=wanted,
            lesson_timeout=int(os.getenv("FUN_LEARN_LESSON_TIMEOUT", "600")),
            start_lesson=os.getenv("FUN_LEARN_LESSON", "").strip(),
        )
    finally:
        print("\n" + flow.write_report())
        try:
            HomeScreen(alt).ensure_home()
        except Exception:
            pass

    stuck = [f"{l.name}: {l.ended}" for l in lessons if l.ended.startswith("stuck")]
    assert not stuck, "Fun Learn lesson(s) got stuck: " + "; ".join(stuck)

    unknown = sorted({q.prefab for l in lessons for q in l.questions if not q.known})
    assert not unknown, f"unknown question type(s) on the quiz canvas: {unknown}"

    broken = [f"{l.name} Q{q.number} {q.type}: {q.outcome}" for l in lessons for q in l.questions
              if q.outcome.startswith("no ")]
    assert not broken, "question(s) could not be answered: " + "; ".join(broken)

    bad_languages = [f"{l.name} video {c['video']} {r['language']}: {r['detail']}"
                     for l in lessons for c in l.languages for r in c["results"] if not r["plays"]]
    assert not bad_languages, "video did not play in every language: " + "; ".join(bad_languages)

    assert sum(l.videos for l in lessons) > 0, "no Fun Learn video played"
    assert sum(len(l.questions) for l in lessons) > 0, "no quiz question appeared after the videos"
    assert len(lessons) >= min(wanted, 2), "did not continue to a second lesson"
