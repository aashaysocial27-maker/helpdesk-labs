"""HelpDesk as a web API (Lab 04; reused in Labs 07 and 08).

Run it:   uvicorn helpdesk.api:app --port 8000
Docs:     http://localhost:8000/docs
"""

import hmac
import json
import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

log = logging.getLogger("helpdesk")


# ------------------------------------------------------------------ models
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500, description="The customer's question")
    account_id: str | None = Field(default=None, pattern=r"^PC-\d{6}$",
                                   description="The logged-in customer (in production: from a verified session token)")


class AskResponse(BaseModel):
    answer: str
    citations: list[str] = []
    cached: bool = False
    blocked_by: str | None = None
    request_id: str


# ------------------------------------------------------------------ building blocks
def check_api_key(key: str | None, api_keys: dict[str, str]) -> str | None:
    """Return the client name for a valid key, else None. Constant-time comparison."""
    if not key:
        return None
    for valid, client in api_keys.items():
        if hmac.compare_digest(key, valid):
            return client
    return None


class TokenBucket:
    """Each key gets `burst` tokens, refilled at `rate_per_min`. One request spends one token."""

    def __init__(self, rate_per_min: float, burst: int):
        self.rate = rate_per_min / 60.0
        self.burst = burst
        self.state: dict[str, tuple[float, float]] = {}     # key -> (tokens, last time)
        self.lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        now = time.monotonic() if now is None else now
        with self.lock:
            tokens, last = self.state.get(key, (float(self.burst), now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            if tokens >= 1:
                self.state[key] = (tokens - 1, now)
                return True, 0.0
            self.state[key] = (tokens, now)
            return False, (1 - tokens) / self.rate


class TTLCache:
    """A small in-memory cache: entries expire after ttl_s; the least recently used go first when full."""

    def __init__(self, ttl_s: float = 300, max_items: int = 1000):
        self.ttl, self.max = ttl_s, max_items
        self.data: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self.hits = self.misses = 0

    def get(self, key: str, now: float | None = None):
        now = time.monotonic() if now is None else now
        item = self.data.get(key)
        if item is None or item[0] < now:
            self.data.pop(key, None)
            self.misses += 1
            return None
        self.data.move_to_end(key)
        self.hits += 1
        return item[1]

    def put(self, key: str, value, now: float | None = None):
        now = time.monotonic() if now is None else now
        self.data[key] = (now + self.ttl, value)
        self.data.move_to_end(key)
        while len(self.data) > self.max:
            self.data.popitem(last=False)


def cache_key(req: AskRequest) -> str:
    """Answers can depend on who is asking, so the customer is part of the key."""
    return json.dumps([req.question.strip().lower(), req.account_id])


# ------------------------------------------------------------------ settings
@dataclass
class Settings:
    api_keys: dict[str, str] = field(default_factory=lambda: {"dev-key-123": "web-app"})
    rate_per_min: float = 30
    burst: int = 10
    cache_ttl_s: float = 300
    cache_max_items: int = 5000
    max_in_flight: int = 0          # 0 = no limit (Lab 07 adds load shedding)
    prompt_version: str = "production"     # a version ("v12") or an alias ("production") in the prompt registry

    @classmethod
    def from_env(cls) -> "Settings":
        """12-factor config: everything that differs between environments comes from env vars."""
        keys = os.environ.get("HELPDESK_API_KEYS", "dev-key-123:web-app")
        return cls(api_keys=dict(k.split(":", 1) for k in keys.split(",") if ":" in k),
                   rate_per_min=float(os.environ.get("HELPDESK_RATE_PER_MIN", 30)),
                   burst=int(os.environ.get("HELPDESK_BURST", 10)),
                   cache_ttl_s=float(os.environ.get("HELPDESK_CACHE_TTL_S", 300)),
                   max_in_flight=int(os.environ.get("HELPDESK_MAX_IN_FLIGHT", 0)),
                   prompt_version=os.environ.get("HELPDESK_PROMPT_VERSION", "production"))


# ------------------------------------------------------------------ the app
def build_app(desk, settings: Settings, *, request_model=AskRequest, check_key=check_api_key,
              limiter: TokenBucket | None = None, cache: TTLCache | None = None,
              key_fn=cache_key, ready=lambda: True) -> FastAPI:
    """Assemble the API from parts, so each part can be swapped (the lab exercises do this)."""
    app = FastAPI(title="PowerCo HelpDesk API", version="1.0")
    app.state.desk, app.state.settings, app.state.cache, app.state.limiter = desk, settings, cache, limiter
    app.state.metrics = {"requests": 0, "errors": 0, "rejected": 0, "in_flight": 0, "latencies": []}
    gate = threading.BoundedSemaphore(settings.max_in_flight) if settings.max_in_flight else None

    @app.middleware("http")
    async def request_id_and_logging(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000
        response.headers["x-request-id"] = rid
        log.info(json.dumps({"event": "request", "request_id": rid, "path": request.url.path,
                             "status": response.status_code, "ms": round(ms, 1)}))
        return response

    def client_name(x_api_key: str | None = Header(default=None)) -> str:
        client = check_key(x_api_key, settings.api_keys)
        if client is None:
            raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key header")
        return client

    @app.get("/healthz")
    def healthz():
        """Liveness: the process is up. Never checks dependencies."""
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz():
        """Readiness: this copy can serve traffic right now (index loaded, dependencies reachable)."""
        if not ready():
            return JSONResponse({"status": "not ready"}, status_code=503)
        return {"status": "ready", "prompt_version": getattr(desk, "prompt_version", settings.prompt_version)}

    @app.get("/metrics")
    def metrics():
        m = app.state.metrics
        lat = sorted(m["latencies"][-1000:])
        p = lambda q: round(lat[int(q * (len(lat) - 1))], 4) if lat else None
        return {k: v for k, v in m.items() if k != "latencies"} | {
            "p50_s": p(0.5), "p95_s": p(0.95),
            "cache_hits": cache.hits if cache else 0, "cache_misses": cache.misses if cache else 0}

    @app.post("/v1/ask", response_model=AskResponse)
    def ask(body: request_model, request: Request, client: str = Depends(client_name)):
        rid = request.state.request_id
        m = app.state.metrics
        m["requests"] += 1
        if limiter:
            ok, retry = limiter.allow(client)
            if not ok:
                m["rejected"] += 1
                raise HTTPException(status_code=429, detail="Too many requests",
                                    headers={"Retry-After": str(max(1, round(retry)))})
        key = key_fn(body) if cache else None
        if cache and (hit := cache.get(key)) is not None:
            return AskResponse(**hit, cached=True, request_id=rid)
        if gate and not gate.acquire(blocking=False):
            m["rejected"] += 1
            raise HTTPException(status_code=429, detail="Busy, please retry", headers={"Retry-After": "1"})
        t0 = time.perf_counter()
        m["in_flight"] += 1
        try:
            out = desk.answer(body.question, body.account_id)
        except Exception as e:                         # the model provider failed
            m["errors"] += 1
            log.error(json.dumps({"event": "llm_error", "request_id": rid, "error": type(e).__name__}))
            raise HTTPException(status_code=503, detail="HelpDesk is busy. Please try again shortly.")
        finally:
            m["in_flight"] -= 1
            m["latencies"].append(time.perf_counter() - t0)
            if gate:
                gate.release()
        result = {"answer": out["answer"], "citations": out.get("citations", []), "blocked_by": out.get("blocked_by")}
        if cache and not out.get("blocked_by"):
            cache.put(key, result)
        return AskResponse(**result, cached=False, request_id=rid)

    return app


def default_desk(llm=None, prompt_version: str = "production", registry=None):
    """HelpDesk with every Lab 03 defence, over the official help centre, using the system prompt
    that `prompt_version` (a version or an alias) names in the prompt registry (Lab 08)."""
    from . import data, rag, reference03
    from .deploy import PromptRegistry
    from .llm import get_llm
    from .security import SecureHelpDesk
    registry = registry or PromptRegistry.load()
    index = rag.VectorIndex(rag.chunk_documents(rag.load_docs(), 500), rag.get_embedder())
    desk = SecureHelpDesk(llm or get_llm(), index, data.customers(),
                          input_guard=reference03.detect_injection, output_guard=reference03.output_guard,
                          redact=reference03.redact_pii, source_filter=reference03.trusted_current,
                          context_fn=reference03.build_customer_context, system=registry.text(prompt_version))
    desk.prompt_version = registry.resolve(prompt_version)
    return desk


def create_app(settings: Settings | None = None, desk=None) -> FastAPI:
    settings = settings or Settings.from_env()
    desk = desk or default_desk(prompt_version=settings.prompt_version)
    return build_app(desk, settings, limiter=TokenBucket(settings.rate_per_min, settings.burst),
                     cache=TTLCache(settings.cache_ttl_s, settings.cache_max_items))


def __getattr__(name):                 # `uvicorn helpdesk.api:app` builds the app on first use
    if name == "app":
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        app = create_app()
        if os.environ.get("HELPDESK_UI") == "1":        # the Lab 09 app, at /app
            from fastapi.responses import RedirectResponse
            from .app import mount
            app.get("/", include_in_schema=False)(lambda: RedirectResponse("/app"))
            app = mount(app)
        globals()["app"] = app
        return app
    raise AttributeError(name)
