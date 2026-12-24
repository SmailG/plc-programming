"""Where the two programs write: the converter's -o file, which must be a plain file, and a standard output that may be gone."""

from __future__ import annotations

import os
import stat
import sys

from .circuit_model import safe_text
from .errors import LscError

MAX_PATH_SHOWN = 80


def write_file(path: str, text: str) -> None:
    """Write `text` to `path` as UTF-8, only where `path` is a regular file or names none yet. A symbolic link is not followed
    (it could lead anywhere), and a named pipe or a device is neither waited for nor written to. Anything else is an LscError."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if not nofollow and os.path.islink(path):
        raise _refusal(path, "it is a symbolic link")
    flags = os.O_WRONLY | os.O_CREAT | nofollow | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags, 0o666)
    except OSError as exc:
        if os.path.islink(path):
            raise _refusal(path, "it is a symbolic link")
        if os.path.exists(path) and not os.path.isfile(path):
            raise _refusal(path, "it is not a regular file")
        raise _refusal(path, exc.strerror or str(exc))
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise _refusal(path, "it is not a regular file")
        os.ftruncate(handle.fileno(), 0)
        handle.write(text)


def _refusal(path: str, why: str) -> LscError:
    return LscError("-o %s: not written: %s" % (safe_text(path, MAX_PATH_SHOWN), why))


def silence_stdout() -> None:
    """After a write to standard output failed: point its descriptor at the null device, so that the flush Python makes on the
    way out does not fail again, print "Exception ignored" and change the exit code."""
    if sys.stdout is None:
        return
    try:
        sys.stdout.flush()
    except (OSError, ValueError):
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
