"""Private PDF assets and exact quote context without executing source markup."""

import base64
import hashlib
import io
import json
import threading
import unicodedata
from contextlib import closing

from backend.src.errors import DomainError
from backend.src.observability import event
from backend.src.pedagogy import require_study_access
from backend.src.sources import extract_pdf, normalize

_render_lock = threading.Lock()


def page_image(database, identifier, number):
    """Render a bounded original-page snapshot locally; no OCR or provider call."""
    with database.connect() as connection:
        row = source(connection, identifier)
        if str(number) not in json.loads(row["pages"]):
            raise DomainError("Source page not found.", 404)
        asset = connection.execute(
            "SELECT pdf FROM source_assets WHERE source_id=?", (identifier,)
        ).fetchone()
        if not asset:
            raise DomainError("Attach the matching original PDF to show a source-page image.", 404)
    import pypdfium2 as pdfium

    # PDFium calls are serialized: its native document operations are not thread safe.
    with _render_lock:
        try:
            with pdfium.PdfDocument(base64.b64decode(asset[0])) as document:
                with closing(document[number - 1]) as page:
                    width, height = page.get_size()
                    scale = min(1.5, 1600 / max(1, width), 2200 / max(1, height))
                    with closing(page.render(scale=scale)) as bitmap:
                        image = bitmap.to_pil()
                        try:
                            output = io.BytesIO()
                            image.save(output, format="PNG")
                            return output.getvalue()
                        finally:
                            image.close()
        except Exception as error:
            event(
                "source.render_failed",
                source_id=identifier,
                page=number,
                error_type=type(error).__name__,
            )
            raise DomainError(
                "This original page could not be rendered. Open the source PDF for reference instead.",
                422,
            ) from None


def store_pdf(connection, source_id, data):
    connection.execute(
        "INSERT INTO source_assets VALUES (?, ?, ?) ON CONFLICT(source_id) DO UPDATE SET pdf=excluded.pdf, sha256=excluded.sha256",
        (source_id, base64.b64encode(data).decode(), hashlib.sha256(data).hexdigest()),
    )


def source(connection, identifier):
    require_study_access(connection)
    row = connection.execute(
        "SELECT s.* FROM sources s JOIN courses c ON c.id=s.course_id WHERE s.id=? AND c.deleted_at IS NULL",
        (identifier,),
    ).fetchone()
    if not row:
        raise DomainError("Source not found.", 404)
    # Access is restricted to evidence used by an unlocked, published lesson.
    from backend.src.curriculum import require_unlocked
    from backend.src.sources import cited_source_ids

    allowed = False
    for concept in connection.execute(
        "SELECT * FROM concepts WHERE course_id=? AND lesson IS NOT NULL", (row["course_id"],)
    ).fetchall():
        try:
            require_unlocked(connection, concept)
        except DomainError:
            continue
        if identifier in cited_source_ids(json.loads(concept["lesson"])):
            allowed = True
            break
    if not allowed:
        raise DomainError("Open an unlocked lesson that uses this source first.", 403)
    return row


def quote_span(text, quote):
    # Match the same Unicode/whitespace normalization as citation validation, then
    # project the match back to original character positions for safe highlighting.
    normalized, positions, ends = [], [], []
    index = 0
    while index < len(text):
        end = index + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        character = text[index:end]
        if character.isspace():
            if normalized and normalized[-1] != " ":
                normalized.append(" ")
                positions.append(index)
                ends.append(end)
            index = end
            continue
        for value in normalize(character):
            normalized.append(value)
            positions.append(index)
            ends.append(end)
        index = end
    joined, needle = "".join(normalized), normalize(quote)
    start = joined.find(needle) if needle else -1
    return {"start": positions[start], "end": ends[start + len(needle) - 1]} if start >= 0 else None


def context(database, identifier, page, quote):
    with database.connect() as connection:
        row = source(connection, identifier)
        text = json.loads(row["pages"]).get(str(page))
        if text is None:
            raise DomainError("Source page not found.", 404)
        span = quote_span(text, quote)
        if quote and not span:
            raise DomainError("The quoted evidence does not match this page.", 400)
        pdf = connection.execute(
            "SELECT 1 FROM source_assets WHERE source_id=?", (identifier,)
        ).fetchone()
    return {
        "source_id": identifier,
        "title": row["title"],
        "kind": row["kind"],
        "url": row["url"],
        "page": page,
        "text": text,
        "highlight": span,
        "pdf_available": bool(pdf),
        "notice": "An exact quotation verifies provenance, not factual truth. Compare conflicting sources and their scope before deciding.",
    }


def attach_pdf(database, settings, identifier, data):
    pages = extract_pdf(data, settings)
    with database.connect() as connection:
        row = source(connection, identifier)
        if row["kind"] != "pdf" or {k: normalize(v) for k, v in pages.items()} != {
            k: normalize(v) for k, v in json.loads(row["pages"]).items()
        }:
            raise DomainError(
                "This PDF does not match the stored source pages. No source was changed.", 409
            )
        store_pdf(connection, identifier, data)
    return {"pdf_available": True}
