"""Test data for the Student-app AltTester suite."""
from __future__ import annotations

import os

# Mobile number for the login/registration tests. It has to be UNREGISTERED (a registered
# number logs straight in and never shows "Enter School Code"), so unless TEST_MOBILE is
# set a random number is picked for each run and noted in reports/login_number.md.
import random


def _random_mobile() -> str:
    return random.choice("6789") + "".join(random.choice("0123456789") for _ in range(9))


TEST_MOBILE_IS_RANDOM = not os.getenv("TEST_MOBILE")
TEST_MOBILE = os.getenv("TEST_MOBILE") or _random_mobile()

# Student school/licence code (analog of the teacher app's SANK48).
SCHOOL_LICENSE_CODE = os.getenv("SCHOOL_LICENSE_CODE", "MPSB25")

# The school that SCHOOL_LICENSE_CODE resolves to (pre-filled on the registration form).
SCHOOL_NAME = os.getenv("SCHOOL_NAME", "Modern Public School")
