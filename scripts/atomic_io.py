"""Write a tracked file so a killed run cannot leave half of it behind.

A run killed between open(path, "w") and the last write leaves a prefix of the new text: a page
that still draws its header and has lost its footer and its script, which reads as plausible
rather than broken and ships. beaconhunter measured the class on 30 Dec 2026 - a plain writer
left a prefix in 5 of 5 interrupted rounds, a temp file beside the target moved on with
os.replace was intact 5 of 5.

So every writer of a tracked page or a file a page reads goes through here:

    from atomic_io import atomic_text
    with atomic_text(path) as fh:
        fh.write(text)

The temporary lives in the same directory as the target, so the replace is a rename within one
filesystem and cannot half-happen; fsync before the replace means the bytes are on disk before
the name moves.
"""
from __future__ import annotations

import contextlib
import os
import tempfile


@contextlib.contextmanager
def atomic_text(path: str, encoding: str = "utf-8"):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".atomic-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline="") as fh:
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


@contextlib.contextmanager
def atomic_bytes(path: str):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".atomic-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as fh:
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
