"""PDF evidence, exact citations, retained sources and external reference lookup."""

import asyncio
import base64
import hashlib
import io
import json
import re
import threading
import unicodedata
from contextlib import closing
from html import unescape
from uuid import uuid4

import httpx
from pypdf import PdfReader

from backend.database import encode
from backend.errors import ContentValidationError, DomainError
from backend.policy import require_study_access, require_unlocked
from backend.runtime import event

NATURAL_VOICE = """
Speak naturally to the learner. Never print labels such as 'Socratic question:',
'Socratic prompt:', or internal schema field names. Ask at most one focused question
in a turn, only when it addresses a real gap. An answer can demonstrate explanation,
application and reasoning together; do not make the learner repeat the same idea in
three separate exercises. Mix useful explanations and worked examples with retrieval.
"""


CITATION_RULES = """
Every teaching section, explanation, Socratic question and issue needs citations.
Prefer citations of the form {"excerpt_id": "COPY_AN_ID_FROM_SOURCE_EXCERPTS"}.
The server resolves that ID to the exact source, page and quote; do not make up IDs.
Alternatively use a supplied source_id, its 1-based page number and an exact
8–500 character quote copied from that page. Never paraphrase a quotation.
Do not invent references or outside facts.
Explain conflicts or uncertainty explicitly as issues, citing the conflicting evidence.
External extracts are supplementary evidence, not infallible truth.
"""


CITATION_RULES += NATURAL_VOICE


def validate_teaching(value, sources):
    clean_teaching(value)
    validate_citations(value, sources)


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

    allowed = False
    for concept in connection.execute(
        "SELECT * FROM concepts WHERE course_id=? AND lesson IS NOT NULL", (row["course_id"],)
    ).fetchall():
        try:
            require_unlocked(connection, concept)
        except DomainError:
            continue
        reply_evidence = [
            json.loads(r[0])
            for r in connection.execute(
                "SELECT body FROM messages WHERE concept_id=? AND role='assistant'",
                (concept["id"],),
            )
        ]
        if identifier in cited_source_ids([json.loads(concept["lesson"]), *reply_evidence]):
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


class ExternalResearch:
    async def papers(self, query):
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
                response = await client.get(
                    "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                    params={
                        "query": query[:250],
                        "format": "json",
                        "resultType": "core",
                        "pageSize": 2,
                    },
                    headers={"User-Agent": "Coeus/0.1 (explicit learner reference lookup)"},
                )
                response.raise_for_status()
                if len(response.content) > 2_000_000:
                    return []
                records = response.json().get("resultList", {}).get("result", [])
            results = []
            for record in records[:2]:
                text = unescape(re.sub(r"<[^>]+>", " ", record.get("abstractText", ""))).strip()
                identifier, source = str(record.get("id", "")), str(record.get("source", ""))
                if (
                    len(text) < 80
                    or not re.fullmatch(r"[A-Za-z0-9._-]+", identifier)
                    or not re.fullmatch(r"[A-Z]+", source)
                ):
                    continue
                results.append(
                    {
                        "id": uuid4().hex,
                        "title": str(record.get("title", "Research abstract"))[:450],
                        "kind": "external",
                        "url": f"https://europepmc.org/article/{source}/{identifier}",
                        "pages": encode({"1": text[:5000]}),
                        "warning": "External research abstract retrieved from Europe PMC, not uploaded course material. Abstract-only evidence; the full paper has not been checked.",
                    }
                )
            return results
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return []

    async def search(self, query):
        # Separate language endpoints help both existing English and Spanish courses.
        groups = await asyncio.gather(
            WikipediaResearch().search(query),
            WikipediaResearch("es").search(query),
            self.papers(query),
            return_exceptions=True,
        )
        found, seen = [], set()
        for group in reversed(groups):
            if not isinstance(group, list):
                continue
            for source in group:
                if source["url"] not in seen:
                    seen.add(source["url"])
                    found.append(source)
        return found[:4]


def natural_text(text):
    # Clean old saved responses at presentation time; leave citation quotes alone.
    return re.sub(
        r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:socratic question|socratic prompt)(?:\*\*)?\s*(?::\s*(?:\*\*)?\s*|$)",
        "",
        text,
    ).strip()


def clean_teaching(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "text" and isinstance(item, str):
                value[key] = natural_text(item)
            elif key != "citations":
                clean_teaching(item)
    elif isinstance(value, list):
        for item in value:
            clean_teaching(item)


def extract_pdf(data: bytes, settings) -> dict[str, str]:
    if not data.startswith(b"%PDF-"):
        raise DomainError("Upload a valid PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DomainError("Encrypted PDFs are not supported. Upload an unlocked copy.")
        if not len(reader.pages):
            raise DomainError("PDFs must contain at least one page.")
        pages = {}
        total = 0
        for number, page in enumerate(reader.pages, 1):
            text = (page.extract_text() or "").strip()
            total += len(text)
            pages[str(number)] = text
    except DomainError:
        raise
    except Exception:
        raise DomainError(
            "The PDF could not be read. Try exporting a fresh text-based PDF."
        ) from None
    if sum(len(text) for text in pages.values()) < 80:
        raise DomainError("No usable text was found. Scanned PDFs need OCR before uploading.")
    return pages


def source_context(sources):
    return [
        {
            "source_id": source["id"],
            "title": source["title"],
            "kind": source["kind"],
            "url": source["url"],
            "pages": json.loads(source["pages"]),
            "excerpts": source_excerpts(source),
        }
        for source in sources
    ]


def cited_source_ids(value):
    found = set()
    if isinstance(value, dict):
        if "source_id" in value:
            found.add(value["source_id"])
        for entry in value.values():
            found.update(cited_source_ids(entry))
    elif isinstance(value, list):
        for entry in value:
            found.update(cited_source_ids(entry))
    return found


def concept_sources(connection, concept, allowed_ids=None):
    """Use assigned PDF pages and, when requested, the lesson's external references."""
    sources = []
    for row in connection.execute(
        "SELECT * FROM sources WHERE course_id = ?", (concept["course_id"],)
    ):
        if allowed_ids is not None and row["id"] not in allowed_ids:
            continue
        source = dict(row)
        if source["kind"] == "pdf":
            pages = json.loads(source["pages"])
            assigned = json.loads(concept["source_pages"])
            if assigned and isinstance(assigned[0], dict):
                selected = [r["page"] for r in assigned if r["source_id"] == source["id"]]
                if not selected:
                    continue
            else:
                selected = assigned
            if assigned and isinstance(assigned[0], dict):
                cropped = {}
                for ref in assigned:
                    if ref["source_id"] != source["id"]:
                        continue
                    text = pages[str(ref["page"])]
                    cropped.setdefault(str(ref["page"]), []).append(
                        text[ref.get("start", 0) : ref.get("end", len(text))]
                    )
                source["pages"] = encode(
                    {page: "\n".join(parts) for page, parts in cropped.items()}
                )
            else:
                source["pages"] = encode({str(page): pages[str(page)] for page in selected})
        elif allowed_ids is None:
            continue
        sources.append(source)
    return sources


def normalize(text):
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"}))
    return re.sub(r"\s+", " ", text).strip().casefold()


def source_excerpts(source):
    excerpts = []
    for page, text in json.loads(source["pages"]).items():
        # Deterministic short, exact excerpts avoid asking an LLM to transcribe a PDF.
        for index, start in enumerate(range(0, len(text), 320)):
            quote = text[start : start + 320].strip()
            if len(quote) >= 8:
                excerpts.append(
                    {
                        "excerpt_id": f"{source['id']}:p{page}:e{index + 1}",
                        "source_id": source["id"],
                        "page": int(page),
                        "quote": quote,
                    }
                )
    return excerpts


def validate_citations(value, sources):
    """Check every quote against the stored page. This checks provenance, not truth."""
    pages = {source["id"]: json.loads(source["pages"]) for source in sources}
    titles = {source["id"]: source.get("title", source["id"]) for source in sources}
    excerpts = {
        excerpt["excerpt_id"]: excerpt for source in sources for excerpt in source_excerpts(source)
    }
    issues = []

    def visit(item, path=()):
        if isinstance(item, list):
            for index, entry in enumerate(item):
                visit(entry, (*path, index))
        elif isinstance(item, dict):
            if item.get("excerpt_id"):
                excerpt = excerpts.get(item["excerpt_id"])
                if excerpt:
                    item.update(excerpt)
                else:
                    issues.append(
                        {
                            "path": list(path),
                            "type": "unknown_excerpt",
                            "message": "Use an excerpt_id supplied in the source excerpts, verbatim.",
                        }
                    )
            if {"source_id", "page", "quote"} <= item.keys():
                item["source_title"] = str(titles.get(item["source_id"], item["source_id"]))[:500]
                item["source_kind"] = next(
                    (s.get("kind", "pdf") for s in sources if s["id"] == item["source_id"]), None
                )
                text = pages.get(item["source_id"], {}).get(str(item["page"]), "")
                if (
                    not text
                    or len(item["quote"]) < 8
                    or normalize(item["quote"]) not in normalize(text)
                ):
                    issues.append(
                        {
                            "path": list(path),
                            "type": "unverified_quote",
                            "message": "The quote is absent from the specified source page. Choose a supplied excerpt_id instead; do not paraphrase quotations.",
                        }
                    )
            for key, entry in item.items():
                visit(entry, (*path, key))

    visit(value)
    if issues:
        event(
            "citations.rejected",
            issue_count=len(issues),
            issue_types=[issue["type"] for issue in issues],
        )
        raise ContentValidationError(issues)


class WikipediaResearch:
    def __init__(self, language="en"):
        self.language = language if language in {"en", "es"} else "en"

    """An optional, replaceable external-evidence source; never accepts model URLs."""

    async def search(self, query: str):
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": query[:250],
            "gsrnamespace": 0,
            "gsrlimit": 2,
            "prop": "extracts|info|revisions",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 5000,
            "inprop": "url",
            "rvprop": "ids|timestamp",
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(
                    f"https://{self.language}.wikipedia.org/w/api.php",
                    params=params,
                    headers={"User-Agent": "CoeusLocalPrototype/0.1 (educational research)"},
                )
                response.raise_for_status()
                articles = response.json().get("query", {}).get("pages", {}).values()
            return [
                {
                    "id": uuid4().hex,
                    "title": article["title"],
                    "kind": "external",
                    "url": f"https://{self.language}.wikipedia.org/w/index.php?oldid={article['revisions'][0]['revid']}",
                    "pages": encode({"1": article["extract"][:5000]}),
                    "warning": "Supplementary Wikipedia extract; not an authoritative or exhaustive fact check.",
                }
                for article in articles
                if len(article.get("extract", "")) >= 80
            ]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            return []
