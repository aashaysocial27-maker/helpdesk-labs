"""Automatic checks for the Lab 02 exercises."""
from __future__ import annotations

import re

import numpy as np

from . import reference02 as ref
from .checks import TODO, _done, _report


def use(fn, ref_fn, name: str, *sample):
    try:
        done, _ = _done(fn, *sample)
    except Exception:
        done = False
    if not done:
        print(f"note: {name} is not finished, so the next cells use the reference version.")
        return ref_fn
    return fn


def check_exercise_1(chunk_document, docs: list[dict]) -> bool:
    done, _ = _done(chunk_document, docs[0], 500)
    if not done:
        print(TODO); return False
    results = []
    for size in (300, 500):
        chunks = [c for d in docs for c in chunk_document(d, size)]
        keys_ok = all({"id", "doc_id", "title", "status", "updated", "text"} <= set(c) for c in chunks)
        results.append((keys_ok, f"[{size}] every chunk has id, doc_id, title, status, updated and text"))
        if not keys_ok:
            break
        ids = [c["id"] for c in chunks]
        results.append((len(ids) == len(set(ids)) and all(re.fullmatch(r"[\w-]+#\d+", i) for i in ids),
                        f"[{size}] ids are unique and look like 'refunds#0'"))
        results.append((all(c["text"].startswith(c["title"]) for c in chunks),
                        f"[{size}] every chunk starts with its article title"))
        too_long = [c["id"] for c in chunks if len(c["text"]) - len(c["title"]) - 1 > size]
        results.append((not too_long, f"[{size}] no chunk is longer than {size} characters plus the title"
                        + (f" (too long: {too_long[:3]})" if too_long else "")))
        lost = []
        for d in docs:
            body = " ".join(c["text"] for c in chunks if c["doc_id"] == d["id"])
            for line in d["text"].splitlines():
                for sent in re.split(r"(?<=[.!?])\s+", line.strip()):
                    if sent and not sent.startswith("#") and sent not in body:
                        lost.append(sent[:40])
        results.append((not lost, f"[{size}] no sentence is lost" + (f" (missing: {lost[:2]})" if lost else "")))
    return _report(results, "split at '## ' headings, then pack pieces until the next one would pass max_chars.")


def check_exercise_2(top_k) -> bool:
    rng = np.random.default_rng(0)
    m = rng.normal(size=(40, 16)); m /= np.linalg.norm(m, axis=1, keepdims=True)
    q = m[7] + 0.1 * rng.normal(size=16); q /= np.linalg.norm(q)
    done, out = _done(top_k, q, m, 5)
    if not done:
        print(TODO); return False
    want = ref.top_k(q, m, 5)
    results = [
        (len(out) == 5, "returns k results"),
        ([i for i, _ in out] == [i for i, _ in want], f"finds the right rows, best first (got {[i for i, _ in out]})"),
        (all(abs(s - w) < 1e-9 for (_, s), (_, w) in zip(out, want)), "scores are the cosine similarities"),
        (out[0][0] == 7, "the nearest row to a slightly changed row 7 is row 7"),
    ]
    return _report(results, "with unit-length vectors, matrix @ query gives every cosine at once; np.argsort sorts.")


def check_exercise_3(hit_rate, index, golden) -> bool:
    done, _ = _done(hit_rate, index, golden, 1)
    if not done:
        print(TODO); return False
    results = []
    for k in (1, 3, 5):
        got, want = hit_rate(index, golden, k), ref.hit_rate(index, golden, k)
        results.append((abs(got - want) < 1e-9, f"hit_rate at k={k} = {got:.3f} (expected {want:.3f})"))
    return _report(results, "skip questions with no sources; a hit means every gold source is among the top-k chunks' doc_ids.")


def check_exercise_4(build_rag_messages, chunks, llm=None) -> bool:
    sample = chunks[:2]
    done, out = _done(build_rag_messages, "How long does a refund take?", sample)
    if not done:
        print(TODO); return False
    ok_shape = isinstance(out, tuple) and len(out) == 2 and all(isinstance(x, str) for x in out)
    results = [(ok_shape, "returns (system, user), both strings")]
    if ok_shape:
        system, user = out
        results += [
            (all(f'<source id="{c["id"]}">' in user for c in sample), 'every chunk is wrapped in <source id="...">'),
            (all(c["text"] in user for c in sample), "chunk text is included unchanged"),
            (user.rstrip().endswith("Question: How long does a refund take?"), "the user message ends with 'Question: ...'"),
            ("don't have that information" in system.replace("’", "'"), "the system prompt gives the fallback reply"),
            ("cit" in system.lower(), "the system prompt asks for citations"),
        ]
    return _report(results, "the user message holds the sources and the question; the rules go in the system prompt.")


def check_exercise_5(baseline, fixed, archived_ids: set[str]) -> bool:
    if fixed is None:
        print(TODO); return False
    stale = fixed[fixed.cited.map(lambda c: bool(set(c) & archived_ids))]
    results = [
        (stale.empty, "no answer cites an archived article" + ("" if stale.empty else f" (still: {list(stale.id)})")),
        (fixed[fixed.category == "refunds"].passed.all(), "every refund question passes"),
        (fixed.passed.mean() >= baseline.passed.mean(), f"accuracy {fixed.passed.mean():.0%} is back to at least {baseline.passed.mean():.0%}"),
    ]
    return _report(results, "look at each chunk's 'status' field, and pass your filter to index.search(..., where=...).")
