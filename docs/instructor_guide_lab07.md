# Instructor guide · Lab 07 · Scale & Cost

**Level:** advanced · **Length:** 2.5 h · **Deck:** System Design (capacity, caching, routing, backpressure, cost)

## Learning outcomes
By the end, learners can:
1. size a service with Little's law and headroom, and check token-rate limits;
2. build a semantic cache and choose its threshold from labelled pairs, measuring wrong hits;
3. route between a small and a large model, judged on both cost and quality;
4. protect a rate-limited dependency with a concurrency limiter and load shedding;
5. turn the pieces into a monthly cost plan with a quality check beside every saving.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | Work the deck example on the board: 60 × 2 ÷ 6 = 20 pods | Exercise 1 |
| 0:20 | B | | Exercise 2; read the similarity table |
| 0:45 | C | "Which mistake is worse: easy→large or hard→small?" | Exercise 3 |
| 1:10 | Break | | |
| 1:20 | D | Explain 429s and why failing fast beats failing slowly | Exercise 4; read the load table |
| 1:45 | E | | The monthly bill |
| 2:00 | F | Finance asks for more hits… | Exercise 5 |
| 2:25 | G | | Reflection |

## Answer key
- **Part A:** 20 pods; 26 with 30% headroom; 13 / 26 / 52 for 1 / 2 / 4 s latency. 4.32M input tokens a minute at 60 req/s.
- **Part C:** all-large quality 0.973 at $7.80 / 1k; all-small 0.811 at $0.20 / 1k. The reference router sends 70% to
  small, quality 0.946, $2.46 / 1k.
- **Part E (keyword embedder):** cache hit rate 24%; $23.4k → $17.7k with the cache → $5.6k with the router (per month).
- **Part F:** at threshold 0.4 the keyword embedder serves 3 wrong answers (EV Night exit fee gets Fixed 12's $50;
  "large refund" gets the general refund time). The safe threshold is 0.577 (just above the most similar
  different-meaning pair) and serves none.
- In Colab the neural embedder is used: thresholds and hit rates differ (usually more safe hits). Learners'
  numbers will differ from these; the method is what's assessed.

## What to expect
- No model is needed in this lab; it runs the same with or without a key.
- Part D is a timing simulation with real `asyncio.sleep`, so numbers wobble ±2 points between runs. The pattern
  (429s without a limiter at 4/s; sheds instead of errors at 8/s) is stable.
- Top-level `await` works in Colab and Jupyter. In a plain Python script use `asyncio.run(...)`.

## Common problems

| Symptom | Fix |
|---|---|
| `pods_needed(60, 2, 6)` returns 20.0 or 21 | Use `math.ceil`, and beware float error (subtract a tiny epsilon) |
| `lookup` fails on an empty cache | Handle `matrix is None` and `len(matrix) == 0` before `argmax` |
| Slot never released after an error | `release()` must be in a `finally` |
| `RuntimeError: asyncio.run() cannot be called from a running event loop` | In a notebook use `await`, not `asyncio.run` |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=7)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab07.md` is a 15-minute guide for them.
- Expected offline results: At threshold 0.75 the meter-reading question reuses the refund answer. The router sends simple questions to Haiku and "struggling to pay" to Opus.
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
