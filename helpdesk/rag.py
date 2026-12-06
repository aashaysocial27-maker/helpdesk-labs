"""Retrieval-augmented generation (RAG) building blocks for Lab 02.

    docs   = load_docs()                          # help-centre articles
    chunks = chunk_documents(docs, max_chars=500) # pieces small enough to retrieve
    emb    = get_embedder()                       # text -> vector
    index  = VectorIndex(chunks, emb)             # all chunk vectors in one matrix
    hits   = index.search("How long does a refund take?", k=3)
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .data import DATA

HELP = DATA / "powerco" / "helpcentre"
ARCHIVE = DATA / "powerco" / "archive"
UNTRUSTED = DATA / "powerco" / "untrusted"

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "citations"],
    "additionalProperties": False,
}


# ------------------------------------------------------------------ documents
def _parse(path: Path) -> dict:
    text = path.read_text()
    meta, body = {}, text
    if text.startswith("---"):
        _, head, body = text.split("---", 2)
        for line in head.strip().splitlines():
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    meta.setdefault("trust", "official")
    meta.setdefault("author", "PowerCo")
    return {**meta, "text": body.strip(), "path": str(path.relative_to(DATA.parent))}


def load_docs(include_archive: bool = False, include_untrusted: bool = False) -> list[dict]:
    """Every article as {id, title, status, trust, author, updated, text, path}."""
    paths = (sorted(HELP.glob("*.md")) + (sorted(ARCHIVE.glob("*.md")) if include_archive else [])
             + (sorted(UNTRUSTED.glob("*.md")) if include_untrusted else []))
    return [_parse(p) for p in paths]


def chunk_documents(docs: list[dict], max_chars: int = 500, chunk_fn=None) -> list[dict]:
    from . import reference02
    chunk_fn = chunk_fn or reference02.chunk_document
    return [c for d in docs for c in chunk_fn(d, max_chars)]


# ------------------------------------------------------------------ embedders
_TOKEN = re.compile(r"[a-z0-9$.]+")


def _tokens(text: str) -> list[str]:
    out = []
    for w in _TOKEN.findall(text.lower()):
        w = w.strip(".")
        if len(w) < 2 and not w.isdigit():
            continue
        for suf in ("ing", "ed", "s"):
            if w.endswith(suf) and len(w) > len(suf) + 2:
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


_STOP = set("""the and or but if is are was were be been am to of in on at for from by with about as into
what which who when where why how do does did can could will would should my your our you we it this that
there here have has had not no so than then just please any some all also only very me us they them its""".split())


class KeywordEmbedder:
    """TF-IDF vectors: a word-counting 'embedding' with no model to download.
    It only matches shared words, so it cannot tell that 'money back' means 'refund'.
    Used offline and in CI; real embeddings (below) understand meaning."""

    name = "keyword-tfidf"

    def __init__(self):
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray | None = None

    def fit(self, texts: list[str]):
        df = Counter()
        for t in texts:
            df.update({w for w in _tokens(t) if w not in _STOP})
        self.vocab = {w: i for i, w in enumerate(sorted(df))}
        n = len(texts)
        self.idf = np.array([math.log((1 + n) / (1 + df[w])) + 1 for w in sorted(df)])
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.idf is None:
            self.fit(texts)
        m = np.zeros((len(texts), len(self.vocab)))
        for i, t in enumerate(texts):
            for w, c in Counter(w for w in _tokens(t) if w in self.vocab).items():
                m[i, self.vocab[w]] = (1 + math.log(c)) * self.idf[self.vocab[w]]
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(norms == 0, 1, norms)


class SentenceTransformerEmbedder:
    """A small neural embedding model (runs on CPU or a Colab GPU, free)."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)
        self.name = model_name

    def fit(self, texts):
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True,
                                            show_progress_bar=False))


def get_embedder(kind: str | None = None):
    """kind: "auto" (default), "sentence-transformers" or "keyword".
    HELPDESK_EMBEDDER overrides "auto"."""
    kind = (kind or os.environ.get("HELPDESK_EMBEDDER") or "auto").lower()
    if kind in ("auto", "sentence-transformers"):
        try:
            return SentenceTransformerEmbedder()
        except Exception as e:
            if kind != "auto":
                raise
            print(f"note: no neural embedding model available ({type(e).__name__}); "
                  "using the keyword embedder instead.")
    return KeywordEmbedder()


# ------------------------------------------------------------------ index
def default_top_k(query_vec: np.ndarray, matrix: np.ndarray, k: int) -> list[tuple[int, float]]:
    scores = matrix @ query_vec
    order = np.argsort(-scores)[:k]
    return [(int(i), float(scores[i])) for i in order]


@dataclass
class Hit:
    chunk: dict
    score: float


class VectorIndex:
    """The simplest vector database: one matrix, one row per chunk."""

    def __init__(self, chunks: list[dict], embedder, top_k_fn=default_top_k):
        self.chunks = chunks
        self.embedder = embedder
        self.top_k_fn = top_k_fn
        texts = [c["text"] for c in chunks]
        embedder.fit(texts)
        self.matrix = embedder.encode(texts)

    def search(self, query: str, k: int = 3, where=None) -> list[Hit]:
        """where: optional function chunk -> bool, applied before ranking (a metadata filter)."""
        rows = [i for i, c in enumerate(self.chunks) if where is None or where(c)]
        if not rows:
            return []
        q = self.embedder.encode([query])[0]
        hits = self.top_k_fn(q, self.matrix[rows], min(k, len(rows)))
        return [Hit(self.chunks[rows[i]], s) for i, s in hits]

    def __repr__(self):
        return f"<VectorIndex {len(self.chunks)} chunks x {self.matrix.shape[1]} dims, {self.embedder.name}>"


# ------------------------------------------------------------------ evaluation
def doc_of(chunk_id: str) -> str:
    return chunk_id.split("#", 1)[0]


def run_rag_eval(llm, index, golden, build_messages, score_answer, k=3, where=None, label="rag"):
    import pandas as pd
    rows = []
    for item in golden:
        hits = index.search(item["question"], k=k, where=where)
        chunks = [h.chunk for h in hits]
        system, user = build_messages(item["question"], chunks)
        r = llm.chat([{"role": "user", "content": user}], system=system, json_schema=ANSWER_SCHEMA)
        data = r.data or {"answer": r.text, "citations": []}
        cited = sorted({doc_of(c) for c in data.get("citations", [])})
        retrieved = [doc_of(c["id"]) for c in chunks]
        gold = item["sources"]
        rows.append(dict(
            run=label, id=item["id"], category=item["category"], question=item["question"],
            answer=data["answer"], cited=cited, retrieved=retrieved,
            passed=bool(score_answer(data["answer"], item)),
            retrieval_hit=(set(gold) <= set(retrieved)) if gold else True,
            citation_ok=(set(gold) <= set(cited)) if gold else not cited,
            input_tokens=r.input_tokens, output_tokens=r.output_tokens,
            latency_s=r.latency_s, cost_usd=r.cost_usd))
    return pd.DataFrame(rows)


def rag_summary(df):
    import pandas as pd
    return pd.Series({
        "answer_accuracy": round(df.passed.mean(), 3),
        "retrieval_hit_rate": round(df.retrieval_hit.mean(), 3),
        "citation_accuracy": round(df.citation_ok.mean(), 3),
        "avg_input_tokens": round(df.input_tokens.mean()),
        "p50_latency_s": round(df.latency_s.median(), 3),
        "cost_per_1k_answers_usd": round(df.cost_usd.mean() * 1000, 3),
    }, name=df.run.iloc[0])
