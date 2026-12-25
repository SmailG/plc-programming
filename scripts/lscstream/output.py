"""Where the two programs write: the converter's -o file, which must be a plain file, and a standard output that may be gone."""

from __future__ import annotations

import contextlib
import os
import secrets
import stat
import sys
from typing import Optional

from .circuit_model import safe_text
from .errors import LscError

MAX_PATH_SHOWN = 80


def write_file(path: str, text: str) -> None:
    """Write `text` to `path` as UTF-8, only where `path` is a regular file or names none yet: a symbolic link (it could lead
    anywhere), a named pipe or a device is refused unopened. The text goes to a new file beside it that then takes its place, so a
    write that fails leaves the old file as it was. An old file's permission bits are kept (not its group, access list or extended
    attributes), and a write-protected one is refused."""
    partial = os.path.join(os.path.dirname(path), ".lsc-%s.partial" % secrets.token_hex(8))
    try:
        old_mode = _replaceable_mode(path)
        # new, so no link or pipe; while it replaces a file only its owner can read it, else the umask applies
        descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666 if old_mode is None else 0o600)
    except OSError as exc:
        raise _refusal(path, exc.strerror or str(exc))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        mode_now = _replaceable_mode(path)  # again: it may have been protected, replaced or removed while the text was written
        old_mode = old_mode if mode_now is None else mode_now
        if old_mode is not None:
            os.chmod(partial, old_mode)
        os.replace(partial, path)
    except BaseException as exc:  # an interruption too: nothing is left beside the old file
        with contextlib.suppress(OSError):
            os.unlink(partial)
        if isinstance(exc, OSError):
            raise _refusal(path, exc.strerror or str(exc))
        raise


def _replaceable_mode(path: str) -> Optional[int]:
    """The permissions of the regular file at `path`, None when there is no file; anything else there is refused."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        raise _refusal(path, "it is a symbolic link")
    if not stat.S_ISREG(mode):
        raise _refusal(path, "it is not a regular file")
    if not os.access(path, os.W_OK):
        raise _refusal(path, "it is write-protected")
    return stat.S_IMODE(mode)


def _refusal(path: str, why: str) -> LscError:
    return LscError("-o %s: not written: %s" % (safe_text(path, MAX_PATH_SHOWN), why))


def forget_closed_stdout() -> None:
    """A standard output object that was closed is no standard output, which both programs report as exit 2. Called first, because
    argparse asks the object whether it is a terminal (Python 3.14) and a closed one raises."""
    if getattr(sys.stdout, "closed", False):
        sys.stdout = None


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
