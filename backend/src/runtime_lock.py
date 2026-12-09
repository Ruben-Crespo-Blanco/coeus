"""One production application process per local profile, including manual Uvicorn runs."""

import os
from contextlib import contextmanager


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
    import hashlib

    return hashlib.sha256(os.path.normcase(str(directory.resolve())).encode()).hexdigest()[:24]
