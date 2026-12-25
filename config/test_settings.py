"""Isolated settings for testing the dormant Advertising app without enabling it in production."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "advertising"]

# Advertising has no initial migration yet. For its isolated service tests,
# let Django create its test tables with syncdb while leaving production
# settings and the production migration graph untouched.
MIGRATION_MODULES = {**globals().get("MIGRATION_MODULES", {}), "advertising": None}
ROOT_URLCONF = "config.test_urls"
