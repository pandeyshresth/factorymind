"""Section-aware chunking.

Strategy: page ka text paragraphs me todo, headings (numbered "4.2 Spindle...", markdown "#",
ya ALL CAPS lines) ko section title maano, phir paragraphs ko ~chunk_size characters tak pack
karo with overlap. Har chunk ke saath page aur section yaad rakho -> citations ke liye.

Kyu ~800 chars? Manual ka ek troubleshooting step usually 1-3 paragraph hota hai. Bahut chhota
chunk context tod deta hai, bahut bada chunk irrelevant text laata hai aur LLM tokens kharch
karta hai. Ise eval set (evals/) pe hit-rate dekh kar tune karo.
"""
import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6}\s+.+|\d+(\.\d+)*\.?\s+[A-Z].{2,80}|[A-Z][A-Z0-9 /&()\-]{4,80})$")


@dataclass
class ChunkData:
    page: int
    section: str
    text: str


LINE_HEADING = re.compile(r"^(#{1,6}\s+.+|\d+(\.\d+)*\.?\s+[A-Z][^.]{2,80})$")


def _is_line_heading(line: str) -> bool:
    # PDFs me blank lines aksar gaayab hoti hain, isliye har line check karo (numbered/markdown only)
    line = line.strip()
    return bool(LINE_HEADING.match(line)) and len(line) < 90 and len(line.split()) <= 10 and not line.endswith(".")


def _paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n")
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        cur: list[str] = []
        for line in block.split("\n"):
            if _is_line_heading(line):
                if cur:
                    out.append(" ".join(cur))
                    cur = []
                out.append(line.strip())
            elif line.strip():
                cur.append(line.strip())
        if cur:
            out.append(" ".join(cur))
    return out


def chunk_pages(pages: list[str], chunk_size: int = 800, overlap: int = 150) -> list[ChunkData]:
    chunks: list[ChunkData] = []
    section = ""
    for page_no, page_text in enumerate(pages, start=1):
        buf = ""
        buf_section = section

        def flush():
            nonlocal buf
            if buf.strip():
                chunks.append(ChunkData(page_no, buf_section, buf.strip()))  # noqa: B023 (called synchronously)
            buf = ""

        for para in _paragraphs(page_text):
            if HEADING.match(para) and (para.startswith("#") or len(para) < 90):
                flush()
                section = para.lstrip("# ").strip()
                buf_section = section
                continue
            if len(buf) + len(para) + 1 > chunk_size and buf:
                tail = buf[-overlap:] if overlap else ""
                flush()
                # overlap ko word boundary se shuru karo
                buf = tail[tail.find(" ") + 1:] + " " if " " in tail else ""
            # bahut lamba paragraph -> sentence se todo
            while len(para) > chunk_size:
                cut = para.rfind(". ", 0, chunk_size)
                cut = cut + 1 if cut > chunk_size // 3 else chunk_size
                buf += para[:cut]
                flush()
                rest = para[max(0, cut - overlap):]
                para = rest[rest.find(" ") + 1:] if " " in rest[:40] else rest.lstrip()
            buf += para + "\n"
        flush()
    return chunks
