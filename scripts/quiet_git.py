"""The environment every git command runs with in this fleet, children included.

A landing that switches auto-gc off for the three commands it was thinking about has switched it
off for three commands. git starts a detached repack from any command that touches the object
store, and the next read of a pack catches it mid-write: dangle saw "file
.git/objects/pack/pack-....pack is not a GIT packfile" on every land while its store was sound and
`git fsck` was clean. The override has to hold for commands nobody remembered, so it goes in the
environment rather than at call sites: git reads GIT_CONFIG_COUNT/KEY_n/VALUE_n as if they were
`-c` flags, and every child process inherits them.

The repo config is still set as a backstop (a clone somebody runs by hand has no such env), and
maintenance stays available to whoever runs it deliberately at a quiet moment.
"""

from __future__ import annotations

import os
import subprocess

QUIET = (("gc.auto", "0"), ("maintenance.auto", "false"))


def env(extra: dict = None) -> dict:
    """os.environ plus the quiet-git overrides, plus `extra` if given."""
    out = dict(os.environ)
    count = int(out.get("GIT_CONFIG_COUNT", "0") or 0)
    for key, value in QUIET:
        out["GIT_CONFIG_KEY_%d" % count] = key
        out["GIT_CONFIG_VALUE_%d" % count] = value
        count += 1
    out["GIT_CONFIG_COUNT"] = str(count)
    if extra:
        out.update(extra)
    return out


def install() -> None:
    """Put the overrides into this process's environment, so children inherit them.

    The alternative is passing `env=quiet_git.env()` at every call site, which is the same
    enumeration mistake in a different place: a guard added tomorrow would inherit a clean
    environment and the pack it reads could be caught mid-repack. Installing once, in the entry
    points that start git work, covers the commands nobody remembered - including the guards they
    spawn, which inherit the environment.
    """
    # GIT_CONFIG_COUNT is the part that makes the pairs mean anything: git ignores KEY_n without
    # it, so an install() that set only the pairs would look right in the environment and change
    # nothing. Copying every GIT_CONFIG_* key from env() sets the count as well.
    for key, value in env().items():
        if key.startswith("GIT_CONFIG_"):
            os.environ[key] = value


def env_items() -> list:
    """The KEY_n/VALUE_n pairs env() adds, as a list, for install() and for tests."""
    count = int(os.environ.get("GIT_CONFIG_COUNT", "0") or 0)
    out = []
    for key, value in QUIET:
        out.append(("GIT_CONFIG_KEY_%d" % count, key))
        out.append(("GIT_CONFIG_VALUE_%d" % count, value))
        count += 1
    return out


def configure(root: str) -> None:
    """Write the same two settings into a clone's own config, as a backstop.

    A clone somebody runs by hand has no such environment, so the settings live in the repository
    too. Housekeeping stays available to whoever runs it deliberately at a quiet moment.
    """
    for key, value in QUIET:
        subprocess.run(["git", "-C", root, "config", key, value],
                       capture_output=True, text=True, env=env())
