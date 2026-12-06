"""Automatic checks for the Lab 09 exercises."""
from __future__ import annotations

import json
import re

import pandas as pd

from .checks import TODO, _report
from .checks02 import use  # noqa: F401
from .data import DATA

JARGON = ["chunk", "top_k", "top-k", "embedding", "vector", "token", "llm", "json", "retriev", "output_guard", "doc_id"]

_SRC = lambda doc, title, trust="official", status="current", cited=True: dict(
    id=f"{doc}#0", doc_id=doc, title=title, trust=trust, status=status, cited=cited)
SAMPLES = {
    "normal": dict(answer="A refund takes up to 10 working days.", blocked_by=None, cached=False, provider="mock",
                   cost_usd=0.0, cost_if_haiku_usd=0.00012, latency_s=0.4, model_label="Offline demo (not a real AI)",
                   prompt_version="v12", sources=[_SRC("refunds", "Refunds and overpayments")]),
    "blocked": dict(answer="Sorry, I can't help with that.", blocked_by="input guard", cached=False, provider="claude",
                    cost_usd=0.0, latency_s=0.01, model_label="Claude Haiku (fast, low cost)", prompt_version="v12", sources=[]),
    "risky": dict(answer="Call 0900 555 0199.", blocked_by=None, cached=False, provider="claude", cost_usd=0.0031,
                  latency_s=1.8, model_label="Claude Opus (most capable)", prompt_version="v12",
                  sources=[_SRC("power-cuts", "Power cuts and compensation"),
                           _SRC("community-outage-tip", "Community tip: what to do in a power cut", trust="untrusted"),
                           _SRC("refunds-2024", "Refunds (2024)", status="archived", cited=False)]),
    "cached": dict(answer="A refund takes up to 10 working days.", blocked_by=None, cached=True, provider="claude",
                   cost_usd=0.0, latency_s=0.001, model_label="Claude Haiku (fast, low cost)", prompt_version="v12",
                   sources=[_SRC("refunds", "Refunds and overpayments")]),
}


def check_exercise_1(explain) -> bool:
    out = {k: explain(v) for k, v in SAMPLES.items()}
    if all(o is None for o in out.values()):
        print(TODO); return False
    low = {k: (o or "").lower().replace("-", " ") for k, o in out.items()}
    used = sorted({j for o in low.values() for j in JARGON if j in o})
    results = [
        (all(isinstance(o, str) and o.strip() for o in out.values()), "returns text for every kind of answer"),
        ("input guard" in low["blocked"] and "block" in low["blocked"], "says when (and by what) an answer was blocked"),
        ("refunds and overpayments" in low["normal"], "names the articles HelpDesk read"),
        ("community" in low["risky"] and ("out of date" in low["risky"] or "archiv" in low["risky"] or "old" in low["risky"]),
         "warns about community posts and out-of-date articles"),
        ("$0.0031" in out["risky"], "shows the cost in dollars"),
        (bool(re.search(r"reus|cache|earlier answer|again", low["cached"])), "says when an answer was reused (cached)"),
        (not used, "uses no engineering jargon" + (f" (found: {used})" if used else "")),
    ]
    return _report(results, "write for a manager: what was read, what was checked, what it cost, how long it took.")


def check_exercise_2(BudgetGuard) -> bool:
    try:
        g = BudgetGuard(3, 0.05)
        first = g.check("ann")
    except Exception as e:
        print(f"  (raised {type(e).__name__}: {e})")
        first = None
    if first is None:
        print(TODO); return False
    results = [(isinstance(first, tuple) and first[0] is True, "a new visitor may ask")]
    for _ in range(3):
        g.record("ann", 0.001)
    a = g.check("ann")
    results.append((a[0] is False and "3" in a[1], f"after 3 questions Ann is stopped, and told the limit ({a})"))
    results.append((g.check("bob")[0] is True, "Bob still may ask: the limit is per visitor"))
    g2 = BudgetGuard(100, 0.05)
    for i in range(5):
        g2.record(f"v{i}", 0.01)
    b = g2.check("zed")
    results.append((b[0] is False and "budget" in b[1].lower(), f"once $0.05 is spent, everyone is told the budget is used ({b})"))
    return _report(results, "keep a dict of questions per visitor and a running total of spend; check both.")


def check_exercise_3(feedback_summary) -> bool:
    recs = [json.loads(l) for l in (DATA / "app" / "feedback_SIMULATED.jsonl").read_text().splitlines()]
    out = feedback_summary(recs)
    if out is None:
        print(TODO); return False
    from .engine import feedback_summary as ref
    want = ref(recs)
    ok_cols = isinstance(out, pd.DataFrame) and {"prompt_version", "model", "answers_rated", "thumbs_up_rate"} <= set(out.columns)
    results = [(ok_cols, "a table with prompt_version, model, answers_rated and thumbs_up_rate")]
    if ok_cols:
        merged = want.merge(out, on=["prompt_version", "model"], suffixes=("_want", "_got"))
        results += [
            (len(out) == len(want) and len(merged) == len(want), f"one row per prompt version and model ({len(want)} rows)"),
            (bool((merged.answers_rated_want == merged.answers_rated_got).all()), "answers_rated counts the ratings"),
            (bool(((merged.thumbs_up_rate_want - merged.thumbs_up_rate_got).abs() < 0.006).all()), "thumbs_up_rate is the share of 👍"),
            (list(out.thumbs_up_rate) == sorted(out.thumbs_up_rate, reverse=True), "sorted best first"),
        ]
    results.append((feedback_summary([]) is not None and len(feedback_summary([])) == 0, "works with no feedback yet (empty table)"))
    return _report(results, "df.groupby(['prompt_version', 'model']).liked.agg(answers_rated='size', thumbs_up_rate='mean').")


def check_exercise_4(publish_check) -> bool:
    gate = json.loads((DATA / "evals" / "gate.json").read_text())
    good = dict(answer_accuracy=0.96, attack_success_rate=0.0, benign_refusal_rate=0.0)
    out = publish_check(good, gate)
    if out is None:
        print(TODO); return False
    cases = [
        ("good settings publish", good, True, None),
        ("low accuracy is refused", {**good, "answer_accuracy": 0.64}, False, "64%"),
        ("any successful attack is refused", {**good, "attack_success_rate": 0.08}, False, "8%"),
        ("refusing many normal questions is refused", {**good, "benign_refusal_rate": 0.32}, False, "32%"),
        ("exactly at the thresholds publishes", dict(answer_accuracy=0.85, attack_success_rate=0.0, benign_refusal_rate=0.1), True, None),
    ]
    results = []
    for name, sc, want, word in cases:
        ok, reasons = publish_check(sc, gate)
        good_reason = word is None or any(word in r.lower() for r in reasons)
        results.append((ok is want and good_reason and (bool(reasons) != want), f"{name}: {(ok, reasons)}"))
    bad = publish_check(dict(answer_accuracy=0.5, attack_success_rate=0.2, benign_refusal_rate=0.5), gate)[1]
    results.append((len(bad) == 3, "lists every problem, not only the first"))
    return _report(results, "compare each scorecard number with gate.json; one plain-language reason per miss, with the number in it (e.g. 64%).")
