"""One JSON object per line on standard output, so any log tool can read it.

Nothing a person typed is logged: no bodies, query strings or exception messages, any of
which can hold names, email addresses or passwords.
"""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            # Where it failed and what kind of failure, but not the message.
            kind, _, trace = record.exc_info
            entry["error"] = kind.__name__
            entry["trace"] = [
                f"{frame.filename}:{frame.lineno} {frame.name}"
                for frame in traceback.extract_tb(trace)
            ]
        return json.dumps(entry)


def configure(level: str) -> None:
    """Set up the application's own loggers. Safe to call more than once."""
    logger = logging.getLogger("foodloop")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
