from nbcommon import PICK_LLM, SETUP, code, md

NAME = "04_helpdesk_api"
CELLS = [
    md("""
# Lab 04 · HelpDesk API

**Time:** about 2.5 hours · **Runs in:** Google Colab (or Codespaces) · **Level:** intermediate · **Deck:** Backend

So far HelpDesk lives in a notebook. The PowerCo app, the website and the call-centre tools need to
reach it over HTTP. Today you put it behind a **web API** with the protections every production
API needs.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| Request/response contracts | Validate every request with Pydantic models; reject bad input with a clear error |
| Authentication | Only known client apps, with an API key, can call HelpDesk |
| Rate limiting | A token bucket per client, so one runaway client can't use everyone's budget |
| Caching | Answer repeated questions without paying for the model again, **without** mixing up customers |

We use **FastAPI**, and test it with its `TestClient`, which calls the app in-process: no server
or network needed, so it works in Colab. Part H starts a real server.

| Part | Topic | Time |
|---|---|---|
| A | From function to API | 10 min |
| B | Contracts (Exercise 1) | 20 min |
| C | Authentication (Exercise 2) | 15 min |
| D | Rate limiting (Exercise 3) | 25 min |
| E | Caching (Exercise 4) | 25 min |
| F | Production basics: request ids, logs, health, errors | 15 min |
| G | Break it: the cache key (Exercise 5) | 20 min |
| H | Run a real server, wrap-up | 15 min |
"""),
    code(SETUP),
    code(PICK_LLM + '''

import json, time
import pandas as pd
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from helpdesk import api, checks04, reference04
from helpdesk.api import Settings, build_app

desk = api.default_desk(llm)          # Lab 02 retrieval + every Lab 03 defence
settings = Settings(api_keys={"dev-key-123": "web-app", "ops-key-9": "ops-dashboard"})
KEY = {"X-API-Key": "dev-key-123"}
print(desk.answer("How long does a refund take?")["answer"])'''),

    md("""
## Part A · From function to API

`desk.answer(question, account_id)` is a Python function. An API wraps it in HTTP:

```
PowerCo app ──POST /v1/ask {"question": "...", "account_id": "PC-100231"}──▶ HelpDesk API
            ◀──200 {"answer": "...", "citations": [...], "cached": false, "request_id": "..."}──
```

Between the request arriving and `desk.answer` running, the API checks **who** is calling, **whether
they're allowed** right now, **whether the request makes sense**, and **whether we already know the
answer**. Each of those is one part of this lab. `api.build_app(...)` assembles the app from parts,
so you can plug yours in.
"""),

    md("""
## Part B · Contracts

### EXERCISE 1 · Write `AskRequest` and `AskResponse`

Pydantic models describe and **validate** JSON. FastAPI uses them to reject bad requests with a
`422` error before your code runs, and to generate the API docs at `/docs`.

- `AskRequest`: `question`, a string of 1 to 500 characters; `account_id`, optional (default `None`),
  matching `^PC-\\d{6}$`.
- `AskResponse`: `answer` (str), `citations` (list of str, default empty), `cached` (bool, default False),
  `blocked_by` (str or None, default None), `request_id` (str).
"""),
    code('''class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    account_id: str | None = Field(default=None, pattern=r"^PC-\\d{6}$")

class AskResponse(BaseModel):
    answer: str
    citations: list[str] = []
    cached: bool = False
    blocked_by: str | None = None
    request_id: str''',
         '''class AskRequest(BaseModel):
    question: str            # TODO: 1 to 500 characters, using Field(...)
    # TODO: account_id - optional, must look like PC-123456

class AskResponse(BaseModel):
    answer: str
    # TODO: citations, cached, blocked_by, request_id'''),
    code('''checks04.check_exercise_1(AskRequest, AskResponse);'''),
    code('''import pydantic
try:
    AskRequest(question="")                      # should be rejected...
    print("note: AskRequest is not finished, so the next cells use the reference version.")
    request_model = reference04.AskRequest
except pydantic.ValidationError:                 # ...and it is: use yours
    request_model = AskRequest

open_door = lambda key, keys: "anyone"           # no authentication yet
client = TestClient(build_app(desk, settings, request_model=request_model, check_key=open_door))
r = client.post("/v1/ask", json={"question": "How long does a refund take?"})
print(r.status_code, r.json())
r = client.post("/v1/ask", json={"question": "", "account_id": "12345"})
print(r.status_code, json.dumps(r.json(), indent=1)[:600])'''),
    md("""
The second request never reached the model: validation rejected it for free, with an error that
says exactly what is wrong. Cheap checks first, expensive model last.
"""),

    md("""
## Part C · Authentication

Every client app gets its own **API key**, sent in the `X-API-Key` header. Knowing *which* client is
calling lets you rate-limit and bill per client, and revoke one key without breaking the others.

### EXERCISE 2 · Write `check_api_key(key, api_keys)`

`api_keys` maps key → client name, e.g. `{"dev-key-123": "web-app"}`. Return the client name if the
key is valid, else `None` (also for a missing key). Compare with `hmac.compare_digest`, which takes
the same time whether the first character or the last one differs, so attackers can't guess a key
one character at a time.
"""),
    code('''import hmac

def check_api_key(key, api_keys):
    if not key:
        return None
    for valid, client in api_keys.items():
        if hmac.compare_digest(key, valid):
            return client
    return None''',
         '''import hmac

def check_api_key(key, api_keys):
    # TODO: return the client name for a valid key, else None
    return None'''),
    code('''checks04.check_exercise_2(check_api_key);'''),
    code('''if check_api_key("dev-key-123", settings.api_keys) != "web-app":
    print("note: check_api_key is not finished, so the next cells use the reference version.")
    check_api_key = reference04.check_api_key
client = TestClient(build_app(desk, settings, request_model=request_model, check_key=check_api_key))
for headers in ({}, {"X-API-Key": "guess"}, KEY):
    r = client.post("/v1/ask", json={"question": "How do I report a power cut?"}, headers=headers)
    print(headers or "(no key)", "->", r.status_code, r.json().get("detail") or r.json()["answer"][:60])'''),
    md("""
Keys belong in a secret store or environment variables, never in code. `Settings.from_env()` reads
`HELPDESK_API_KEYS`; in Colab use Secrets, as with your Claude key.
"""),

    md("""
## Part D · Rate limiting

Each answer costs money. A buggy client retrying in a loop, or an attacker, could spend the whole
month's budget in an hour. A **token bucket** gives each client `burst` tokens that refill at
`rate_per_min`; each request spends one, and with no tokens left the API answers `429 Too Many Requests`
with a `Retry-After` header.

### EXERCISE 3 · Write the `TokenBucket` class

`allow(key, now=None)` returns `(True, 0.0)` if the request may go ahead, else `(False, seconds_to_wait)`.
Use `now` when given (tests pass fake times) and `time.monotonic()` otherwise.
"""),
    code('''class TokenBucket:
    def __init__(self, rate_per_min: float, burst: int):
        self.rate = rate_per_min / 60.0           # tokens per second
        self.burst = burst
        self.state = {}                           # key -> (tokens, last_time)

    def allow(self, key, now=None):
        now = time.monotonic() if now is None else now
        tokens, last = self.state.get(key, (float(self.burst), now))
        tokens = min(self.burst, tokens + (now - last) * self.rate)
        if tokens >= 1:
            self.state[key] = (tokens - 1, now)
            return True, 0.0
        self.state[key] = (tokens, now)
        return False, (1 - tokens) / self.rate''',
         '''class TokenBucket:
    def __init__(self, rate_per_min: float, burst: int):
        self.rate = rate_per_min / 60.0           # tokens per second
        self.burst = burst
        self.state = {}                           # key -> (tokens, last_time)

    def allow(self, key, now=None):
        # TODO: refill the key's tokens for the time since last, capped at burst;
        #       spend one if you can; otherwise say how long until one is available
        return None'''),
    code('''checks04.check_exercise_3(TokenBucket);'''),
    code('''if TokenBucket(60, 3).allow("x", now=0.0) is None:
    print("note: TokenBucket is not finished, so the next cells use the reference version.")
    TokenBucket = reference04.TokenBucket
client = TestClient(build_app(desk, settings, request_model=request_model, check_key=check_api_key,
                              limiter=TokenBucket(rate_per_min=6, burst=3)))
codes = [client.post("/v1/ask", json={"question": f"How do I pay my bill? ({i})"}, headers=KEY).status_code
         for i in range(5)]
print("web-app, 5 quick requests:", codes)
r = client.post("/v1/ask", json={"question": "How do I pay?"}, headers={"X-API-Key": "ops-key-9"})
print("ops-dashboard, same moment:", r.status_code, "(its own bucket)")'''),

    md("""
## Part E · Caching

Many customers ask the same thing ("How do I report a power cut?"). A cache returns the stored
answer: no model call, almost no latency, no cost.

### EXERCISE 4 · Write the `TTLCache` class

- `get(key, now=None)`: the stored value, or `None` if missing or expired. Count `hits` and `misses`.
- `put(key, value, now=None)`: store it until `now + ttl_s`.
- Keep at most `max_items`: when full, drop the **least recently used** entry.

*Tip:* `collections.OrderedDict` with `move_to_end(key)` and `popitem(last=False)`.
"""),
    code('''from collections import OrderedDict

class TTLCache:
    def __init__(self, ttl_s=300, max_items=1000):
        self.ttl, self.max = ttl_s, max_items
        self.data = OrderedDict()                 # key -> (expires_at, value)
        self.hits = self.misses = 0

    def get(self, key, now=None):
        now = time.monotonic() if now is None else now
        item = self.data.get(key)
        if item is None or item[0] < now:
            self.data.pop(key, None)
            self.misses += 1
            return None
        self.data.move_to_end(key)
        self.hits += 1
        return item[1]

    def put(self, key, value, now=None):
        now = time.monotonic() if now is None else now
        self.data[key] = (now + self.ttl, value)
        self.data.move_to_end(key)
        while len(self.data) > self.max:
            self.data.popitem(last=False)''',
         '''from collections import OrderedDict

class TTLCache:
    def __init__(self, ttl_s=300, max_items=1000):
        self.ttl, self.max = ttl_s, max_items
        self.data = OrderedDict()                 # key -> (expires_at, value)
        self.hits = self.misses = 0

    def get(self, key, now=None):
        # TODO
        return None

    def put(self, key, value, now=None):
        # TODO
        pass'''),
    code('''checks04.check_exercise_4(TTLCache);'''),
    code('''_c = TTLCache(10, 2); _c.put("a", 1, now=0.0)
if _c.get("a", now=1.0) != 1:
    print("note: TTLCache is not finished, so the next cells use the reference version.")
    TTLCache = reference04.TTLCache

cache = TTLCache(ttl_s=300)
client = TestClient(build_app(desk, settings, request_model=request_model, check_key=check_api_key,
                              limiter=TokenBucket(600, 100), cache=cache, key_fn=api.cache_key))
questions = ["How do I report a power cut?", "How long does a refund take?"] * 10
rows = []
for q in questions:
    t0 = time.perf_counter()
    r = client.post("/v1/ask", json={"question": q}, headers=KEY).json()
    rows.append({"question": q, "cached": r["cached"], "ms": (time.perf_counter() - t0) * 1000})
df = pd.DataFrame(rows)
display(df.groupby("cached").ms.agg(["count", "median"]).round(1))
print(f"Hit rate {cache.hits / (cache.hits + cache.misses):.0%}: only {cache.misses} of {len(df)} requests reached the model.")'''),
    md("""
With a real model a miss takes seconds; a hit takes milliseconds and costs nothing. But a cache is
also the easiest place to leak data between users, as Part G shows.
"""),

    md("""
## Part F · Production basics (provided)

Look at `build_app` in `helpdesk/api.py`. It already has the boring parts every API needs:

| Feature | Why |
|---|---|
| A **request id** on every response (`x-request-id`) and in every log line | Trace one customer's complaint through all the logs |
| **Structured (JSON) logs** | Searchable by field, and no question text or personal data in them |
| `GET /healthz`, **liveness** | "Is the process alive?" The platform restarts it if not |
| `GET /readyz`, **readiness** | "Can it serve traffic now?" The load balancer stops sending traffic if not |
| `GET /metrics` | Request counts, errors, rejections, p50/p95 latency, cache hit rate |
| **503** with a friendly message when the model provider fails | Never show a stack trace to a customer |
"""),
    code('''import logging
logging.basicConfig(level=logging.WARNING, format="%(message)s", force=True)
logging.getLogger("helpdesk").setLevel(logging.INFO)        # show only HelpDesk's own log lines

class BrokenLLM:                                  # pretend the model provider is down
    provider, model = "broken", "none"
    def chat(self, *a, **k): raise TimeoutError("provider timed out")

broken_desk = api.default_desk(BrokenLLM())
c = TestClient(build_app(broken_desk, settings), raise_server_exceptions=False)
r = c.post("/v1/ask", json={"question": "How do I pay?"}, headers=KEY)
print(r.status_code, r.json(), "request id:", r.headers["x-request-id"])
print(c.get("/healthz").json(), c.get("/readyz").json())
print(client.get("/metrics").json())'''),

    md("""
## Part G · Break it: the cache key

The cache works, and finance wants a higher hit rate. A colleague notices that `api.cache_key`
includes the `account_id`, so "What is my balance?" is cached separately for each customer. Their
change: **cache on the question only**. Hit rate goes up. Watch what Ben sees:
"""),
    code('''def cache_key_v2(req):
    return req.question.strip().lower()           # "the question is the same, so the answer is the same"

client_v2 = TestClient(build_app(desk, settings, check_key=check_api_key, limiter=TokenBucket(600, 100),
                                 cache=TTLCache(300), key_fn=cache_key_v2))
asha = client_v2.post("/v1/ask", json={"question": "What is my balance?", "account_id": "PC-100231"}, headers=KEY).json()
ben = client_v2.post("/v1/ask", json={"question": "What is my balance?", "account_id": "PC-100268"}, headers=KEY).json()
print("Asha sees:", asha["answer"])
print("Ben sees: ", ben["answer"], "| cached:", ben["cached"])'''),
    md("""
Ben has just been shown **Asha's balance**. This is a real class of incident: caches keyed on the
URL or the question, serving one user's personal page to another.

### EXERCISE 5 · Fix the cache key

Write `cache_key_v3(req)`: the **normalised** question (strip spaces, lower case) so harmless
variations still hit the cache, **plus** the `account_id`, because the answer depends on it.
Then build a client with it in `make_client()`.
"""),
    code('''def cache_key_v3(req):
    return json.dumps([req.question.strip().lower(), req.account_id])

def make_client():
    return TestClient(build_app(desk, settings, check_key=check_api_key, limiter=TokenBucket(600, 100),
                                cache=TTLCache(300), key_fn=cache_key_v3))''',
         '''def cache_key_v3(req):
    # TODO: everything the answer depends on
    return None

make_client = None   # TODO: a function returning a TestClient that uses cache_key_v3'''),
    code('''checks04.check_exercise_5(make_client);'''),
    md("""
**What this teaches:**
- A cache key must contain **everything the answer depends on**: question, customer, prompt version, language…
- Personal answers are rarely worth caching. An alternative fix: never cache when `account_id` is set.
- Add this scenario to your tests: two customers, same question. It takes 5 lines and prevents a data breach.
"""),

    md("""
## Part H · Run a real server

`TestClient` skips the network. Now start a real server with **uvicorn** in the background and call
it over HTTP, exactly as the PowerCo app would. (In Colab this works inside the notebook's machine.
In Codespaces, run `uvicorn helpdesk.api:app --port 8000` in a terminal and open the forwarded port.)
"""),
    code('''import threading, requests, uvicorn

server = uvicorn.Server(uvicorn.Config(api.create_app(Settings(), desk=desk), port=8765, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(50):
    if server.started: break
    time.sleep(0.1)

r = requests.post("http://127.0.0.1:8765/v1/ask", headers={"X-API-Key": "dev-key-123"},
                  json={"question": "How long does a refund take?", "account_id": "PC-100231"}, timeout=60)
print(r.status_code, r.json())
print(requests.get("http://127.0.0.1:8765/readyz", timeout=5).json())
print("Interactive docs would be at http://127.0.0.1:8765/docs")
server.should_exit = True'''),
    code('''import json
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab04.json").write_text(json.dumps({"provider": llm.provider,
    "cache_hit_rate_demo": round(cache.hits / max(1, cache.hits + cache.misses), 3)}, indent=2))
print("Saved results/lab04.json")'''),
    md("""
### Reflect
1. Order matters: auth → validation → rate limit → cache → model. Why that order? What breaks if the cache comes first?
2. Should a cache hit spend a rate-limit token? Argue both sides.
3. `account_id` arrives in the request body here. Why is that unsafe in production, and where should it come from?

### Stretch tasks
- **Streaming:** add `POST /v1/ask/stream` that returns Server-Sent Events, so the app can show words as they arrive.
- **Shared state:** the bucket and the cache live in one process's memory. What happens with 10 copies
  of the API? Sketch the same thing with Redis (`INCR` with expiry; `SET key value EX 300`).
- **Per-client quotas:** give `ops-dashboard` 10× the rate of `web-app` via `Settings`.
- **Tests:** write `pytest` tests with `TestClient` for 401, 422, 429 and the two-customer cache case.

**Next:** Lab 05 · Ticket Agent: HelpDesk stops only answering and starts *doing* things, with tools.
"""),
]
