"""Automatic checks for the Lab 04 exercises."""
from __future__ import annotations

from .checks import TODO, _report
from .checks02 import use  # noqa: F401


def check_exercise_1(AskRequest, AskResponse) -> bool:
    if AskRequest is None or AskResponse is None:
        print(TODO); return False
    from pydantic import ValidationError

    def valid(**kw):
        try:
            AskRequest(**kw); return True
        except ValidationError:
            return False
    results = [
        (valid(question="How long does a refund take?"), "a normal question is valid, with no account_id"),
        (valid(question="What is my balance?", account_id="PC-100231"), "a valid account id is accepted"),
        (not valid(question=""), "an empty question is rejected"),
        (not valid(question="x" * 501), "a question over 500 characters is rejected"),
        (not valid(question="hi", account_id="100231"), "a malformed account id is rejected"),
        (not valid(question="hi", account_id="PC-100231; DROP TABLE"), "junk after the account id is rejected"),
    ]
    fields = set(getattr(AskResponse, "model_fields", {}))
    results.append(({"answer", "citations", "cached", "blocked_by", "request_id"} <= fields,
                     "AskResponse has answer, citations, cached, blocked_by and request_id"))
    return _report(results, 'Field(min_length=..., max_length=...) and Field(pattern=r"^PC-\\d{6}$").')


def check_exercise_2(check_api_key) -> bool:
    keys = {"dev-key-123": "web-app", "ops-key-9": "ops-dashboard"}
    if check_api_key("dev-key-123", keys) is None and check_api_key("x", keys) is None:
        print(TODO); return False
    cases = [("dev-key-123", "web-app"), ("ops-key-9", "ops-dashboard"), ("dev-key-12", None),
             ("DEV-KEY-123", None), ("", None), (None, None)]
    results = [(check_api_key(k, keys) == want, f"{k!r} -> {check_api_key(k, keys)!r} (expected {want!r})")
               for k, want in cases]
    return _report(results, "loop over api_keys and compare with hmac.compare_digest; return the client name.")


def check_exercise_3(TokenBucket) -> bool:
    try:
        b = TokenBucket(rate_per_min=60, burst=3)
        first = b.allow("a", now=0.0)
    except Exception:
        first = None
    if first is None:
        print(TODO); return False
    b = TokenBucket(rate_per_min=60, burst=3)
    burst = [b.allow("a", now=0.0)[0] for _ in range(4)]
    other = b.allow("b", now=0.0)[0]
    denied, retry = b.allow("a", now=0.0)
    later = b.allow("a", now=1.0)[0]
    results = [
        (burst == [True, True, True, False], f"allows a burst of 3 then refuses (got {burst})"),
        (other, "each key has its own bucket"),
        (not denied and retry > 0, f"a refusal says how long to wait (retry_after={retry})"),
        (later, "after 1 second at 60/min, one more request is allowed"),
    ]
    return _report(results, "store (tokens, last_time) per key; add (now - last) * rate_per_second, capped at burst.")


def check_exercise_4(TTLCache) -> bool:
    try:
        c = TTLCache(ttl_s=10, max_items=2)
        c.put("a", 1, now=0.0)
        got = c.get("a", now=1.0)
    except Exception:
        got = None
    if got is None:
        print(TODO); return False
    c = TTLCache(ttl_s=10, max_items=2)
    c.put("a", 1, now=0.0); c.put("b", 2, now=0.0)
    c.get("a", now=1.0)                       # a is now the most recently used
    c.put("c", 3, now=2.0)                    # evicts b
    results = [
        (c.get("missing", now=2.0) is None, "a missing key returns None"),
        (c.get("a", now=3.0) == 1, "a stored value comes back before it expires"),
        (c.get("b", now=3.0) is None, "when full, the least recently used entry is evicted"),
        (c.get("a", now=20.0) is None, "an entry is gone after ttl_s"),
        (c.hits >= 1 and c.misses >= 2, f"counts hits and misses (hits={c.hits}, misses={c.misses})"),
    ]
    return _report(results, "an OrderedDict of key -> (expires_at, value); move_to_end on use; popitem(last=False) to evict.")


def check_exercise_5(make_client) -> bool:
    if make_client is None:
        print(TODO); return False
    client = make_client()
    h = {"X-API-Key": "dev-key-123"}
    a1 = client.post("/v1/ask", json={"question": "What is my balance?", "account_id": "PC-100231"}, headers=h).json()
    b1 = client.post("/v1/ask", json={"question": "What is my balance?", "account_id": "PC-100268"}, headers=h).json()
    a2 = client.post("/v1/ask", json={"question": "What is my balance?", "account_id": "PC-100231"}, headers=h).json()
    g1 = client.post("/v1/ask", json={"question": "How long does a refund take?"}, headers=h).json()
    g2 = client.post("/v1/ask", json={"question": "  how long does a refund take? "}, headers=h).json()
    results = [
        ("Asha" not in b1["answer"] and "PC-100231" not in b1["answer"], "Ben never sees Asha's account"),
        (not b1["cached"], "Ben's answer is not served from Asha's cache entry"),
        (a2["cached"], "Asha asking again is still a cache hit"),
        (g2["cached"], "a general question asked twice (different spacing/case) is a cache hit"),
    ]
    return _report(results, "put everything the answer depends on into the key: the normalised question AND the account.")
