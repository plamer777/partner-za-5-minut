"""Pre-run safety checks: no destructive SQL outside the disposable database.

A `TRUNCATE` or `DROP` aimed at a shared database is unrecoverable, so the
check runs at session start — before any test can execute — instead of
relying on a fixture that new code might bypass.
"""

import re
from pathlib import Path

import pytest

TESTS_ROOT = Path(__file__).resolve().parents[1]
# The fixtures module owns the sanctioned truncation; the conftest hook
# necessarily mentions the keywords it looks for.
ALLOWED_DESTRUCTIVE_SQL = {
    TESTS_ROOT / "fixtures" / "database.py",
    TESTS_ROOT / "fixtures" / "safety.py",
    TESTS_ROOT / "conftest.py",
}
DESTRUCTIVE_SQL = re.compile(
    r"\b(TRUNCATE|DROP\s+(?:TABLE|DATABASE|SCHEMA))\b", re.IGNORECASE
)


def assert_no_destructive_sql() -> None:
    """Abort the session when tests contain unguarded destructive SQL.

    Raises:
        pytest.exit.Exception: At least one destructive statement was found
            outside the sanctioned fixtures module.
    """
    offenders: list[str] = []
    for path in TESTS_ROOT.rglob("*.py"):
        if path in ALLOWED_DESTRUCTIVE_SQL:
            continue
        source = path.read_text(encoding="utf-8")
        for match in DESTRUCTIVE_SQL.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            offenders.append(
                f"{path.relative_to(TESTS_ROOT)}:{line}: {match.group(0)}"
            )
    if offenders:
        pytest.exit(
            "destructive SQL in tests must target the disposable container:\n"
            + "\n".join(offenders),
            returncode=2,
        )
