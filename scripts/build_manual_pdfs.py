"""Convert the sample markdown manuals to PDF (to test PDF ingestion and page citations).

    pip install reportlab
    python scripts/build_manual_pdfs.py      # -> data/manuals/pdf/*.pdf
Then log in as admin and upload them from the Manuals page.
"""
import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

SRC = Path(__file__).resolve().parents[1] / "data" / "manuals"
OUT = SRC / "pdf"


def build(md: Path):
    ss = getSampleStyleSheet()
    flow = []
    for block in re.split(r"\n\s*\n", md.read_text()):
        b = block.strip()
        if not b:
            continue
        if b == "<!-- page -->":
            flow.append(PageBreak())
        elif b.startswith("# "):
            flow.append(Paragraph(b[2:], ss["Title"]))
        elif re.match(r"^\d+\.\s+[A-Z]", b) and "\n" not in b and len(b) < 90:
            flow.append(Paragraph(b, ss["Heading2"]))
        else:
            flow.append(Paragraph(b.replace("\n", "<br/>"), ss["BodyText"]))
            flow.append(Spacer(1, 6))
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{md.stem}.pdf"
    SimpleDocTemplate(str(out), pagesize=A4).build(flow)
    print("wrote", out)


if __name__ == "__main__":
    for f in sorted(SRC.glob("*.md")):
        build(f)
