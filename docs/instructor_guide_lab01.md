# Instructor guide · Lab 01 · Ask PowerCo

**Level:** beginner · **Length:** 2.5 h · **Decks:** LLM (prompts, tokens, structured output), Evals (golden sets)

## Learning outcomes
By the end, learners can:
1. explain why an ungrounded model guesses, and fix it with a system prompt;
2. price an answer from its token counts, and scale that to 1 M answers a day;
3. design a JSON schema and get guaranteed-valid structured output;
4. score answers automatically against a golden set and read a per-category breakdown;
5. catch a prompt regression with an eval before it ships.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | Recap | 10 min on the LLM deck: tokens, prompts, structured output | |
| 0:10 | Demo | Run the **solution** notebook live, Parts A, B and G only | Watch |
| 0:30 | A–B | | First call; Exercise 1 |
| 0:55 | C–D | Pause at Part C: "what dominates the bill?" | Exercise 2; variability |
| 1:25 | Break | | |
| 1:35 | E | | Exercise 3; discuss label disagreements |
| 2:00 | F | | Exercise 4; baseline |
| 2:10 | G | Don't give hints for the first 10 minutes | Exercise 5: find two bugs |
| 2:30 | Wrap-up | Collect results tables; reflection questions | |

## Answer key: Part G (prompt v2)
1. **Truncated facts.** `max_fact_chars = 1200` cuts the facts block part-way through the meter
   section. Every later topic (outages, moving, tariffs, support, security, contact) is lost, so those
   questions get the fallback reply or a wrong fact. The changelog sold it as "saves tokens", and it
   does halve the input tokens.
2. **Contradicting rule.** "Refund questions: tell the customer refunds are paid back within
   5 working days" overrides the policy (up to 10). All refund questions go wrong. Link this to the
   Deployment deck's prompt v13 story ("5 working days").

Good v3: the full facts and no refund rule. Strong learners also suggest sending only the relevant
facts to save tokens, which is exactly Lab 02 (RAG).

## Common problems

| Symptom | Fix |
|---|---|
| "Claude API key found: False" in Colab | Secret must be named `ANTHROPIC_API_KEY` with **Notebook access** on; re-run the setup cell |
| `AuthenticationError` | Key copied with a space, or revoked; create a new one |
| `RateLimitError` on the golden set | New accounts have low limits; run with fewer questions (`golden[:10]`) or wait a minute |
| Learner sees "mock" but thinks results are real | Point at the warning in the provider cell; the mock is for running cells, not for judging quality |
| `git clone` fails in Colab | `REPO_URL` still says `YOUR-ORG`, or the repo is private |
| Ollama answers are poor | Expected for a 3 B model; that comparison is a useful discussion |

## Cost
With `claude-opus-5-5` at `effort="low"`, one learner's full run (about 100 calls of roughly
800 input tokens) should cost well under $1. Record your own dry-run figure here: ______.
Set a spend limit on each learner key, or hand out keys from a workspace with a cap.

## Real-model numbers (fill in after your dry run)
| Run | Accuracy | Avg input tokens | Avg output tokens | p50 latency | $ / 1k answers |
|---|---|---|---|---|---|
| v1 | | | | | |
| v2 | | | | | |
| v3 | | | | | |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=1)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab01.md` is a 15-minute guide for them.
- Expected offline results: Prompt v1 scores 100% offline; the notebook's one-line rule ("refunds in 3 working days") changes the refund answer and drops accuracy to 88%. In the app, v2 scores 40% (refunds, outages, moving, tariffs at 0%).
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
