"""Per-task progress/stream hooks; no process-global learner or credential state."""

from contextvars import ContextVar

progress = ContextVar("generation_progress", default=None)
stream = ContextVar("generation_stream", default=None)


def stage(name, status):
    callback = progress.get()
    if callback:
        callback(name, status)
