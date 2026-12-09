"""Local startup and readiness checks. Never installs, updates, or exposes a public host."""

import argparse
import importlib.util
import json
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def health(url, timeout=0.15):
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(url + "/api/health", timeout=timeout) as response:
        return json.loads(response.read(65536))


def find_existing(start, directory):
    from backend.src.runtime_lock import profile_id

    identity = profile_id(directory)
    for port in range(start, min(65535, start + 20) + 1):
        url = f"http://127.0.0.1:{port}"
        try:
            data = health(url)
            if not isinstance(data, dict):
                continue
            if data.get("application") == "coeus" or data.get("mode") == "local-single-learner":
                if not data.get("profile"):
                    raise RuntimeError(
                        "An older Coeus server is already running. Stop it before launching the updated application."
                    )
                if data["profile"] == identity:
                    return url
        except (OSError, ValueError):
            continue
    return None


def readiness(data_dir):
    errors, warnings = [], []
    if sys.version_info < (3, 12):
        errors.append("Python 3.12 or newer is required.")
    for module in (
        "fastapi",
        "uvicorn",
        "pydantic",
        "httpx",
        "pypdf",
        "multipart",
        "dotenv",
        "keyring",
        "pypdfium2",
        "PIL",
    ):
        if importlib.util.find_spec(module) is None:
            errors.append(f"Missing dependency: {module}. Install requirements.txt in .venv.")
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=data_dir) as file:
            file.write(b"Coeus readiness check")
        database = data_dir / "coeus.sqlite3"
        if database.exists():
            with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as c:
                if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    errors.append(
                        "The database integrity check failed. Keep the file and restore a backup before using it."
                    )
    except (OSError, sqlite3.Error):
        errors.append(
            "The data directory/database is unavailable or not writable. Check its location and permissions."
        )
    if importlib.util.find_spec("keyring"):
        try:
            import keyring

            if keyring.get_keyring().priority <= 0:
                warnings.append(
                    "No usable OS credential backend detected. Configure a keyring before saving/reusing API keys, then check the connection in the app."
                )
        except Exception:
            warnings.append(
                "OS credential backend could not be detected. The app will explain any key-storage failure; no plaintext fallback is used."
            )
    return {
        "ready": not errors,
        "errors": errors,
        "warnings": warnings,
        "credential_check": "Backend detection only; it does not read secrets or prove the keyring is unlocked.",
    }


def free_port(start):
    for port in range(start, min(65535, start + 20) + 1):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise OSError("No free local port found. Close a previous local server or choose --port.")


def open_when_ready(url, identity):
    for _ in range(40):
        try:
            data = health(url, 0.5)
            if data.get("application") == "coeus" and data.get("profile") == identity:
                webbrowser.open(url)
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.25)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start Coeus locally, with readiness checks.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check readiness without starting the server or opening a browser.",
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("Use a port between 1024 and 65535.")
    if importlib.util.find_spec("dotenv"):
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    import os

    directory = (args.data_dir or Path(os.getenv("COEUS_DATA_DIR", str(ROOT / "data")))).resolve()
    report = readiness(directory)
    print(json.dumps(report, indent=2))
    if not report["ready"]:
        return 1
    if args.check:
        return 0
    try:
        existing = find_existing(args.port, directory)
    except RuntimeError as error:
        print(str(error))
        return 1
    if existing:
        print(f"Coeus is already running: {existing}")
        if not args.no_browser:
            webbrowser.open(existing)
        return 0
    try:
        port = free_port(args.port)
    except OSError as error:
        print(str(error))
        return 1
    import uvicorn

    from backend.app import create_app
    from backend.config import Settings
    from backend.src.runtime_lock import profile_id

    url = f"http://127.0.0.1:{port}"
    print(f"Coeus: {url}\nKeep this window open; Ctrl+C stops the local server.")
    if not args.no_browser:
        threading.Thread(
            target=open_when_ready, args=(url, profile_id(directory)), daemon=True
        ).start()
    uvicorn.run(create_app(Settings(data_dir=directory)), host="127.0.0.1", port=port, workers=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
