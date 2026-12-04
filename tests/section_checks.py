"""The rules every content section (Stories, Word Fun, Fun Learn) is checked against.

  videos      play, in every language that was checked
  quizzes     every question type is known and answerable
  stars       a correct answer shows the star animation and the counter goes up;
              once a lesson has been attempted ten times: no stars, no animation, and
              the app says so; trophy quizzes never show the star animation
  trophies    end on the result page with its Question Review page
  coming back the star total on the lesson list has grown by what was earned
  ticks       every completed lesson / trophy has a tick on its tile
  shape       every lesson is a video followed by a quiz (a trophy is a quiz only)
  next        after a quiz the app offers the next lesson

`problems()` returns one line per broken rule, so a run reports all of them together.
"""
from __future__ import annotations

import os

from screens.home_screen import HomeScreen
from screens.quiz_flow import number_in

DEFAULT_LESSONS = 3
ALL_LESSONS = 500


def lesson_count(config, env_name: str) -> int:
    """How many lessons to play: <SECTION>_LESSONS env, else --all-lessons, else --lessons (default 6)."""
    from_env = os.getenv(env_name, "").strip()
    if from_env:
        return ALL_LESSONS if from_env.lower() == "all" else int(from_env)
    if config.getoption("--all-lessons"):
        return ALL_LESSONS
    return int(config.getoption("--lessons"))


def problems(flow, lessons) -> list[str]:
    area = flow.AREA
    found: list[str] = []
    if not lessons:
        return [f"{area}: no lesson was played"]

    for lesson in lessons:
        name = lesson.name
        if lesson.ended.startswith("stuck"):
            found.append(f"{name}: {lesson.ended}")

        for q in lesson.questions:
            if not q.known:
                found.append(f"{name} Q{q.number}: unknown question type {q.prefab}")
            elif q.outcome.startswith("no "):
                found.append(f"{name} Q{q.number} {q.type}: {q.outcome}")

        for check in lesson.languages:
            for r in check["results"]:
                if not r["plays"]:
                    found.append(f"{name} video {check['video']}: not playing in {r['language']} ({r['detail']})")

        # shape: video + quiz (a trophy is a quiz only)
        trophy_only = lesson.trophy and lesson.videos == 0
        if not lesson.ended.startswith("stuck"):
            if not trophy_only and lesson.videos == 0:
                found.append(f"{name}: lesson had no video")
            if not lesson.questions:
                found.append(f"{name}: lesson had no quiz")

        # stars, question by question
        normal = [q for q in lesson.questions if not q.trophy]
        for q in lesson.questions:
            gained = q.stars_gained
            if q.trophy:
                if q.star_animation:
                    found.append(f"{name} Q{q.number}: star animation shown inside a trophy quiz")
                continue
            if gained is None:
                continue
            if lesson.star_limit_notice:
                if gained or q.star_animation:
                    found.append(f"{name} Q{q.number}: stars given (+{gained}) although the app said "
                                 f"the ten-attempt limit was reached")
            elif gained > 0 and not q.star_animation:
                found.append(f"{name} Q{q.number}: +{gained} stars but no star animation was seen")
            elif gained == 0 and q.star_animation:
                found.append(f"{name} Q{q.number}: star animation shown but the counter did not go up")
        readable = [q for q in normal if q.stars_gained is not None]
        if readable and not lesson.star_limit_notice and sum(q.stars_gained for q in readable) == 0:
            found.append(f"{name}: no stars were added in the quiz ({len(readable)} question(s)) "
                         f"and no ten-attempt message was shown")

        # trophies: result page, then the review page
        if lesson.trophy and not lesson.trophies and not lesson.ended.startswith("stuck"):
            found.append(f"{name}: trophy quiz did not end on its result page")
        for trophy in lesson.trophies:
            if not trophy["review_shown"]:
                found.append(f"{name}: trophy result had no Question Review page")

        if lesson.tick is False and not lesson.ended.startswith("stuck"):
            found.append(f"{name}: no tick on the tile after completing it")

    # coming back to the list: the stars earned are in the total
    if flow.stars_start is not None and flow.stars_end is not None:
        quiz_stars = sum(q.stars_gained or 0 for l in lessons for q in l.questions if not q.trophy)
        # a trophy result shows its marks as "10 / 50": the first number is what was earned
        trophy_stars = sum(number_in(t.get("marks", "").split("/")[0]) or 0 for l in lessons for t in l.trophies)
        if flow.stars_end < flow.stars_start + quiz_stars + trophy_stars:
            found.append(f"{area}: star total on the list went {flow.stars_start} -> {flow.stars_end}, "
                         f"but {quiz_stars} were earned in quizzes and {trophy_stars} in trophies")
    elif any(not l.ended.startswith("stuck") for l in lessons):
        found.append(f"{area}: star total on the lesson list could not be read "
                     f"(before {flow.stars_start}, after {flow.stars_end})")

    finished = [l for l in lessons if not l.ended.startswith("stuck")]
    if len(finished) >= 2 and not any(l.ended.startswith("next lesson") for l in finished):
        found.append(f"{area}: after a quiz the app never offered the next lesson")
    return found


def play_section(alt, flow, lessons: int, lesson_timeout: int | None = None):
    """Play `lessons` lessons with this flow, always leave the app on Home, return the lessons."""
    HomeScreen(alt).ensure_home()
    timeout = lesson_timeout or int(os.getenv("CONTENT_LESSON_TIMEOUT", "600"))
    try:
        played = flow.play(max_lessons=lessons, lesson_timeout=timeout,
                           start_lesson=os.getenv(f"{flow.AREA.upper().replace(' ', '')}_LESSON", "").strip())
    finally:
        print("\n" + flow.write_report())
        try:
            if hasattr(flow, "back_home"):
                flow.back_home()
            HomeScreen(alt).ensure_home()
        except Exception:
            pass
    return played


def assert_section(flow, lessons) -> None:
    found = problems(flow, lessons)
    assert not found, f"{flow.AREA}: {len(found)} problem(s):\n- " + "\n- ".join(found)
