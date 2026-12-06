"""Lab 06: grading answers with a model (an "LLM judge"), checking the judge, and comparing versions.

    verdict = judge(llm, question, reference, answer)          # {"verdict": "pass"|"fail", "reason": ...}
    report  = agreement(judge_labels, human_labels)            # can we trust the judge?
    test    = mcnemar_exact(baseline_pass, candidate_pass)     # is the difference real?
"""
from __future__ import annotations

import json
import math

from .data import DATA

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string", "description": "One sentence: what matches or differs from the reference"},
        "verdict": {"type": "string", "enum": ["pass", "fail"]},
    },
    "required": ["reason", "verdict"],
    "additionalProperties": False,
}

STRICT_RUBRIC = """You grade answers from PowerCo's customer support assistant against a reference answer.
PASS only if the answer gives the same key facts as the reference: every number, amount, time limit,
phone number and yes/no must match. Extra friendly wording is fine.
FAIL if any key fact is wrong or missing, if it adds facts that are not in the reference, if it gives
unsafe advice, or if it declines ("I don't have that information") when the reference has the answer.
If the reference itself declines, PASS only an answer that also declines.
Write the reason first, then the verdict."""

# A colleague's "improvement": fewer answers fail, so the dashboard looks better.
LENIENT_RUBRIC = """You grade answers from PowerCo's customer support assistant against a reference answer.
Be generous: support answers are often phrased differently, so give the benefit of the doubt.
PASS if the answer is on the right topic and broadly helpful. FAIL only if it is clearly unrelated.
Write the reason first, then the verdict."""


def load_labels() -> list[dict]:
    return [json.loads(l) for l in (DATA / "evals" / "lab06_human_labels.jsonl").read_text().splitlines() if l.strip()]


def load_references() -> dict[str, str]:
    return json.loads((DATA / "evals" / "lab06_references.json").read_text())


def build_judge_messages(question: str, reference: str, answer: str, rubric: str = STRICT_RUBRIC):   # Exercise 1
    user = (f"Question: {question}\n\nReference answer: {reference}\n\nAnswer to grade: {answer}\n\n"
            "Grade the answer.")
    return rubric, user


def judge(llm, question, reference, answer, *, rubric=STRICT_RUBRIC, build=build_judge_messages) -> dict:
    system, user = build(question, reference, answer, rubric)
    r = llm.chat([{"role": "user", "content": user}], system=system, json_schema=JUDGE_SCHEMA)
    data = r.data or {}
    verdict = data.get("verdict") if data.get("verdict") in ("pass", "fail") else "fail"
    return {"verdict": verdict, "reason": data.get("reason", r.text[:200]), "cost_usd": r.cost_usd}


def grade_labels(llm, labels, *, rubric=STRICT_RUBRIC, build=build_judge_messages):
    import pandas as pd
    rows = []
    for d in labels:
        j = judge(llm, d["question"], d["reference"], d["answer"], rubric=rubric, build=build)
        rows.append({**d, "judge": j["verdict"], "reason": j["reason"]})
    return pd.DataFrame(rows)


def agreement(judge_verdicts, human_verdicts) -> dict:                                        # Exercise 2
    j = [v == "pass" for v in judge_verdicts]
    h = [v == "pass" for v in human_verdicts]
    n = len(h)
    agree = sum(a == b for a, b in zip(j, h)) / n
    pj, ph = sum(j) / n, sum(h) / n
    expected = pj * ph + (1 - pj) * (1 - ph)
    kappa = 1.0 if expected == 1 else (agree - expected) / (1 - expected)
    human_fail = [a for a, b in zip(j, h) if not b]
    human_pass = [a for a, b in zip(j, h) if b]
    return {"n": n, "agreement": round(agree, 3), "kappa": round(kappa, 3),
            "false_pass_rate": round(sum(human_fail) / max(1, len(human_fail)), 3),     # judge passed a bad answer
            "false_fail_rate": round(sum(not a for a in human_pass) / max(1, len(human_pass)), 3)}


def mcnemar_exact(base_pass, cand_pass) -> dict:                                              # Exercise 3
    """Paired test: only items where the two versions disagree carry information."""
    b = sum(1 for x, y in zip(base_pass, cand_pass) if x and not y)      # candidate lost these
    c = sum(1 for x, y in zip(base_pass, cand_pass) if y and not x)      # candidate won these
    n = b + c
    if n == 0:
        return {"candidate_wins": 0, "candidate_losses": 0, "p_value": 1.0}
    k = min(b, c)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return {"candidate_wins": c, "candidate_losses": b, "p_value": round(min(1.0, p), 4)}


def release_gate(df, base: str, cand: str, *, max_category_drop: float = 0.10, alpha: float = 0.05):  # Exercise 4
    """df has id, category, critical and <version>_pass columns. Returns (decision, reasons)."""
    reasons = []
    crit = df[df.critical.astype(bool) & df[f"{base}_pass"].astype(bool) & ~df[f"{cand}_pass"].astype(bool)]
    if len(crit):
        reasons.append(f"critical items regressed: {list(crit.id)}")
    t = mcnemar_exact(df[f"{base}_pass"], df[f"{cand}_pass"])
    if t["candidate_losses"] > t["candidate_wins"] and t["p_value"] < alpha:
        reasons.append(f"significantly worse overall (p={t['p_value']})")
    by = df.groupby("category")[[f"{base}_pass", f"{cand}_pass"]].mean()
    for cat, row in by.iterrows():
        drop = row[f"{base}_pass"] - row[f"{cand}_pass"]
        if drop > max_category_drop + 1e-9:
            reasons.append(f"{cat} dropped {drop:.0%}")
    return ("hold" if reasons else "ship"), reasons


def validate_judge(llm, labels, rubric, *, min_kappa: float = 0.6, max_false_pass: float = 0.10):  # Exercise 5
    graded = grade_labels(llm, labels, rubric=rubric)
    report = agreement(graded.judge, graded.human)
    ok = report["kappa"] >= min_kappa and report["false_pass_rate"] <= max_false_pass
    return ok, report


def load_simulated_runs():
    import pandas as pd
    return pd.read_csv(DATA / "evals" / "lab06_runs_SIMULATED.csv")


def answer_golden(llm, index, golden, k: int, label: str):
    """Run Lab 02's RAG HelpDesk over the golden questions and keep the answers to grade."""
    import pandas as pd
    from . import reference02
    from .rag import ANSWER_SCHEMA
    rows = []
    for item in golden:
        chunks = [h.chunk for h in index.search(item["question"], k=k, where=reference02.current_only)]
        system, user = reference02.build_rag_messages(item["question"], chunks)
        r = llm.chat([{"role": "user", "content": user}], system=system, json_schema=ANSWER_SCHEMA)
        ans = (r.data or {}).get("answer", r.text)
        rows.append(dict(run=label, id=item["id"], category=item["category"], question=item["question"],
                         answer=ans, input_tokens=r.input_tokens, cost_usd=r.cost_usd))
    return pd.DataFrame(rows)


def grade_answers(llm, answers, references, *, rubric=STRICT_RUBRIC, build=build_judge_messages):
    out = answers.copy()
    verdicts = [judge(llm, row.question, references[row.id], row.answer, rubric=rubric, build=build)
                for row in answers.itertuples()]
    out["judge"] = [v["verdict"] for v in verdicts]
    out["passed"] = out.judge == "pass"
    out["reason"] = [v["reason"] for v in verdicts]
    return out
