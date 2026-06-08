"""Logging to ~/Library/Application Support/endnote-cwyw/enlx.log.

stdout/stderr from extension Python are invisible when LibreOffice is
launched from Finder, so a real log file is the only reliable channel.
Set ENLX_DEBUG=1 in the environment for DEBUG level.
"""
import logging
import logging.handlers
import os
from pathlib import Path

_logger = None


def log_dir() -> Path:
    if os.name == "posix" and Path("~/Library").expanduser().is_dir():
        base = Path("~/Library/Application Support").expanduser()
    else:
        base = Path(os.environ.get("XDG_STATE_HOME",
                                   Path("~/.local/state").expanduser()))
    return base / "endnote-cwyw"


def get_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("enlx")
    logger.setLevel(logging.DEBUG if os.environ.get("ENLX_DEBUG") else logging.INFO)
    if not logger.handlers:
        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            d / "enlx.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger
