# Instructor guide · Lab 04 · HelpDesk API

**Level:** intermediate · **Length:** 2.5 h · **Deck:** Backend (APIs, auth, rate limits, caching, observability)

## Learning outcomes
By the end, learners can:
1. wrap an LLM pipeline in a FastAPI service with validated request/response contracts;
2. authenticate clients with API keys (constant-time comparison) and rate-limit them with a token bucket;
3. cache responses with a TTL and LRU eviction, and choose a cache key that can't leak data between users;
4. add request ids, JSON logs, health/readiness endpoints and friendly errors; run a real server.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | Draw the request path: auth → validation → rate limit → cache → model | |
| 0:10 | B | | Exercise 1 (Pydantic models) |
| 0:30 | C | Explain timing attacks in one minute | Exercise 2 |
| 0:45 | D | Draw a bucket filling and draining | Exercise 3 (token bucket) |
| 1:10 | Break | | |
| 1:20 | E | | Exercise 4 (TTL cache) |
| 1:45 | F | Walk through `build_app`; show the 503 path | Read logs and metrics |
| 2:00 | G | Let them find the leak themselves | Exercise 5 |
| 2:20 | H | | Real server, reflection |

## Answer key
- **Part G:** caching on the question only means Ben (PC-100268) asking "What is my balance?" gets **Asha's**
  cached answer. Fix: the key includes everything the answer depends on (question, account id, prompt version),
  or personal questions are not cached at all.
- **Reflect 1:** auth first (cheapest rejection, and the rate limit needs the client name); validation before
  the limiter so junk doesn't spend tokens; cache before the model. Cache before auth would serve anyone.
- **Reflect 3:** the account id must come from a verified session token, never the request body: otherwise any
  client can ask as any customer.

## What to expect
- Everything runs in-process with `TestClient`, so no ports are needed in Colab. Part H starts uvicorn in a
  thread on port 8765; re-running it in the same session needs a runtime restart or another port.
- The token bucket check uses explicit `now=` times, so it's deterministic.

## Common problems

| Symptom | Fix |
|---|---|
| `422` on every request | The learner's `AskRequest` made `account_id` required; it needs `default=None` |
| Token bucket never refills | Not adding `(now - last) * rate` before checking, or not saving `last` |
| Cache returns expired items | Compare `expires < now`, and delete the entry when it's expired |
| `address already in use` in Part H | Restart the runtime, or change the port |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=4)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab04.md` is a 15-minute guide for them.
- Expected offline results: With `cache_key_v2`, Ben is shown Asha's balance ($42.10 in credit); with the safe key, his own. The rate limit allows about 5 quick questions, then 10 a minute.
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
