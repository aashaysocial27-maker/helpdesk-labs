"""Reference answers for the Lab 08 exercises."""
from pathlib import Path

from .deploy import canary_verdict, first_page, in_canary  # noqa: F401  (Exercises 2, 3, 4)

_DOCKERFILE = Path(__file__).resolve().parent.parent / "Dockerfile"
DOCKERFILE = _DOCKERFILE.read_text() if _DOCKERFILE.exists() else ""                         # Exercise 1


def rollback(registry, alias: str) -> str:                                                      # Exercise 5
    return registry.rollback(alias)
