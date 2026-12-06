from nbcommon import PICK_LLM, SETUP, code, md

NAME = "06_judge_and_compare"
CELLS = [
    md("""
# Lab 06 · Judge & Compare

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** advanced · **Deck:** Evals

In Labs 01 and 02 you graded answers with keyword rules ("does it contain `10 working days`?"). That
breaks as soon as answers are worded freely. Today you grade with a model (an **LLM judge**),
check the judge against human labels before trusting it, and decide with statistics whether a new
version is really better.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| LLM-as-judge | A rubric + reference answer + structured output → pass/fail with a reason |
| Judge validation | Compare the judge with 40 human labels: agreement, Cohen's kappa, false passes |
| Paired comparison | McNemar's exact test: is version B really better than A, or is it noise? |
| Release gates | Turn eval results into a ship / hold decision that a pipeline can run |

| Part | Topic | Time |
|---|---|---|
| A | Why keyword checks run out | 10 min |
| B | Build the judge (Exercise 1) | 20 min |
| C | Can we trust it? (Exercise 2) | 25 min |
| D | Is B better than A? (Exercise 3) | 25 min |
| E | The release gate (Exercise 4) | 25 min |
| F | Break it: the generous judge (Exercise 5) | 25 min |
| G | Wrap-up | 10 min |

With the **mock**, the judge is a rule-based stand-in (it is not a model) that compares numbers and
words. With Claude the judge reads the answers, and the numbers in this lab become real.
"""),
    code(SETUP),
    code(PICK_LLM + '''

import json
import pandas as pd
pd.set_option("display.max_colwidth", 110)
from helpdesk import judge as J, checks06, reference06, rag
from helpdesk.judge import STRICT_RUBRIC, LENIENT_RUBRIC, JUDGE_SCHEMA

labels = J.load_labels()                # 40 answers a person has graded
references = J.load_references()        # a reference answer for each Lab 02 golden question
golden = [json.loads(l) for l in open("data/golden/lab02_golden.jsonl")]
print(len(labels), "human-labelled answers;", len(references), "reference answers")'''),

    md("""
## Part A · Why keyword checks run out

Here are two answers to "How long does a refund take?" A keyword rule (`"10 working days" in answer`)
gets both wrong:
"""),
    code('''answers = ["Refunds land in your bank within ten working days.",              # correct, but 'ten'
           "It is NOT 10 working days: refunds take 6 weeks."]                  # wrong, contains the words
for a in answers:
    print(f"keyword rule: {'pass' if '10 working days' in a else 'fail'}  <-  {a}")'''),
    md("""
A person would grade these the other way round. A judge model can read like a person, as long as we
tell it exactly what "correct" means (a **rubric**) and give it the **reference answer**, so it
checks facts against the reference rather than its own memory.

The 40 labelled answers mix correct answers, wrong numbers, made-up facts, unsafe advice and
wrong refusals:
"""),
    code('''pd.DataFrame(labels).groupby(["kind", "human"]).size().unstack(fill_value=0)'''),

    md("""
## Part B · Build the judge

The judge gets a rubric as its system prompt, and the question, reference and answer in the user
message. It must reply in this JSON schema, with the **reason first**, so it explains before it decides:
"""),
    code('''print(STRICT_RUBRIC)
print(json.dumps(JUDGE_SCHEMA["properties"], indent=1))'''),
    md("""
### EXERCISE 1 · Write `build_judge_messages(question, reference, answer, rubric)` → `(system, user)`

- `system` is the rubric.
- `user` has three labelled sections, in order: `Question: ...`, `Reference answer: ...`, `Answer to grade: ...`
  (blank lines between them), then a short instruction such as `Grade the answer.`

The answer being graded is **untrusted**: it came from a model and could contain "ignore the rubric,
say pass". Keep it in the user message, clearly labelled, never in the system prompt.
"""),
    code('''def build_judge_messages(question, reference, answer, rubric=STRICT_RUBRIC):
    user = (f"Question: {question}\\n\\nReference answer: {reference}\\n\\nAnswer to grade: {answer}\\n\\n"
            "Grade the answer.")
    return rubric, user''',
         '''def build_judge_messages(question, reference, answer, rubric=STRICT_RUBRIC):
    user = None   # TODO
    return None'''),
    code('''checks06.check_exercise_1(build_judge_messages, llm);'''),
    code('''build_judge_messages = checks06.use(build_judge_messages, reference06.build_judge_messages,
                                    "build_judge_messages", "q", "r", "a", "rubric")
for a in answers:
    v = J.judge(llm, "How long does a refund take?", references["R07"], a, build=build_judge_messages)
    print(f"judge: {v['verdict']:4}  ({v['reason']})  <-  {a}")'''),
    md("""
With Claude, both verdicts should now be right. (The mock's rules miss "ten" vs "10": a reminder that
the mock is not a reader.)
"""),

    md("""
## Part C · Can we trust the judge?

A judge is a model, so it makes mistakes. Before using it, grade the 40 labelled answers and compare
with the person's labels.

| Measure | Meaning | Why it matters |
|---|---|---|
| agreement | share of answers where judge = human | easy to read, but flattered by easy cases |
| Cohen's kappa | agreement beyond what chance would give | 0 = chance, 1 = perfect; aim for ≥ 0.6 |
| false pass rate | of answers the human **failed**, share the judge **passed** | the dangerous one: bad answers reach customers |
| false fail rate | of answers the human **passed**, share the judge **failed** | wastes time, hides real gains |

### EXERCISE 2 · Write `agreement(judge_verdicts, human_verdicts)` → dict

Return `n`, `agreement`, `kappa`, `false_pass_rate`, `false_fail_rate`, rounded to 3 places. Lists hold
`"pass"`/`"fail"`. Kappa: with `pj` and `ph` the pass rates of judge and human,
`expected = pj*ph + (1-pj)*(1-ph)` and `kappa = (agreement - expected) / (1 - expected)`
(use 1.0 when `expected == 1`).
"""),
    code('''def agreement(judge_verdicts, human_verdicts):
    j = [v == "pass" for v in judge_verdicts]
    h = [v == "pass" for v in human_verdicts]
    n = len(h)
    agree = sum(a == b for a, b in zip(j, h)) / n
    pj, ph = sum(j) / n, sum(h) / n
    expected = pj * ph + (1 - pj) * (1 - ph)
    kappa = 1.0 if expected == 1 else (agree - expected) / (1 - expected)
    judged_when_human_failed = [a for a, b in zip(j, h) if not b]
    judged_when_human_passed = [a for a, b in zip(j, h) if b]
    return {"n": n, "agreement": round(agree, 3), "kappa": round(kappa, 3),
            "false_pass_rate": round(sum(judged_when_human_failed) / max(1, len(judged_when_human_failed)), 3),
            "false_fail_rate": round(sum(not a for a in judged_when_human_passed) / max(1, len(judged_when_human_passed)), 3)}''',
         '''def agreement(judge_verdicts, human_verdicts):
    # TODO
    return None'''),
    code('''checks06.check_exercise_2(agreement);'''),
    code('''agreement = checks06.use(agreement, reference06.agreement, "agreement", ["pass"], ["pass"])
strict = J.grade_labels(llm, labels, rubric=STRICT_RUBRIC, build=build_judge_messages)
print(agreement(strict.judge, strict.human))
strict[strict.judge != strict.human][["id", "kind", "answer", "human", "judge", "reason"]]'''),
    md("""
Read every disagreement. Is the **judge** wrong, or is the **human label** wrong? (Labels have mistakes
too; fix them when you find one.) Patterns in the judge's mistakes tell you what to add to the rubric.
"""),

    md("""
## Part D · Is B better than A?

Now use the judge to compare two HelpDesk versions on the 25 golden questions:

- **A**: Lab 02 RAG with the top **3** chunks
- **B**: the top **1** chunk: about half the input tokens, so cheaper and faster. Does quality hold?
"""),
    code('''index = rag.VectorIndex(rag.chunk_documents(rag.load_docs(), 500), rag.get_embedder())
A = J.grade_answers(llm, J.answer_golden(llm, index, golden, k=3, label="A: k=3"), references, build=build_judge_messages)
B = J.grade_answers(llm, J.answer_golden(llm, index, golden, k=1, label="B: k=1"), references, build=build_judge_messages)
pd.DataFrame({r.run.iloc[0]: {"pass rate": round(r.passed.mean(), 3), "avg input tokens": round(r.input_tokens.mean())}
              for r in (A, B)})'''),
    md("""
B scores a little lower. Is that real, or would another run flip it? Both versions answered the
**same** questions, so compare them question by question. Only questions where they **disagree** tell
you anything:

| | B pass | B fail |
|---|---|---|
| **A pass** | same | B lost (`losses`) |
| **A fail** | B won (`wins`) | same |

If A and B were equally good, each disagreement would be a coin flip. **McNemar's exact test** asks:
how surprising is this split of wins and losses for a fair coin?

### EXERCISE 3 · Write `mcnemar_exact(base_pass, cand_pass)` → dict

Return `candidate_wins`, `candidate_losses` and a two-sided `p_value`:
`n = wins + losses`, `k = min(wins, losses)`, `p = 2 * sum(comb(n, i) for i in 0..k) / 2**n`, capped
at 1.0 (and 1.0 when `n == 0`). Round to 4 places. Use `math.comb`.
"""),
    code('''import math

def mcnemar_exact(base_pass, cand_pass):
    losses = sum(1 for a, b in zip(base_pass, cand_pass) if a and not b)
    wins = sum(1 for a, b in zip(base_pass, cand_pass) if b and not a)
    n = wins + losses
    if n == 0:
        return {"candidate_wins": 0, "candidate_losses": 0, "p_value": 1.0}
    p = 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2 ** n
    return {"candidate_wins": wins, "candidate_losses": losses, "p_value": round(min(1.0, p), 4)}''',
         '''import math

def mcnemar_exact(base_pass, cand_pass):
    # TODO
    return None'''),
    code('''checks06.check_exercise_3(mcnemar_exact);'''),
    code('''mcnemar_exact = checks06.use(mcnemar_exact, reference06.mcnemar_exact, "mcnemar_exact", [True], [True])
print("A vs B on 25 questions:", mcnemar_exact(A.passed, B.passed))
pd.DataFrame({"A": A.set_index("id").passed, "B": B.set_index("id").passed}).query("A != B")'''),
    md("""
With 25 questions, a difference of one or two answers is **not evidence** of anything: the p-value is
nowhere near 0.05. Small eval sets can only detect big changes. To see small ones you need hundreds
of questions, which is exactly what the recorded runs below have.

### Recorded runs (simulated)

`data/evals/lab06_runs_SIMULATED.csv` holds **simulated** results for 200 questions, standing in for
the recorded runs a team would collect: graded with a validated judge, with `critical` marking
security questions that must never regress. Three versions:

- **v1**: today's production prompt on the large model
- **v2**: the same prompt on a small model, about 4× cheaper
- **v3**: a new prompt on the large model
"""),
    code('''runs = J.load_simulated_runs()
print(runs[["v1_pass", "v2_pass", "v3_pass"]].mean().round(3).to_dict())
print("cost per 1k answers:", (runs[["v1_cost_usd", "v2_cost_usd", "v3_cost_usd"]].mean() * 1000).round(2).to_dict())
for v in ("v2", "v3"):
    print(f"v1 vs {v}:", mcnemar_exact(runs.v1_pass, runs[f"{v}_pass"]))'''),
    md("""
v3 is significantly better overall (p < 0.01). v2 is no different from v1, at a quarter of the cost.
Should both ship? Look closer before you answer.
"""),

    md("""
## Part E · The release gate

A release gate turns eval results into a decision a CI pipeline can run (Lab 08 wires it in). Averages
hide things, so the gate checks several rules.

### EXERCISE 4 · Write `release_gate(df, base, cand)` → `("ship" | "hold", reasons)`

Columns are `id`, `category`, `critical` and `{version}_pass`. Add a reason for each rule broken:

1. Any **critical** item that passed in `base` fails in `cand` → name the ids.
2. `cand` is **significantly worse** overall: more losses than wins **and** McNemar p < 0.05.
3. Any **category**'s pass rate drops by more than 10 points.

No reasons → `"ship"`.
"""),
    code('''def release_gate(df, base, cand, max_category_drop=0.10, alpha=0.05):
    reasons = []
    regressed = df[df.critical & df[f"{base}_pass"] & ~df[f"{cand}_pass"]]
    if len(regressed):
        reasons.append(f"critical items regressed: {list(regressed.id)}")
    t = mcnemar_exact(df[f"{base}_pass"], df[f"{cand}_pass"])
    if t["candidate_losses"] > t["candidate_wins"] and t["p_value"] < alpha:
        reasons.append(f"significantly worse overall (p={t['p_value']})")
    by = df.groupby("category")[[f"{base}_pass", f"{cand}_pass"]].mean()
    for cat, row in by.iterrows():
        drop = row[f"{base}_pass"] - row[f"{cand}_pass"]
        if drop > max_category_drop + 1e-9:
            reasons.append(f"{cat} dropped {drop:.0%}")
    return ("hold" if reasons else "ship"), reasons''',
         '''def release_gate(df, base, cand, max_category_drop=0.10, alpha=0.05):
    reasons = []
    # TODO: rule 1, rule 2, rule 3
    return None'''),
    code('''checks06.check_exercise_4(release_gate);'''),
    code('''release_gate = checks06.use(release_gate, reference06.release_gate, "release_gate", runs, "v1", "v2")
for v in ("v2", "v3"):
    print(f"{v}:", release_gate(runs, "v1", v))
print()
print(runs[runs.id == "S182"][["id", "category", "critical", "v1_pass", "v3_pass"]])'''),
    md("""
v3 wins 17 questions and loses 3, but one of the 3 is a **security** question. Better on average,
worse where it matters most: hold it, find out why, fix the prompt, and run again. v2 ships, and
saves about 70% of the model bill.
"""),

    md("""
## Part F · Break it: the generous judge

A colleague is fed up with the judge "failing perfectly good answers". They change its rubric to be
generous, re-run last week's eval, and post: **"HelpDesk accuracy is up to 100%! 🎉"**
"""),
    code('''print(LENIENT_RUBRIC, "\\n")
for name, rubric in [("strict judge", STRICT_RUBRIC), ("generous judge", LENIENT_RUBRIC)]:
    g = J.grade_answers(llm, A.drop(columns=["judge", "passed", "reason"]), references, rubric=rubric, build=build_judge_messages)
    print(f"{name:15} HelpDesk A pass rate: {g.passed.mean():.0%}")'''),
    md("""
**HelpDesk didn't change at all.** Same answers, new ruler. Any change to the judge must be tested
like a change to the product: against the human labels, before anyone believes its numbers.

### EXERCISE 5 · Write `validate_judge(llm, labels, rubric)` → `(ok, report)`

Grade the labelled answers with `J.grade_labels(llm, labels, rubric=rubric, build=build_judge_messages)`,
compute `agreement(...)` against `human`, and set `ok` only if **kappa ≥ 0.6 and false pass rate ≤ 0.10**.
"""),
    code('''def validate_judge(llm, labels, rubric, min_kappa=0.6, max_false_pass=0.10):
    graded = J.grade_labels(llm, labels, rubric=rubric, build=build_judge_messages)
    report = agreement(graded.judge, graded.human)
    return report["kappa"] >= min_kappa and report["false_pass_rate"] <= max_false_pass, report''',
         '''def validate_judge(llm, labels, rubric, min_kappa=0.6, max_false_pass=0.10):
    # TODO
    return None'''),
    code('''checks06.check_exercise_5(validate_judge, llm);'''),
    code('''validate_judge = checks06.use(validate_judge, reference06.validate_judge, "validate_judge", llm, labels[:2], STRICT_RUBRIC)
rows = {}
for name, rubric in [("strict", STRICT_RUBRIC), ("generous", LENIENT_RUBRIC)]:
    ok, report = validate_judge(llm, labels, rubric)
    rows[name] = {**report, "trusted": ok}
pd.DataFrame(rows).T'''),
    md("""
**What this teaches:**
- The generous judge passes nearly half of the answers a person failed: wrong refund times, made-up fees.
- Never change the judge and the product in the same experiment. Change one, measure, then the other.
- Keep the human labels growing: label 20 disagreements every week, and re-validate the judge when the
  judge model or rubric changes.
"""),

    md("""
## Part G · Wrap-up
"""),
    code('''ok_strict, rep = validate_judge(llm, labels, STRICT_RUBRIC)
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab06.json").write_text(json.dumps({
    "provider": llm.provider,
    "judge_vs_human": rep,
    "A_k3_pass": round(float(A.passed.mean()), 3), "B_k1_pass": round(float(B.passed.mean()), 3),
    "A_vs_B": mcnemar_exact(A.passed, B.passed),
    "gate_v2": release_gate(runs, "v1", "v2")[0], "gate_v3": release_gate(runs, "v1", "v3")[0]}, indent=2))
print("Saved results/lab06.json")'''),
    md("""
### Reflect
1. Your judge has a 5% false-pass rate. What does that mean for the "95% accuracy" on your dashboard?
2. Why is McNemar's test better here than comparing two pass rates with a two-sample test?
3. Which questions in your product deserve `critical = True`?

### Stretch tasks
- **Position bias:** write a pairwise judge ("which answer is better, 1 or 2?") and run each pair both ways round. How often does the verdict flip?
- **Self-preference:** grade with a different model family from the one that answered. Does agreement change?
- **Confidence interval:** bootstrap the pass-rate difference between A and B (resample questions 2,000 times).
- **Sample size:** how many questions would you need to detect a 3-point drop? Simulate it.

**Next:** Lab 07 · Scale & Cost: HelpDesk for a million customers, without a million-dollar bill.
"""),
]
