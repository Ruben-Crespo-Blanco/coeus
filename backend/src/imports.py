"""Bounded multi-PDF manifests; browser paths are metadata, never filesystem paths."""

import base64
import hashlib
import io
from pathlib import PurePosixPath
from uuid import uuid4

from pypdf import PdfReader, PdfWriter

from backend.src.curriculum import now
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.pedagogy import require_study_access
from backend.src.sources import extract_pdf

MAX_FILES = 20
MAX_BYTES = 40 * 1024 * 1024


def filename(value):
    value = value.replace("\\", "/")
    if (
        not value
        or len(value) > 240
        or value.startswith("/")
        or ":" in value
        or "\0" in value
        or any(p in {"..", ".", ""} for p in value.split("/"))
        or PurePosixPath(value).suffix.lower() != ".pdf"
    ):
        raise DomainError(
            "Use a PDF filename or safe relative folder path without parent/drive components."
        )
    return value


def preview(database, settings, files):
    with database.connect() as c:
        require_study_access(c)
    if not 1 <= len(files) <= MAX_FILES:
        raise DomainError(f"Select 1–{MAX_FILES} PDF files.")
    rows, stored, hashes = [], [], {}
    total_bytes = total_pages = total_chars = 0
    for index, (name, data) in enumerate(files):
        row = {
            "index": index,
            "path": name,
            "bytes": len(data),
            "error": None,
            "duplicate_of": None,
        }
        total_bytes += len(data)
        if total_bytes > MAX_BYTES:
            raise DomainError("Combined PDF size exceeds 40 MB.", 413)
        try:
            name = filename(name)
            if len(data) > settings.max_upload_bytes:
                raise DomainError("A PDF exceeds the 20 MB per-file limit.")
            pages = extract_pdf(data, settings)
            checksum = hashlib.sha256(data).hexdigest()
            row.update(
                path=name,
                pages=len(pages),
                characters=sum(map(len, pages.values())),
                sha256=checksum,
            )
            total_pages += len(pages)
            total_chars += row["characters"]
            if checksum in hashes:
                row["duplicate_of"] = hashes[checksum]
            else:
                hashes[checksum] = index
            stored.append(
                {
                    "path": name,
                    "pdf": base64.b64encode(data).decode(),
                    "sha256": checksum,
                    "pages": len(pages),
                }
            )
        except DomainError as error:
            row["error"] = str(error)
        rows.append(row)
    aggregate = []
    valid = not aggregate and not any(r["error"] or r["duplicate_of"] is not None for r in rows)
    identifier = None
    if valid:
        identifier = uuid4().hex
        with database.connect() as c:
            require_study_access(c)
            c.execute("INSERT INTO imports VALUES (?, ?, ?)", (identifier, encode(stored), now()))
    return {
        "import_id": identifier,
        "valid": valid,
        "files": rows,
        "bytes": total_bytes,
        "pages": total_pages,
        "characters": total_chars,
        "errors": aggregate,
        "notice": "Only explicitly selected browser files are read. Remove unwanted or duplicate files and preview again; nothing has been sent to a model.",
    }


def combine(files):
    writer = PdfWriter()
    manifest = []
    documents = []
    offset = 0
    for index, file in enumerate(files):
        data = base64.b64decode(file["pdf"], validate=True)
        if hashlib.sha256(data).hexdigest() != file["sha256"]:
            raise DomainError("Import file checksum mismatch.")
        reader = PdfReader(io.BytesIO(data))
        writer.append(reader)
        manifest.append(
            {
                "path": file["path"],
                "sha256": file["sha256"],
                "first_page": offset + 1,
                "last_page": offset + len(reader.pages),
                "index": index,
            }
        )
        documents.append({"path": file["path"], "data": data})
        offset += len(reader.pages)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue(), manifest, documents


async def create(
    database, settings, factory, files, goal, retain_pdf=False, source_policy="supplement"
):
    from backend.src.curriculum import create_course

    if len(files) == 1:
        raw = base64.b64decode(files[0]["pdf"], validate=True)
        if hashlib.sha256(raw).hexdigest() != files[0]["sha256"]:
            raise DomainError("Import checksum mismatch.")
        return await create_course(
            database, settings, factory, raw, files[0]["path"], goal, retain_pdf, source_policy
        )

    data, manifest, documents = combine(files)
    return await create_course(
        database,
        settings,
        factory,
        data,
        "Selected PDFs",
        goal,
        retain_pdf,
        source_policy,
        manifest,
        documents,
    )
