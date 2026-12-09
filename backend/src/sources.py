"""PDF extraction, optional external evidence, and citation checks."""

import io
import json
import re
import unicodedata
from uuid import uuid4

import httpx
from pypdf import PdfReader

from backend.src.database import encode
from backend.src.errors import ContentValidationError, DomainError
from backend.src.observability import event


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
                    "https://en.wikipedia.org/w/api.php",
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
                    "url": f"https://en.wikipedia.org/w/index.php?oldid={article['revisions'][0]['revid']}",
                    "pages": encode({"1": article["extract"][:5000]}),
                    "warning": "Supplementary Wikipedia extract; not an authoritative or exhaustive fact check.",
                }
                for article in articles
                if len(article.get("extract", "")) >= 80
            ]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            return []
