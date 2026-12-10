"""Vault settings not in CLAUDE.md, read from the environment at call time."""

import os


def challenge_ttl_seconds() -> int:
    return int(os.getenv("GHOST_CHALLENGE_TTL_SECONDS", "120"))


def demo_default_minutes() -> int:
    return int(os.getenv("GHOST_DEMO_DEFAULT_MINUTES", "5"))
