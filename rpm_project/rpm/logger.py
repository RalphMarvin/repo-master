"""Optional file logging for `rpm pull --log`."""

from __future__ import annotations

import logging
from pathlib import Path

from rpm.utils import get_log_path

_LOGGER_NAME = "rpm"


def setup_logger(enabled: bool, path: Path | None = None) -> logging.Logger:
    """Configure and return the RPM logger.

    If ``enabled`` is False, the logger is configured with a no-op handler
    so callers can log unconditionally without checking a flag everywhere.
    """
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    if not enabled:
        logger.addHandler(logging.NullHandler())
        return logger

    log_path = path or get_log_path()
    handler = logging.FileHandler(log_path, encoding="utf-8")
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(_LOGGER_NAME)
