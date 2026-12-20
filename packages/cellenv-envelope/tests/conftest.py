"""Hypothesis profiles: a quick pass in CI, a long one when you are deliberately looking for trouble.

    make test-py      # the default profile, a few hundred examples: fast enough to run on every change
    make properties    # the thorough profile, 20x the examples: run it after touching the envelope logic
"""
import os

from hypothesis import HealthCheck, settings

settings.register_profile("default", deadline=None, max_examples=200,
                          suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("thorough", deadline=None, max_examples=4000, derandomize=False,
                          suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
