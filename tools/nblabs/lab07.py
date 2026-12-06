from nbcommon import SETUP, code, md

NAME = "07_scale_and_cost"
CELLS = [
    md("""
# Lab 07 · Scale & Cost

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** advanced · **Deck:** System Design

PowerCo wants HelpDesk for all 1 million customers: about **3 million questions a month**, with a
lunchtime peak of **60 questions a second**. Today you size the system and cut the bill, without
making answers worse.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| Capacity planning | Little's law: how many servers for 60 requests/s at 2 s each? |
| Semantic caching | Reuse answers to questions that *mean* the same, and only those |
| Model routing | Send easy questions to a small, cheap model and hard ones to the large model |
| Backpressure | Limit requests in flight; shed load quickly instead of failing slowly |

| Part | Topic | Time |
|---|---|---|
| A | Capacity with Little's law (Exercise 1) | 20 min |
| B | Semantic cache (Exercise 2) | 25 min |
| C | Model router (Exercise 3) | 25 min |
| D | Backpressure and load shedding (Exercise 4) | 25 min |
| E | The monthly bill | 15 min |
| F | Break it: the cache threshold (Exercise 5) | 25 min |
| G | Wrap-up | 10 min |

This lab needs **no model at all**: it designs the system around one. The traffic file and the
per-model quality in it are **simulated** (`data/scale/lab07_traffic_SIMULATED.jsonl`), so everyone gets
the same numbers. Prices come from `helpdesk/config.py`.
"""),
    code(SETUP),
    code('''import asyncio, json, math
import numpy as np
import pandas as pd
pd.set_option("display.max_colwidth", 100)
from helpdesk import scale as S, checks07, reference07, rag, config

traffic = S.load_traffic()
print(len(traffic), "questions;", sum(t["hard"] for t in traffic), "of them hard (personal or multi-part)")
print("prices per million tokens (input, output):", config.PRICES_PER_MTOK)'''),

    md("""
## Part A · Capacity with Little's law

**Little's law:** the average number of requests *in flight* = arrival rate × time each one takes.

At 60 requests/s and 2 s per answer, 120 requests are in flight at any moment. If one server (a "pod")
can handle 6 at a time (it spends most of its time waiting for the model API), you need 120 ÷ 6 = **20 pods**.
Real traffic is bursty, so add **headroom**: with 30% you plan for 156 in flight → 26 pods.

### EXERCISE 1 · Write `pods_needed(requests_per_s, latency_s, per_pod_concurrency, headroom=0.0)`

Return a whole number of pods (round **up**: 3.2 pods means 4).
"""),
    code('''def pods_needed(requests_per_s, latency_s, per_pod_concurrency, headroom=0.0):
    in_flight = requests_per_s * latency_s
    return math.ceil(in_flight * (1 + headroom) / per_pod_concurrency - 1e-9)''',
         '''def pods_needed(requests_per_s, latency_s, per_pod_concurrency, headroom=0.0):
    # TODO
    return None'''),
    code('''checks07.check_exercise_1(pods_needed);'''),
    code('''pods_needed = checks07.use(pods_needed, reference07.pods_needed, "pods_needed", 60, 2, 6)
rows = []
for latency in (1, 2, 4):
    rows.append({"answer latency (s)": latency, "pods (30% headroom)": pods_needed(60, latency, 6, 0.3),
                 **S.tokens_per_minute(60, 1200, 150)})
pd.DataFrame(rows)'''),
    md("""
Two things to notice:
- **Latency is capacity.** Halving latency halves the pods. Shorter prompts and answers, streaming, and a faster model all reduce it.
- The model API has limits too: at 60 requests/s HelpDesk sends about **4.3 million input tokens a minute**.
  Check that against your provider's rate limits *before* launch day, not during it.
"""),

    md("""
## Part B · Semantic cache

Lab 04's cache only matched **exactly** the same question. Customers word things differently:
"How long does a refund take?" and "When will my refund arrive?" mean the same thing. A **semantic
cache** embeds each question and reuses an answer when a new question is **similar enough**.

### EXERCISE 2 · Write `lookup(query_vec, matrix, threshold)`

`matrix` holds one unit-length vector per cached question (or is `None` when the cache is empty).
Return the index of the most similar row if its cosine similarity is **≥ threshold**, else `None`.
"""),
    code('''def lookup(query_vec, matrix, threshold):
    if matrix is None or len(matrix) == 0:
        return None
    sims = matrix @ query_vec
    best = int(np.argmax(sims))
    return best if sims[best] >= threshold else None''',
         '''def lookup(query_vec, matrix, threshold):
    # TODO
    return None'''),
    code('''checks07.check_exercise_2(lookup);'''),
    code('''lookup = checks07.use(lookup, reference07.lookup, "lookup", np.ones(2) / 2 ** 0.5, np.eye(2), 0.5)
embedder = S.fit_embedder(rag.get_embedder(), traffic)
print("embedder:", embedder.name)

cache = S.SemanticCache(embedder, threshold=0.9, lookup_fn=lookup)
cache.put("How long does a refund take?", "Up to 10 working days.")
for q in ["How long does a refund take?", "how long does a refund take", "When will my refund arrive?",
          "What is the exit fee for the Fixed 12 tariff?"]:
    print(f"{q:50} -> {cache.get(q)}")'''),
    md("""
Which threshold? Too high and the cache almost never hits. Too low and it serves the answer to a
**different** question. To choose, look at real pairs of questions, labelled "same meaning" or not:
"""),
    code('''pairs = S.pair_similarities(embedder, traffic)
print(pairs.groupby("same").similarity.describe()[["count", "mean", "min", "max"]].round(3))
pairs.sort_values("similarity", ascending=False).head(12)'''),
    md("""
Notice the different-meaning pairs near the top: "exit fee for Fixed 12" vs "exit fee for EV Night"
share almost every word, but the answers differ ($50 vs no fee). You will come back to this in Part F.
"""),

    md("""
## Part C · Model router

The small model costs about **1/40th** of the large one per question. It is good at simple policy
questions and worse at personal, multi-part ones. A **router** looks at each question and picks a model.
"""),
    code('''for model in (S.SMALL, S.LARGE):
    print(f"{model:18} ${S.request_cost(model) * 1000:.2f} per 1,000 questions (1,200 tokens in, 150 out)")
print()
print("everything to the large model:", S.evaluate_router(lambda q: S.LARGE, traffic))
print("everything to the small model:", S.evaluate_router(lambda q: S.SMALL, traffic))'''),
    md("""
All-small is 40× cheaper, but it fails 3 out of 4 hard questions. (Quality here comes from the simulated
per-question outcomes in the traffic file.)

### EXERCISE 3 · Write `route(question)` → `S.SMALL` or `S.LARGE`

Use only the question text. Look at the hard questions below for patterns: length, more than one
question, words about the customer's own situation ("my bill", "my usage"), comparisons…
Goal: at least half the traffic to the small model, with quality within 3 points of all-large.
"""),
    code('''pd.DataFrame(traffic)[["question", "hard"]].sort_values("hard", ascending=False).head(12)'''),
    code('''def route(question):
    q = question.lower()
    personal = ("my bill", "my usage", "my meter", "my mum", "charged", "struggling", "options", "compare", " and ", "but")
    if len(q.split()) > 14 or sum(q.count(c) for c in "?.") > 1 or any(w in q for w in personal):
        return S.LARGE
    return S.SMALL''',
         '''def route(question):
    q = question.lower()
    # TODO: return S.LARGE for hard questions, S.SMALL otherwise
    return None'''),
    code('''checks07.check_exercise_3(route, traffic);'''),
    code('''route = checks07.use(route, reference07.route, "route", "hi")
router_result = S.evaluate_router(route, traffic)
print("your router:", router_result)
pd.DataFrame([{"question": t["question"], "hard": t["hard"], "routed to": route(t["question"])}
              for t in traffic if (route(t["question"]) == S.LARGE) != t["hard"]])'''),
    md("""
The table shows the questions your router got "wrong". Sending an easy question to the large model only
costs money. Sending a hard one to the small model costs quality. Which mistake is worse for PowerCo?

In production, a router is often a **small classifier model** trained on logged questions, and it is
evaluated exactly like this: cost and quality, on a held-out set.
"""),

    md("""
## Part D · Backpressure and load shedding

The model API accepts only so many requests at once. Here a **simulated** provider accepts 8 at a time,
slows down as it gets busy, and rejects anything over the limit with a `429` error. (Times are
simulated seconds, sped up 100×, so this runs in a few seconds.)

If every pod fires every request straight at the API, bursts cause 429s. The fix is a **limiter**:
at most N requests in flight; others wait briefly for a slot, and if none frees up in time they are
**shed**: answered at once with "busy, please retry" instead of an error after a long wait.

### EXERCISE 4 · Write `limited_call(sem, call, max_wait)`

`sem` is an `asyncio.Semaphore`; `call` is an async function with no arguments.
- Wait up to `max_wait` seconds for a slot: `await asyncio.wait_for(sem.acquire(), timeout=max_wait)`.
  On `asyncio.TimeoutError` return `"shed"`.
- Otherwise `return await call()`, and **always** release the slot afterwards, even if the call raises.
"""),
    code('''async def limited_call(sem, call, max_wait):
    try:
        await asyncio.wait_for(sem.acquire(), timeout=max_wait)
    except asyncio.TimeoutError:
        return "shed"
    try:
        return await call()
    finally:
        sem.release()''',
         '''async def limited_call(sem, call, max_wait):
    # TODO
    return None'''),
    code('''ex4_ok = checks07.check_exercise_4(limited_call)'''),
    code('''if not ex4_ok:
    print("note: limited_call is not finished, so the next cells use the reference version.")
    limited_call = reference07.limited_call

async def compare(rate):
    rows = []
    for label, slots in [("no limiter", None), ("limit 8, wait up to 1 s", 8), ("limit 6, wait up to 1 s", 6)]:
        limiter = None
        if slots:
            sem = asyncio.Semaphore(slots)
            limiter = lambda call, sem=sem: limited_call(sem, call, 1.0 * 0.01)   # 1 simulated second
        df = await S.load_test(S.SimulatedProvider(capacity=8), arrivals_per_s=rate, limiter=limiter)
        rows.append({"arrivals/s": rate, **S.load_summary(df, label)})
    return rows

pd.DataFrame(await compare(4) + await compare(8))'''),
    md("""
Read it in two halves (your numbers will wobble a little: it's a timing simulation):

- **4/s, about at capacity:** without a limiter, bursts cause 429 errors. With one, bursts wait a moment
  in line instead, and nearly everyone is served.
- **8/s, double capacity:** no trick serves more than capacity. The limiter's job is to fail **fast and
  cleanly**: instead of hammering an overloaded API, it sheds the excess at once with a clear message.
  The real fix is more capacity (Part A), a cache (Part B) or a cheaper path (Part C).

`limit 6` keeps the provider out of its slow zone, so the requests it does send finish faster.
"""),

    md("""
## Part E · The monthly bill

Put it together for 3 million questions a month. The cache hit rate comes from replaying the traffic
through the cache at a safe threshold (Part F explains how it's chosen).
"""),
    code('''safe = S.pick_threshold(pairs)
replay_safe = S.replay(S.SemanticCache(embedder, safe, lookup_fn=lookup), traffic)
hit_rate = (replay_safe.outcome == "hit").mean() * (len(replay_safe) / len(traffic))   # hard questions are never cached
plan = pd.DataFrame({
    "all large, no cache": S.monthly_cost(3e6, 0, 0),
    "+ semantic cache": S.monthly_cost(3e6, hit_rate, 0),
    "+ router": S.monthly_cost(3e6, hit_rate, router_result["share_to_small"]),
}).T
print(f"cache hit rate: {hit_rate:.0%}   small-model share: {router_result['share_to_small']:.0%}")
plan'''),
    md("""
That's the same service at a fraction of the bill, and every saving has a **quality check** next to it:
the router was judged on quality, and the cache on wrong hits. Without those checks, cost cutting just
moves the cost to your customers.
"""),

    md("""
## Part F · Break it: the cache threshold

The finance team sees the cache hit rate and asks for more. An engineer lowers the threshold to **0.4**:
"*more hits, lower bill*". The dashboard looks great:
"""),
    code('''for threshold in (0.4, safe):
    rep = S.replay(S.SemanticCache(embedder, threshold, lookup_fn=lookup), traffic)
    print(f"threshold {threshold:.3f}: {rep.outcome.value_counts().to_dict()}")
rep = S.replay(S.SemanticCache(embedder, 0.4, lookup_fn=lookup), traffic)
rep[rep.outcome == "WRONG hit"]'''),
    md("""
Every "WRONG hit" is a customer who asked one thing and got the answer to another. For example,
"Is there an exit fee on the EV Night tariff?" gets the cached Fixed 12 answer, "$50" (EV Night has no
exit fee), and "Why does a large refund take longer?" gets the general refund time. The hit-rate
dashboard counts these as **successes**. (With a neural embedder the exact pairs differ; read your table.)

### EXERCISE 5 · Write `pick_threshold(pairs, margin=0.01)`

Return the lowest threshold that **never** matches two questions with different meanings: the highest
similarity among pairs where `same` is False, plus `margin`, capped at 1.0 and rounded to 4 places.
"""),
    code('''def pick_threshold(pairs, margin=0.01):
    worst_wrong = pairs[~pairs.same].similarity.max()
    return round(min(1.0, float(worst_wrong) + margin), 4)''',
         '''def pick_threshold(pairs, margin=0.01):
    # TODO
    return None'''),
    code('''checks07.check_exercise_5(pick_threshold, pairs, embedder, traffic);'''),
    code('''pick_threshold = checks07.use(pick_threshold, reference07.pick_threshold, "pick_threshold", pairs)
fixed = S.replay(S.SemanticCache(embedder, pick_threshold(pairs), lookup_fn=lookup), traffic)
print("threshold:", pick_threshold(pairs), fixed.outcome.value_counts().to_dict())'''),
    md("""
**What this teaches:**
- Measure the cache by **wrong hits**, not only by hit rate. Put wrong hits on the same dashboard.
- Choose thresholds from **labelled pairs**, and re-check them when the embedding model changes.
- With the keyword embedder the safe threshold leaves few hits: it can't tell that "when will it arrive"
  means "how long does it take". A neural embedder (the default in Colab) separates meanings better,
  so the safe threshold keeps more hits. Better embeddings are a cost saving.
- Some questions should never be cached: anything about the customer's own account (Lab 04).
"""),

    md("""
## Part G · Wrap-up
"""),
    code('''(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab07.json").write_text(json.dumps({
    "embedder": embedder.name,
    "pods_60rps_2s_6perpod_30pct": pods_needed(60, 2, 6, 0.3),
    "router": router_result,
    "safe_threshold": pick_threshold(pairs),
    "cache_hit_rate": round(float(hit_rate), 3),
    "monthly_plan_usd": plan.total_usd.to_dict()}, indent=2))
print("Saved results/lab07.json")'''),
    md("""
### Reflect
1. Which saving would you ship first, the cache or the router? What would you monitor after launch?
2. The provider has an outage. What should HelpDesk do: queue, shed, fall back to the small model, or show the help-centre article?
3. Where else could you cut tokens? (Hint: Lab 02's `k`, the system prompt, answer length, prompt caching.)

### Stretch tasks
- **Prompt caching:** the system prompt and tool definitions are identical on every call. Find your provider's prompt-caching price and add it to `monthly_cost`.
- **Batch:** some work isn't urgent (nightly ticket summaries). Batch APIs cost about half. Which HelpDesk jobs could use them?
- **Learned router:** train a logistic regression on the question embeddings to predict `hard`. Does it beat your rules?
- **Autoscaling:** given a day's traffic curve, how many pod-hours does Part A's formula need, compared with running 26 pods all day?

**Next:** Lab 08 · Ship It: containers, CI with an eval gate, canary releases and rollback.
"""),
]
