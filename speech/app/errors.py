"""Errors shared by the engines, and logging that cannot leak citizen content."""
from __future__ import annotations

import logging
import traceback
from pathlib import Path


class Unavailable(RuntimeError):
    """Becomes HTTP 503. The message is shown to the caller."""


def log_inference_failure(log: logging.Logger, what: str, exc: BaseException) -> None:
    """Log where it failed, never the exception message: it may quote what was said."""
    frames = traceback.extract_tb(exc.__traceback__)
    where = " <- ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))
    log.error("%s failed: %s at %s", what, type(exc).__name__, where)
