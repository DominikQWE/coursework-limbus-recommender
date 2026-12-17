"""Keep pytest's disposable directories in reusable, locked workspace slots."""

import errno
from itertools import count
import os
from pathlib import Path
import re

import pytest


RUN_KINDS = ("targeted", "regression", "integration", "tools", "smoke")


def pytest_addoption(parser):
    parser.addoption("--run-kind", choices=RUN_KINDS, default="smoke", help="Category for pytest temporary files")


def _reserve_slot(lock_path):
    if lock_path.resolve() != lock_path:
        raise pytest.UsageError(f"Pytest lock must stay in its run category: {lock_path}")

    lock_file = lock_path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        lock_file.close()
        if error.errno in {errno.EACCES, errno.EAGAIN}:
            return None
        raise

    return lock_file


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    runs = Path(__file__).resolve().parent / ".pytest_cache" / "runs"
    if runs.resolve() != runs:
        raise pytest.UsageError(f"Pytest run storage must stay inside the workspace: {runs}")

    requested = config.option.basetemp
    kind = config.getoption("run_kind")
    slot = None
    if requested:
        explicit = Path(requested).resolve()
        if (explicit.parent.parent != runs or explicit.parent.name not in RUN_KINDS
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", explicit.name)
                or (os.name == "nt" and os.path.isreserved(explicit.name))):
            raise pytest.UsageError("Use --run-kind or set --basetemp to .pytest_cache/runs/<category>/<slot>.")
        kind, slot = explicit.parent.name, explicit.name

    category = runs / kind
    if category.resolve() != category:
        raise pytest.UsageError(f"Pytest run category must stay inside {runs}: {category}")
    category.mkdir(parents=True, exist_ok=True)

    for index in count():
        name = slot or (f"parallel-{index}" if index else "current")
        basetemp = category / name
        if basetemp.resolve() != basetemp or (basetemp.exists() and not basetemp.is_dir()):
            raise pytest.UsageError(f"Pytest basetemp must be a disposable directory: {basetemp}")

        lock_file = _reserve_slot(category / f".{name.casefold()}.lock")
        if lock_file is not None:
            config.add_cleanup(lock_file.close)
            config.option.basetemp = str(basetemp)
            return
        if slot:
            raise pytest.UsageError(f"Another pytest run is using {basetemp}. Choose a different slot.")
