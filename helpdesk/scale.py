"""Lab 07: serving HelpDesk at scale, and paying for it.

Capacity (Little's law), a semantic cache, a model router, and a concurrency limiter.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import math
import random
import time

import numpy as np

from . import config
from .data import DATA

SMALL, LARGE = "claude-haiku-5-5", "claude-opus-5-5"


def load_traffic() -> list[dict]:
    return [json.loads(l) for l in (DATA / "scale" / "lab07_traffic_SIMULATED.jsonl").read_text().splitlines() if l.strip()]


# ------------------------------------------------------------------ capacity
def pods_needed(requests_per_s: float, latency_s: float, per_pod_concurrency: int, headroom: float = 0.0) -> int:  # Ex 1
    """Little's law: requests in flight = arrival rate x time each one takes."""
    in_flight = requests_per_s * latency_s
    return math.ceil(in_flight * (1 + headroom) / per_pod_concurrency - 1e-9)


def tokens_per_minute(requests_per_s, input_tokens, output_tokens) -> dict:
    return {"input_tpm": round(requests_per_s * 60 * input_tokens), "output_tpm": round(requests_per_s * 60 * output_tokens)}


# ------------------------------------------------------------------ semantic cache
def lookup(query_vec, matrix, threshold: float):                                               # Ex 2
    """Index of the most similar cached question if its cosine >= threshold, else None."""
    if matrix is None or len(matrix) == 0:
        return None
    sims = matrix @ query_vec
    best = int(np.argmax(sims))
    return best if sims[best] >= threshold else None


class SemanticCache:
    """Reuses an answer when a new question means the same as one already answered."""

    def __init__(self, embedder, threshold: float = 0.9, lookup_fn=lookup):
        self.embedder, self.threshold, self.lookup_fn = embedder, threshold, lookup_fn
        self.questions: list[str] = []
        self.answers: list[str] = []
        self.matrix = None
        self.hits = self.misses = 0

    def get(self, question: str):
        q = self.embedder.encode([question])[0]
        i = self.lookup_fn(q, self.matrix, self.threshold)
        if i is None:
            self.misses += 1
            return None
        self.hits += 1
        return {"answer": self.answers[i], "matched": self.questions[i]}

    def put(self, question: str, answer: str):
        v = self.embedder.encode([question])
        self.matrix = v if self.matrix is None else np.vstack([self.matrix, v])
        self.questions.append(question)
        self.answers.append(answer)


def pair_similarities(embedder, traffic) -> "pd.DataFrame":
    """Cosine similarity for every pair of cacheable questions, labelled same / different meaning."""
    import pandas as pd
    items = [t for t in traffic if t["group"]]
    vecs = embedder.encode([t["question"] for t in items])
    rows = []
    for (i, a), (j, b) in itertools.combinations(enumerate(items), 2):
        rows.append(dict(q1=a["question"], q2=b["question"], same=a["group"] == b["group"],
                         similarity=round(float(vecs[i] @ vecs[j]), 4)))
    return pd.DataFrame(rows)


def pick_threshold(pairs, margin: float = 0.01) -> float:                                     # Ex 5
    """Lowest threshold that never matches two questions with different meanings."""
    worst_wrong = pairs[~pairs.same].similarity.max()
    return round(min(1.0, float(worst_wrong) + margin), 4)


def fit_embedder(embedder, traffic):
    texts = [t["question"] for t in traffic]
    embedder.fit(texts)
    return embedder


# ------------------------------------------------------------------ routing
PERSONAL = ("my bill", "my usage", "my meter", "my mum", "charged", "struggling", "options", "compare", " and ", "but")


def route(question: str) -> str:                                                               # Ex 3
    q = question.lower()
    if len(q.split()) > 14 or sum(q.count(c) for c in "?.") > 1 or any(w in q for w in PERSONAL):
        return LARGE
    return SMALL


def request_cost(model: str, input_tokens: int = 1200, output_tokens: int = 150) -> float:
    p_in, p_out = config.PRICES_PER_MTOK[model]
    return (input_tokens * p_in + output_tokens * p_out) / 1e6


def evaluate_router(router, traffic) -> dict:
    """Quality comes from SIMULATED per-question outcomes for each model."""
    picks = [router(t["question"]) for t in traffic]
    ok = [t["large_ok"] if m == LARGE else t["small_ok"] for t, m in zip(traffic, picks)]
    hard = [t["hard"] for t in traffic]
    return {"share_to_small": round(sum(m == SMALL for m in picks) / len(picks), 3),
            "quality": round(sum(ok) / len(ok), 3),
            "hard_quality": round(sum(o for o, h in zip(ok, hard) if h) / max(1, sum(hard)), 3),
            "cost_per_1k_usd": round(1000 * sum(request_cost(m) for m in picks) / len(picks), 3)}


# ------------------------------------------------------------------ concurrency: a simulated provider
class SimulatedProvider:
    """Stands in for a model API with a concurrency limit. Over the limit it answers 429 at once;
    near the limit it slows down. Times are in simulated seconds x `scale`."""

    def __init__(self, capacity: int = 8, base_latency: float = 1.0, scale: float = 0.01, seed: int = 7):
        self.capacity, self.base, self.scale = capacity, base_latency, scale
        self.in_flight = 0
        self.rng = random.Random(seed)

    async def call(self):
        if self.in_flight >= self.capacity:
            await asyncio.sleep(0.05 * self.scale)
            raise RuntimeError("429 overloaded")
        self.in_flight += 1
        try:
            slow = 1 + 1.5 * (self.in_flight / self.capacity) ** 2
            await asyncio.sleep(self.base * slow * self.rng.uniform(0.7, 1.3) * self.scale)
            return "answer"
        finally:
            self.in_flight -= 1


async def limited_call(sem: asyncio.Semaphore, call, max_wait: float):                       # Ex 4
    """Wait up to max_wait for a free slot; if none, shed the request instead of piling on."""
    try:
        await asyncio.wait_for(sem.acquire(), timeout=max_wait)
    except asyncio.TimeoutError:
        return "shed"
    try:
        return await call()
    finally:
        sem.release()


async def load_test(provider, n: int = 200, arrivals_per_s: float = 12, limiter=None, scale: float = 0.01, seed: int = 1):
    """Send n requests at a steady rate (simulated seconds x scale). Returns a DataFrame of outcomes."""
    import pandas as pd
    rng = random.Random(seed)
    results = []

    async def one(i):
        t0 = time.perf_counter()
        try:
            out = await (limiter(provider.call) if limiter else provider.call())
            status = "shed" if out == "shed" else "ok"
        except RuntimeError:
            status = "error_429"
        results.append(dict(i=i, status=status, latency_s=(time.perf_counter() - t0) / scale))

    tasks = []
    for i in range(n):
        tasks.append(asyncio.create_task(one(i)))
        await asyncio.sleep(rng.expovariate(arrivals_per_s) * scale)
    await asyncio.gather(*tasks)
    return pd.DataFrame(results)


def load_summary(df, label):
    ok = df[df.status == "ok"]
    return {"run": label, "ok": round((df.status == "ok").mean(), 3), "error_429": round((df.status == "error_429").mean(), 3),
            "shed": round((df.status == "shed").mean(), 3),
            "p50_s": round(float(ok.latency_s.quantile(0.5)), 2) if len(ok) else None,
            "p95_s": round(float(ok.latency_s.quantile(0.95)), 2) if len(ok) else None}


# ------------------------------------------------------------------ the monthly plan
def monthly_cost(requests_per_month: float, cache_hit_rate: float, share_to_small: float,
                 input_tokens: int = 1200, output_tokens: int = 150) -> dict:
    model_calls = requests_per_month * (1 - cache_hit_rate)
    small = model_calls * share_to_small * request_cost(SMALL, input_tokens, output_tokens)
    large = model_calls * (1 - share_to_small) * request_cost(LARGE, input_tokens, output_tokens)
    return {"model_calls": round(model_calls), "small_usd": round(small), "large_usd": round(large),
            "total_usd": round(small + large)}


def replay(cache: SemanticCache, traffic) -> "pd.DataFrame":
    """Send the cacheable traffic through the cache in order. A 'wrong hit' served the answer to a
    question with a different meaning. The 'answer' stored is the question's group (a stand-in)."""
    import pandas as pd
    group_of = {t["question"]: t["group"] for t in traffic}
    rows = []
    for t in traffic:
        if not t["group"]:
            continue
        hit = cache.get(t["question"])
        if hit is None:
            cache.put(t["question"], t["group"])
            rows.append(dict(question=t["question"], outcome="miss", matched=""))
        else:
            right = group_of[hit["matched"]] == t["group"]
            rows.append(dict(question=t["question"], outcome="hit" if right else "WRONG hit", matched=hit["matched"]))
    return pd.DataFrame(rows)
