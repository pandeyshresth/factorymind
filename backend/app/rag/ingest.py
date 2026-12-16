"""Document ingestion: file -> pages -> chunks -> embeddings -> DB."""
import logging
import re
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk, Document
from app.rag.chunking import chunk_pages
from app.rag.embeddings import embed_texts

log = logging.getLogger(__name__)

ALLOWED_EXT = {".pdf", ".txt", ".md"}

# Patterns that catch "instructions" hidden inside a manual (prompt injection)
INJECTION_PATTERNS = re.compile(
    r"(ignore (all |any )?(previous|prior|above) instructions|disregard (the )?(system|previous)|"
    r"you are now|system prompt|reveal (your|the) (prompt|instructions)|act as an? |"
    r"do not tell the user|<\s*/?\s*(system|instructions?)\s*>)",
    re.IGNORECASE,
)


def extract_pages(path: Path) -> list[str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(path))
        return [(p.extract_text() or "") for p in reader.pages]
    text = path.read_text(encoding="utf-8", errors="ignore")
    # In text manuals, treat form-feed (\f) or "<!-- page -->" as a page break
    return [p for p in re.split(r"\f|<!--\s*page\s*-->", text)]


def neutralize_injection(text: str) -> tuple[str, bool]:
    """Replace suspicious lines with a marker. The original file is left unchanged."""
    flagged = False
    clean_lines = []
    for line in text.split("\n"):
        if INJECTION_PATTERNS.search(line):
            flagged = True
            clean_lines.append("[removed: suspected embedded instruction]")
        else:
            clean_lines.append(line)
    return "\n".join(clean_lines), flagged


def ingest_document(db: Session, doc: Document, path: Path) -> int:
    s = get_settings()
    try:
        pages = extract_pages(path)
        if not any(p.strip() for p in pages):
            raise ValueError("No extractable text (scanned PDF? OCR is needed)")
        chunks = chunk_pages(pages, s.chunk_size, s.chunk_overlap)
        flagged_count = 0
        cleaned = []
        for c in chunks:
            text, flagged = neutralize_injection(c.text)
            flagged_count += flagged
            cleaned.append(text)
        vectors = embed_texts([f"{c.section}\n{t}" for c, t in zip(chunks, cleaned)])
        db.query(Chunk).filter(Chunk.doc_id == doc.id).delete()
        for c, text, vec in zip(chunks, cleaned, vectors):
            db.add(Chunk(doc_id=doc.id, machine_type=doc.machine_type, page=c.page,
                         section=c.section[:300], text=text, embedding=vec))
        doc.status = "ready"
        doc.error = f"{flagged_count} chunk(s) had suspected injected instructions removed" if flagged_count else None
        db.commit()
        from app.rag.retrieve import invalidate_cache
        invalidate_cache()
        log.info("ingested doc %s: %d chunks (%d flagged)", doc.id, len(chunks), flagged_count)
        return len(chunks)
    except Exception as e:
        db.rollback()
        doc.status = "failed"
        doc.error = str(e)[:500]
        db.add(doc)
        db.commit()
        log.exception("ingest failed for doc %s", doc.id)
        return 0
