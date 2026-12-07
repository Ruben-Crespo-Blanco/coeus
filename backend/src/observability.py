"""Structured, rotating development logs without request bodies or credentials."""

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("coeus")
logger.addHandler(logging.NullHandler())


class JSONFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "time": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "event": record.getMessage(),
                "request_id": getattr(record, "request_id", None),
                **getattr(record, "fields", {}),
            },
            ensure_ascii=False,
        )


def configure_logging(data_dir, level="INFO"):
    directory = data_dir / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = RotatingFileHandler(
        directory / "coeus.jsonl", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    logger.setLevel(level.upper())
    logger.propagate = False


def event(name, *, level=logging.INFO, **fields):
    logger.log(level, name, extra={"request_id": request_id.get(), "fields": fields})
