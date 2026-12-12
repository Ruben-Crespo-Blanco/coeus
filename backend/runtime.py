"""Logging, profile locking, timestamps and cooperative generation hooks."""

import hashlib
import json
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler


def utc_now():
    return datetime.now(timezone.utc).isoformat()


request_id = ContextVar("request_id", default=None)
generation_job = ContextVar("generation_job", default=None)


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


@contextmanager
def exclusive_profile(directory):
    directory.mkdir(parents=True, exist_ok=True)
    file = (directory / "coeus-process.lock").open("a+b")
    try:
        if file.seek(0, 2) == 0:
            file.write(b"\0")
            file.flush()
        file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                "Another Coeus process is using this data profile, or the profile lock is unavailable. Reopen that instance or stop it before starting another server."
            ) from None
        yield
    finally:
        file.close()


def profile_id(directory):

    return hashlib.sha256(os.path.normcase(str(directory.resolve())).encode()).hexdigest()[:24]


progress = ContextVar("generation_progress", default=None)


stream = ContextVar("generation_stream", default=None)


pause = ContextVar("generation_pause", default=None)


async def checkpoint():
    callback = pause.get()
    if callback:
        await callback()


def stage(name, status):
    callback = progress.get()
    if callback:
        callback(name, status)
