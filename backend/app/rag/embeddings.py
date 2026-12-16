"""Embeddings.

`hashing` provider: feature hashing (word unigrams + bigrams + char 4-grams), L2-normalised.
Offline, free and deterministic, which is ideal for tests and demos. It has little semantic
understanding (no synonyms), so use `openai` (or a sentence-transformer) in production.
Hybrid search (BM25 + vector) and Hinglish query normalization cover part of that gap.
"""
import hashlib
import math
import re

import httpx
import numpy as np

from app.core.config import get_settings

_TOKEN = re.compile(r"[a-z0-9]+")


def stem(t: str) -> str:
    """Very light stemmer: reaching->reach, slipping->slip, alarms->alarm."""
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            t = t[: -len(suf)]
            if suf in ("ing", "ed") and len(t) > 3 and t[-1] == t[-2]:
                t = t[:-1]  # slipp -> slip
            return t
    return t


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(text.lower())]


def _h(s: str, dim: int) -> tuple[int, float]:
    d = hashlib.blake2b(s.encode(), digest_size=8).digest()
    v = int.from_bytes(d, "little")
    return v % dim, (1.0 if (v >> 63) & 1 else -1.0)


def hashing_embed(text: str, dim: int) -> list[float]:
    vec = np.zeros(dim, dtype=np.float32)
    toks = [t for t in tokenize(text) if t not in STOPWORDS]
    feats: list[tuple[str, float]] = [(f"w:{t}", 1.0) for t in toks]
    feats += [(f"b:{a}_{b}", 0.7) for a, b in zip(toks, toks[1:])]
    for t in toks:  # char n-grams: "overheat" ~ "overheating"
        p = f"#{t}#"
        feats += [(f"c:{p[i:i + 4]}", 0.25) for i in range(max(1, len(p) - 3))]
    for f, w in feats:
        idx, sign = _h(f, dim)
        vec[idx] += sign * w
    n = float(np.linalg.norm(vec))
    return (vec / n).tolist() if n > 0 else vec.tolist()


def _openai_embed(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    resp = httpx.post(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {s.openai_api_key}"},
        json={"model": s.openai_embedding_model, "input": texts, "dimensions": s.embedding_dim},
        timeout=60,
    )
    resp.raise_for_status()
    return [d["embedding"] for d in resp.json()["data"]]


def embed_texts(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if s.embedding_provider == "openai" and s.openai_api_key:
        out: list[list[float]] = []
        for i in range(0, len(texts), 96):
            out += _openai_embed(texts[i:i + 96])
        return out
    return [hashing_embed(t, s.embedding_dim) for t in texts]


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0 or math.isnan(na) or math.isnan(nb):
        return 0.0
    return float(a @ b / (na * nb))


STOPWORDS = set("""a an the and or of to in on for with is are was were be been being it its this that these
those at by from as into if then than so such can could should would will shall may might do does did
have has had not no yes how what why when where which who whom my your our their i you we they he she
me us them please tell explain about kya hai ka ki ke ko se me mein aur""".split())
