"""Helpers of the LOGO! circuit spec tests that check one rule on a one-block fixture (test_logo_review.py, test_logo_params.py)."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from plccheck.logo import check_logo as raw_check_logo  # noqa: E402

HEADER = "LOGO 0BA6\nBASE 230RC\nMODULE DM8 230R\n"


def check_logo(text: str) -> list:
    """The findings without LG008 (a block nothing reads): most fixtures here are one line for another rule; UnreadBlocks uses raw_check_logo."""
    return [f for f in raw_check_logo(text) if f.code != "LG008"]


def codes(text: str) -> list[str]:
    return [f"{f.code}@{f.line}" for f in check_logo(text)]


def kinds(text: str) -> list[tuple[str, str, int | None]]:
    return [(f.severity, f.code, f.line) for f in check_logo(text)]
