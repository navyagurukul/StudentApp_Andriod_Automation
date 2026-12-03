"""Home hub: each section button opens its screen (Stories, Word Fun, Tests).

What happens inside each section has its own file: test_stories.py, test_wordfun.py,
test_funlearn.py, test_tests_section.py. If the assessment "take a test" popup appears
here, we click Later.

Prereq: a logged-in student at the Home hub. The `home` fixture navigates there.
"""
import pytest

from screens.home_screen import HomeScreen, S
from screens.content_screens import StoriesScreen, WordFunScreen, QuizScreen


@pytest.fixture
def home(alt):
    return HomeScreen(alt).ensure_home()


@pytest.mark.content
@pytest.mark.stories
def test_open_stories(alt, home):
    home.open(S.STORIES)
    assert StoriesScreen(alt).is_loaded(), "Stories screen did not load"
    home.back()


@pytest.mark.content
@pytest.mark.wordfun
def test_open_wordfun(alt, home):
    home.open(S.WORD_FUN)
    assert WordFunScreen(alt).is_loaded(), "Word Fun screen did not load"
    home.back()


@pytest.mark.content
@pytest.mark.quiz
def test_open_quiz_tests(alt, home):
    home.open(S.TESTS)
    home.dismiss_assessment_popup()
    assert QuizScreen(alt).is_loaded(), "Tests/Quiz screen did not load"
    home.back()
