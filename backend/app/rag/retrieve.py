"""Hybrid retrieval: BM25 (keywords) + vector (meaning), merged with Reciprocal Rank Fusion.

Why hybrid? Fault codes such as "E-217" and part numbers get lost in vector search, while BM25
matches them exactly. Vector search helps with loosely worded questions. Hinglish questions are
first normalized to English terms (query_normalize.py). RRF combines both rankings without score
normalisation: score = sum(1 / (k + rank)).
"""
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk, Document
from app.db.session import is_postgres
from app.rag.embeddings import STOPWORDS, cosine, embed_query, tokenize
from app.rag.query_normalize import normalize_query, query_groups

RRF_K = 60
FAULT_CODE = re.compile(r"\b[A-Z]{1,3}-\d{2,4}\b", re.I)


@dataclass
class Hit:
    chunk_id: int
    doc_id: int
    title: str
    page: int
    section: str
    text: str
    vector_score: float
    bm25_score: float
    fused: float


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = docs
        self.N = len(docs)
        self.avgdl = sum(len(d) for d in docs) / max(1, self.N)
        df: Counter = Counter()
        for d in docs:
            df.update(set(d))
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, d in zip(self.tf, self.docs):
            s = 0.0
            for q in query:
                if q in tf:
                    f = tf[q]
                    s += self.idf[q] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            out.append(s)
        return out


# Simple in-process cache. At scale: Postgres full-text search (tsvector) or OpenSearch.
_cache: dict = {}
_lock = threading.Lock()


def invalidate_cache() -> None:
    with _lock:
        _cache.clear()


def _corpus(db: Session, machine_type: str | None):
    key = machine_type or "*"
    with _lock:
        if key in _cache:
            return _cache[key]
    q = (select(Chunk.id, Chunk.doc_id, Document.title, Chunk.page, Chunk.section, Chunk.text, Chunk.embedding)
         .join(Document, Document.id == Chunk.doc_id).where(Document.status == "ready"))
    if machine_type:
        q = q.where(or_(Chunk.machine_type == machine_type, Chunk.machine_type == "general"))
    rows = db.execute(q).all()
    bm25 = BM25([[t for t in tokenize(f"{r.section} {r.text}") if t not in STOPWORDS] for r in rows])
    with _lock:
        _cache[key] = (rows, bm25)
    return rows, bm25


def search(db: Session, query: str, machine_type: str | None = None, top_k: int | None = None) -> list[Hit]:
    s = get_settings()
    top_k = top_k or s.top_k
    rows, bm25 = _corpus(db, machine_type)
    if not rows:
        return []
    norm = normalize_query(query)  # Hinglish -> English terms; fault codes kept as written
    qvec = embed_query(norm)
    qtok = [t for t in tokenize(norm) if t not in STOPWORDS]

    # --- vector ranking ---
    if is_postgres():
        # pgvector: let the database find the nearest neighbours (the HNSW index is in the migration)
        from pgvector.sqlalchemy import Vector
        from sqlalchemy import Float, bindparam

        # `<=>` is the pgvector cosine distance operator (the HNSW index uses it)
        dist = Chunk.embedding.op("<=>", return_type=Float)(
            bindparam("qvec", qvec, type_=Vector(get_settings().embedding_dim)))
        vq = select(Chunk.id, dist.label("d")).join(Document).where(Document.status == "ready")
        if machine_type:
            vq = vq.where(or_(Chunk.machine_type == machine_type, Chunk.machine_type == "general"))
        vrows = db.execute(vq.order_by(dist).limit(50)).all()
        vec_scores = {r.id: 1 - float(r.d) for r in vrows}
    else:
        vec_scores = {r.id: cosine(qvec, r.embedding) for r in rows}
    vec_rank = sorted(vec_scores, key=vec_scores.get, reverse=True)[:50]

    # --- keyword ranking ---
    bscores = bm25.scores(qtok)
    bm_by_id = {r.id: sc for r, sc in zip(rows, bscores)}
    bm_rank = [cid for cid in sorted(bm_by_id, key=bm_by_id.get, reverse=True)[:50] if bm_by_id[cid] > 0]

    # --- RRF fusion ---
    fused: dict[int, float] = {}
    for rank, cid in enumerate(vec_rank):
        fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + rank + 1)
    for rank, cid in enumerate(bm_rank):
        fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + rank + 1)

    # Tie-break: in a small corpus RRF scores often tie, so nudge them with the raw scores
    max_bm = max(bm_by_id.values()) or 1.0
    for cid in fused:
        fused[cid] += 1e-4 * (max(vec_scores.get(cid, 0.0), 0) + bm_by_id.get(cid, 0.0) / max_bm)

    # Metadata boost: if the question names a fault code (E-217, HP-01, CV-09), push that section up
    codes = {c.upper() for c in FAULT_CODE.findall(query)}
    by_id = {r.id: r for r in rows}
    if codes:
        for cid, r in by_id.items():
            if any(code in (r.section or "").upper() for code in codes):
                fused[cid] = fused.get(cid, 0) + 1 / RRF_K
    hits = []
    for cid in sorted(fused, key=fused.get, reverse=True)[:top_k]:
        r = by_id[cid]
        hits.append(Hit(r.id, r.doc_id, r.title, r.page, r.section, r.text,
                        round(vec_scores.get(cid, 0.0), 4), round(bm_by_id.get(cid, 0.0), 4), round(fused[cid], 5)))
    return hits


def is_relevant(hits: list[Hit], query: str) -> bool:
    """Refusal decision: is the best chunk really about this question?

    Coverage is counted per word of the question. A Hinglish word expanded into several English
    synonyms (garam -> hot / overheat / heat) counts as covered if any synonym appears in the chunk.
    """
    if not hits:
        return False
    s = get_settings()
    best = hits[0]
    groups = [g for g in query_groups(query) if any(len(t) > 2 for t in g)]
    ctok = set(tokenize(f"{best.section} {best.text}"))
    overlap = sum(1 for g in groups if ctok & set(g)) / max(1, len(groups))
    # Strong keyword coverage, or meaning (vector) plus some keywords, or a very strong vector match
    return (overlap >= s.min_overlap
            or (overlap >= s.min_overlap_with_vector and best.vector_score >= s.min_relevance)
            or best.vector_score >= 0.35)
