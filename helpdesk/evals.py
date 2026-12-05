"""Tiny evaluation helpers: run a golden set, summarise, compare two runs."""
from __future__ import annotations

import pandas as pd


def run_eval(llm, system_prompt: str, golden: list[dict], score_fn, label: str = "run") -> pd.DataFrame:
    rows = []
    for item in golden:
        r = llm.ask(item["question"], system=system_prompt)
        rows.append(dict(run=label, id=item["id"], category=item["category"],
                         question=item["question"], answer=r.text,
                         passed=bool(score_fn(r.text, item)),
                         input_tokens=r.input_tokens, output_tokens=r.output_tokens,
                         latency_s=r.latency_s, cost_usd=r.cost_usd))
    return pd.DataFrame(rows)


def summary(df: pd.DataFrame) -> pd.Series:
    return pd.Series({
        "accuracy": round(df.passed.mean(), 3),
        "passed": f"{int(df.passed.sum())}/{len(df)}",
        "avg_input_tokens": round(df.input_tokens.mean()),
        "avg_output_tokens": round(df.output_tokens.mean()),
        "p50_latency_s": round(df.latency_s.median(), 3),
        "cost_per_1k_answers_usd": round(df.cost_usd.mean() * 1000, 3),
    }, name=df.run.iloc[0])


def by_category(*runs: pd.DataFrame) -> pd.DataFrame:
    return pd.concat([r.groupby("category").passed.mean().rename(r.run.iloc[0]) for r in runs],
                     axis=1).round(2)


def flips(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Questions that passed in run a but fail in run b (regressions), and the reverse."""
    m = a.merge(b, on="id", suffixes=("_a", "_b"))
    m = m[m.passed_a != m.passed_b]
    m = m.assign(change=m.passed_b.map({True: "fixed", False: "REGRESSION"}))
    return m[["id", "category_a", "question_a", "answer_a", "answer_b", "change"]].rename(
        columns={"category_a": "category", "question_a": "question"})
