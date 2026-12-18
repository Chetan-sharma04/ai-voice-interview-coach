"""Structured logging and redaction helpers."""

from __future__ import annotations

import logging
import re

_API_KEY_PATTERN = re.compile(r"(sk-[A-Za-z0-9_\-]{10,})")


class SecretRedactingFilter(logging.Filter):
    """Ensure API keys never appear in backend logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = _API_KEY_PATTERN.sub("sk-***REDACTED***", msg)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure application logger with secret redaction."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    root = logging.getLogger()
    redactor = SecretRedactingFilter()
    for handler in root.handlers:
        handler.addFilter(redactor)
    return logging.getLogger("interview_copilot")
