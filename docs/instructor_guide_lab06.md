# Instructor guide · Lab 06 · Judge & Compare

**Level:** advanced · **Length:** 2.5 h · **Deck:** Evals (LLM-as-judge, judge validation, paired comparisons, release gates)

## Learning outcomes
By the end, learners can:
1. build an LLM judge with a rubric, a reference answer and structured output (reason before verdict);
2. validate a judge against human labels with agreement, Cohen's kappa and false-pass rate;
3. compare two versions question by question with McNemar's exact test, and read a p-value honestly;
4. write a release gate that catches critical regressions and category drops that averages hide;
5. explain why changing the judge and the product in one experiment invalidates the result.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | Show the two answers that keyword rules get backwards | |
| 0:10 | B | Point at "reason first" in the schema | Exercise 1 |
| 0:30 | C | Draw the 2×2 table; define false pass on it | Exercise 2; read the disagreements |
| 1:00 | D | "Only the disagreements carry information" | Exercise 3 |
| 1:25 | Break | | |
| 1:35 | E | | Exercise 4 (release gate) |
| 2:00 | F | Post the colleague's "100%!" message in the chat | Exercise 5 |
| 2:25 | G | | Reflection, save results |

## Answer key
- **Mock judge vs humans:** strict rubric agreement 0.95, kappa 0.90, false pass 0.056. Generous rubric:
  agreement 0.80, kappa 0.58, false pass 0.44 → rejected by `validate_judge`.
- **Part D (live):** k=3 vs k=1 on 25 questions: 0.96 vs 0.92 with the mock; McNemar p = 1.0. Not evidence.
- **Recorded runs (simulated, 200 questions):** v2 (small model) 0.705 vs 0.710, 5 wins / 6 losses, p = 1.0, about
  4× cheaper → **ship**. v3 (new prompt) 0.78, 17 wins / 3 losses, p = 0.0026, but S182 (security, critical)
  regresses → **hold**.
- **Part F:** the generous judge raises HelpDesk A from 96% to 100% with identical answers.

## What to expect with Claude
- The judge reads meaning, so "ten working days" passes and "NOT 10 working days" fails (the mock gets both wrong;
  use that as a talking point about what rule-based graders can't do).
- Claude's strict-judge agreement is usually high on this set; its disagreements are worth reading together.
- Judging 40 labels + 50 answers × 2 rubrics is ~180 calls. With Opus at low effort expect a few minutes and
  well under $1; switch the judge to a cheaper model for large classes.

## Common problems

| Symptom | Fix |
|---|---|
| Kappa is `nan` or a division error | Handle `expected == 1` (everyone said pass) |
| McNemar p-value > 1 | Cap at 1.0; when wins == losses the doubled tail exceeds 1 |
| Gate misses the category drop | Group by category on both columns, compare means, threshold > 0.10 |
| `df.critical & ...` errors | `critical` must be boolean; it is when loaded with `pd.read_csv` |

## Real-model numbers (fill in after your dry run)
| Judge | Agreement | Kappa | False pass | False fail |
|---|---|---|---|---|
| strict | | | | |
| generous | | | | |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=6)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab06.md` is a 15-minute guide for them.
- Expected offline results: Old articles on: *hold* (R07 regressed, outages -67%, refunds -25%; 96% vs 84%, p = 0.25). With the lenient judge: *ship*.
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
