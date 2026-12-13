"""Small cross-platform helper utilities."""

from __future__ import annotations

import os
import platform
import time
from contextlib import contextmanager
from pathlib import Path


def get_config_dir() -> Path:
    """Return the platform-appropriate directory for RPM's config file.

    Windows:  %APPDATA%/rpm
    macOS:    ~/.config/rpm
    Linux:    ~/.config/rpm
    """
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA")
        if not base:
            base = str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "rpm"
    # macOS and Linux both use XDG-style ~/.config
    return Path.home() / ".config" / "rpm"


def get_config_path() -> Path:
    """Return the full path to the RPM configuration file."""
    return get_config_dir() / "config.yaml"


def get_log_path() -> Path:
    """Return the full path to the RPM log file (created in the cwd)."""
    return Path.cwd() / "rpm.log"


@contextmanager
def timer():
    """Context manager yielding an object with .elapsed seconds when done."""

    class _Timer:
        elapsed: float = 0.0

    t = _Timer()
    start = time.perf_counter()
    try:
        yield t
    finally:
        t.elapsed = time.perf_counter() - start


def parse_comma_separated(values: list[str] | None) -> list[str]:
    """Flatten a list of possibly comma-separated CLI values into one list.

    Supports both ``--except a,b`` and ``--except a --except b``.
    """
    if not values:
        return []
    result: list[str] = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part:
                result.append(part)
    return result
