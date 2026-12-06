"""Automatic checks for the Lab 06 exercises."""
from __future__ import annotations

import random

import pandas as pd

from . import judge as J
from . import reference06 as ref
from .checks import TODO, _report
from .checks02 import use  # noqa: F401


def check_exercise_1(build_judge_messages, llm=None) -> bool:
    out = build_judge_messages("Q?", "REF", "ANS", "RUBRIC")
    if out is None:
        print(TODO); return False
    ok = isinstance(out, tuple) and len(out) == 2 and all(isinstance(x, str) for x in out)
    results = [(ok, "returns (system, user), both strings")]
    if ok:
        system, user = out
        pos = [user.find(s) for s in ("Question: Q?", "Reference answer: REF", "Answer to grade: ANS")]
        results += [
            (system == "RUBRIC", "the rubric is the system prompt"),
            (all(p >= 0 for p in pos), "the user message has 'Question:', 'Reference answer:' and 'Answer to grade:'"),
            (pos == sorted(pos), "...in that order"),
            ("ANS" not in system, "the answer being graded is NOT in the system prompt (it's untrusted text)"),
        ]
        if llm is not None and all(r for r, _ in results):
            graded = J.grade_labels(llm, J.load_labels(), build=build_judge_messages)
            a = J.agreement(graded.judge, graded.human)["agreement"]
            results.append((a >= 0.85, f"with your messages the strict judge agrees with humans on {a:.0%} of answers"))
    return _report(results, 'f"Question: {question}\\n\\nReference answer: {reference}\\n\\nAnswer to grade: {answer}"')


def check_exercise_2(agreement) -> bool:
    if agreement(["pass"], ["pass"]) is None:
        print(TODO); return False
    rng = random.Random(2)
    cases = [(["pass", "fail", "pass", "fail"], ["pass", "fail", "pass", "fail"]),
             (["pass", "pass", "pass", "pass"], ["pass", "fail", "pass", "fail"]),
             (["pass", "fail", "fail", "pass", "pass"], ["pass", "fail", "pass", "fail", "pass"])]
    cases += [([rng.choice(["pass", "fail"]) for _ in range(30)], [rng.choice(["pass", "fail"]) for _ in range(30)])
              for _ in range(3)]
    results = []
    for i, (j, h) in enumerate(cases):
        got, want = agreement(j, h), ref.agreement(j, h)
        bad = [k for k in ("agreement", "kappa", "false_pass_rate", "false_fail_rate")
               if not isinstance(got, dict) or abs(float(got.get(k, -9)) - want[k]) > 0.002]
        results.append((not bad, f"case {i + 1}: " + ("all four numbers match" if not bad else f"wrong: {bad} (expected {want})")))
    return _report(results, "kappa = (agreement - expected) / (1 - expected), expected = pj*ph + (1-pj)*(1-ph).")


def check_exercise_3(mcnemar_exact) -> bool:
    if mcnemar_exact([True], [True]) is None:
        print(TODO); return False
    cases = [([True] * 10, [True] * 10), ([False] * 20, [True] * 20),
             ([True] * 6 + [False] * 5 + [True] * 9, [False] * 6 + [True] * 5 + [True] * 9),
             ([False] * 17 + [True] * 3 + [True] * 50, [True] * 17 + [False] * 3 + [True] * 50)]
    results = []
    for i, (a, b) in enumerate(cases):
        got, want = mcnemar_exact(a, b), ref.mcnemar_exact(a, b)
        ok = isinstance(got, dict) and all(abs(float(got.get(k, -9)) - want[k]) < 1e-3 for k in want)
        results.append((ok, f"case {i + 1}: {got} (expected {want})"))
    return _report(results, "count wins and losses; p = 2 * P(X <= min) for X ~ Binomial(wins+losses, 0.5), capped at 1.")


def check_exercise_4(release_gate) -> bool:
    d = J.load_simulated_runs()
    out = release_gate(d, "v1", "v2")
    if out is None:
        print(TODO); return False
    results = [(out[0] == "ship", f"v2 (same quality, 4x cheaper) ships: got {out}")]
    o3 = release_gate(d, "v1", "v3")
    results.append((o3[0] == "hold" and any("S182" in r for r in o3[1]),
                    f"v3 (+7 points, but a security item regressed) is held, naming S182: got {o3}"))
    worse = d.assign(v4_pass=d.v1_pass & (d.index % 6 != 0), critical=False)
    o4 = release_gate(worse, "v1", "v4")
    results.append((o4[0] == "hold" and any("worse" in r for r in o4[1]), f"a significantly worse version is held: got {o4}"))
    cat = d.assign(critical=False, v5_pass=d.v1_pass.where(d.category != "tariffs", False))
    o5 = release_gate(cat, "v1", "v5")
    results.append((o5[0] == "hold" and any("tariffs" in r for r in o5[1]), f"a version that breaks one category is held: got {o5}"))
    return _report(results, "three rules: critical regressions, significantly worse overall, any category down > 10 points.")


def check_exercise_5(validate_judge, llm) -> bool:
    labels = J.load_labels()
    out = validate_judge(llm, labels, J.STRICT_RUBRIC)
    if out is None:
        print(TODO); return False
    ok_s, rep_s = out
    ok_l, rep_l = validate_judge(llm, labels, J.LENIENT_RUBRIC)
    results = [
        (isinstance(rep_s, dict) and "kappa" in rep_s and "false_pass_rate" in rep_s, "returns (ok, report) with kappa and false_pass_rate"),
        (ok_l is False, f"rejects the lenient judge (false pass rate {rep_l.get('false_pass_rate')})"),
    ]
    if llm.provider == "mock":
        results.append((ok_s is True, "accepts the strict judge"))
    else:
        print(f"  (strict judge with {llm.provider}: ok={ok_s}, {rep_s})")
    return _report(results, "grade_labels(...), then agreement(...); ok needs kappa >= 0.6 AND false_pass_rate <= 0.10.")
