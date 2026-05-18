"""
Logging configuration for the Binance Futures trading bot.
Sets up both file and console handlers with structured formatting.
"""

import logging
import os
from datetime import datetime


LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "trading_bot.log")


def setup_logging(log_level: str = "INFO", log_format: str = "text") -> logging.Logger:
    """
    Configure and return the root logger for the trading bot.

    Sets up:
      - A rotating file handler writing JSON-ish structured lines to logs/trading_bot.log
      - A console (stderr) handler for human-readable output at WARNING+ level

    Args:
        log_level: Minimum level for the file handler (default INFO).
        log_format: Format for the file handler ('text' or 'json', default 'text').

    Returns:
        The configured 'trading_bot' logger instance.
    """
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)  # capture everything; handlers filter

    # Remove existing handlers to avoid duplicates on re-configuration
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    # ── File handler ────────────────────────────────────────────────────────
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(numeric_level)
    
    if log_format == "json":
        import json
        class JSONFormatter(logging.Formatter):
            def format(self, record):
                log_record = {
                    "timestamp": self.formatTime(record, self.datefmt),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                }
                return json.dumps(log_record)
        fh.setFormatter(JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%S"))
    else:
        file_fmt = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        fh.setFormatter(file_fmt)
    logger.addHandler(fh)

    # ── Console handler (WARNING+ so the CLI stays clean) ───────────────────
    console_fmt = logging.Formatter(
        fmt="%(levelname)s: %(message)s",
    )
    ch = logging.StreamHandler()
    ch.setLevel(logging.WARNING)
    ch.setFormatter(console_fmt)
    logger.addHandler(ch)

    logger.info("Logging initialised — writing to %s", LOG_FILE)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the 'trading_bot' namespace."""
    return logging.getLogger(f"trading_bot.{name}")
