"""RAG evaluation harness.

Usage (from the backend/ folder, with a seeded DB):
    python ../evals/run_eval.py                 # current settings
    python ../evals/run_eval.py --top-k 3 --out ../evals/results/baseline.json

Metrics:
- hit_rate@k      : is the expected section among the top-k retrieved chunks? (retrieval quality)
- top1_accuracy   : is the first chunk from the right section?
- answer_cited_ok : is the answer's first citation from the right section?
- refusal_accuracy: did it say "I don't know" to out-of-scope questions?
- false_refusal   : wrong refusals on in-scope questions
- faithfulness    : is every bullet of the answer grounded in the cited chunk(s)? (token overlap >= 0.6)
- latency p50/p95 and LLM cost (from llm_traces)

You can also use Ragas (LLM-judge faithfulness / answer relevancy) when you have an LLM key.
This script works without a key, so it can run in CI.
"""
import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import func, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import LLMTrace  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.rag.answer import answer_question  # noqa: E402
from app.rag.embeddings import tokenize  # noqa: E402
from app.rag.retrieve import search  # noqa: E402


def matches(section: str, expected) -> bool:
    exp = expected if isinstance(expected, list) else [expected]
    return any(e.lower() in (section or "").lower() for e in exp)


def faithful(answer: str, cited_texts: list[str]) -> float:
    """Fraction of answer bullets whose tokens are mostly present in the cited chunks."""
    bullets = [re.sub(r"\[\d+\]|^-\s*|Safety:|\*\*", "", ln).strip() for ln in answer.split("\n")
               if ln.strip().startswith(("-", "Likely"))]
    if not bullets:
        return 1.0
    src = set(tokenize(" ".join(cited_texts)))
    ok = 0
    for b in bullets:
        toks = [t for t in tokenize(b) if len(t) > 2]
        if toks and sum(t in src for t in toks) / len(toks) >= 0.6:
            ok += 1
    return ok / len(bullets)


def main(top_k: int, out: str | None, questions: str | None = None) -> dict:
    qfile = Path(questions) if questions else Path(__file__).parent / "questions.jsonl"
    qs = [json.loads(line) for line in qfile.read_text(encoding="utf-8").splitlines() if line]
    db = SessionLocal()
    t_start = db.execute(select(func.max(LLMTrace.id))).scalar() or 0
    rows, lat = [], []
    for q in qs:
        hits = search(db, q["question"], q["machine_type"], top_k=top_k)
        t0 = time.perf_counter()
        ans = answer_question(db, q["question"], q["machine_type"])
        lat.append((time.perf_counter() - t0) * 1000)
        oos = q["expected"] == "REFUSE"
        hit = None if oos else any(matches(h.section, q["expected"]) for h in hits)
        top1 = None if oos else bool(hits) and matches(hits[0].section, q["expected"])
        cited_ok = None if oos or ans["refused"] else matches(ans["citations"][0]["section"], q["expected"])
        chunk_text = {h.chunk_id: h.text for h in search(db, q["question"], q["machine_type"], top_k=10)}
        faith = None if ans["refused"] else faithful(ans["answer"], [chunk_text.get(c["chunk_id"], c["snippet"])
                                                                     for c in ans["citations"]])
        rows.append({**q, "hit": hit, "top1": top1, "refused": ans["refused"], "cited_ok": cited_ok,
                     "faithfulness": faith, "top_sections": [h.section for h in hits[:3]]})

    ins = [r for r in rows if r["expected"] != "REFUSE"]
    oos = [r for r in rows if r["expected"] == "REFUSE"]
    cost = db.execute(select(func.coalesce(func.sum(LLMTrace.cost_usd), 0)).where(LLMTrace.id > t_start)).scalar()
    s = get_settings()

    def pct(xs):
        xs = [x for x in xs if x is not None]
        return round(100 * sum(xs) / len(xs), 1) if xs else None

    report = {
        "config": {"llm_provider": s.llm_provider, "embedding_provider": s.embedding_provider, "top_k": top_k,
                   "chunk_size": s.chunk_size, "chunk_overlap": s.chunk_overlap},
        "n_questions": len(rows), "n_in_scope": len(ins), "n_out_of_scope": len(oos),
        f"hit_rate@{top_k}_pct": pct(r["hit"] for r in ins),
        "top1_accuracy_pct": pct(r["top1"] for r in ins),
        "answer_cited_correct_pct": pct(r["cited_ok"] for r in ins),
        "refusal_accuracy_pct": pct(r["refused"] for r in oos),
        "false_refusal_pct": pct(r["refused"] for r in ins),
        "faithfulness_pct": pct(r["faithfulness"] for r in rows),
        "latency_ms_p50": round(statistics.median(lat), 1),
        "latency_ms_p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 1),
        "llm_cost_usd_total": round(float(cost), 4),
        "llm_cost_usd_per_query": round(float(cost) / len(rows), 5),
        "failures": [{"q": r["question"], "expected": r["expected"], "got": r["top_sections"], "refused": r["refused"]}
                     for r in rows if r["hit"] is False or r["top1"] is False or
                     (r["expected"] == "REFUSE") != r["refused"]],
    }
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps({"summary": report, "rows": rows}, indent=2, default=str))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--out")
    ap.add_argument("--questions", help="JSONL file (default: evals/questions.jsonl)")
    a = ap.parse_args()
    print(json.dumps(main(a.top_k, a.out, a.questions), indent=2))
