"""The exception type of the package, and the one subclass a caller tells apart."""

from __future__ import annotations

from typing import Optional


class LscError(ValueError):
    """A file or stream that cannot be read: truncated, corrupt, over a cap, or of a kind not supported.

    `offset` is the byte offset in the input where the problem was found, or None when it is not
    about one place (a cap on the whole file, an unreadable zip). `reason` is the message without
    the offset.
    """

    def __init__(self, reason: str, offset: Optional[int] = None):
        super().__init__(reason if offset is None else "%s (at offset %d)" % (reason, offset))
        self.reason = reason
        self.offset = offset


class LscBudgetSpent(LscError):
    """The stored values that the members of one container share ran out in this stream. It says nothing about the stream: a member that
    would parse on its own raises this too, once the members before it have used the budget."""
