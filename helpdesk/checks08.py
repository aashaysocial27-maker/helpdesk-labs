"""Automatic checks for the Lab 08 exercises."""
from __future__ import annotations

from . import deploy as D
from . import reference08 as ref
from .checks import TODO, _report
from .checks02 import use  # noqa: F401

BAD_DOCKERFILE = """FROM python
ENV ANTHROPIC_API_KEY=sk-ant-REPLACE-ME
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD uvicorn helpdesk.api:app --port 8000
"""


def check_exercise_1(dockerfile: str) -> bool:
    if not dockerfile or dockerfile.strip() == BAD_DOCKERFILE.strip():
        print(TODO); return False
    problems = D.lint_dockerfile(dockerfile)
    results = [(not problems, "the linter finds no problems" + ("" if not problems else f": {problems}"))]
    results += [
        ("helpdesk.api:app" in dockerfile, "it starts the HelpDesk API (helpdesk.api:app)"),
        ("requirements.txt" in dockerfile, "it installs requirements.txt"),
        ("ANTHROPIC_API_KEY" not in dockerfile.replace("# ", ""), "the API key is not mentioned at all: it arrives at run time"),
    ]
    return _report(results, "pinned base, deps before code, a USER line, exec-form CMD on 0.0.0.0.")


def check_exercise_2(in_canary) -> bool:
    if in_canary("PC-100231", 5) is None:
        print(TODO); return False
    users = [f"PC-{100000 + i:06d}" for i in range(20000)]
    at5 = {u for u in users if in_canary(u, 5)}
    at20 = {u for u in users if in_canary(u, 20)}
    other_salt = {u for u in users if in_canary(u, 5, salt="v14")}
    results = [
        (all(in_canary(u, 5) == (u in at5) for u in users[:200]), "the same user always gets the same answer"),
        (0.04 <= len(at5) / len(users) <= 0.06, f"about 5% of users are in a 5% canary ({len(at5) / len(users):.1%})"),
        (at5 <= at20, "growing the canary from 5% to 20% keeps everyone already in it"),
        (len(at5 & other_salt) < len(at5) * 0.2, "a different salt (the next release) picks different users"),
        (not any(in_canary(u, 0) for u in users[:500]) and all(in_canary(u, 100) for u in users[:500]), "0% is nobody; 100% is everyone"),
    ]
    return _report(results, "bucket = int(sha256(f'{salt}:{user_id}').hexdigest()[:8], 16) % 10000; in if bucket < percent * 100.")


def check_exercise_3(canary_verdict) -> bool:
    df = D.load_canary()
    out = canary_verdict(df, "v12", "v13")
    if out is None:
        print(TODO); return False
    results = [(out[0] == "rollback" and any("refund" in r for r in out[1]), f"v13 is rolled back, naming refunds: {out}")]
    same = df.assign(version=df.version.where(df.index % 10 != 0, "v12b"))
    same = same[same.version.isin(["v12", "v12b"])]
    o2 = canary_verdict(same, "v12", "v12b")
    results.append((o2[0] == "promote", f"a canary identical to production is promoted: {o2}"))
    slow = same.assign(latency_s=same.latency_s.where(same.version != "v12b", same.latency_s * 1.5))
    o3 = canary_verdict(slow, "v12", "v12b")
    results.append((o3[0] == "rollback" and any("latency" in r for r in o3[1]), f"a 50% slower canary is rolled back: {o3}"))
    err = same.assign(error=same.error | ((same.version == "v12b") & (same.index % 20 == 0)))
    o4 = canary_verdict(err, "v12", "v12b")
    results.append((o4[0] == "rollback" and any("error" in r for r in o4[1]), f"a canary with 5 points more errors is rolled back: {o4}"))
    return _report(results, "compare error rate, p95 latency, overall quality, and quality per category (with >= 20 samples).")


def check_exercise_4(first_page) -> bool:
    t = D.load_incident()
    got = first_page(t)
    want = ref.first_page(t)
    if got is None:
        print(TODO); return False
    quiet = t.assign(bad=(t.requests * 0.003).round().astype(int))
    blip = quiet.copy()
    blip.loc[blip.minute.between("13:00", "13:03"), "bad"] = blip.requests       # 4 minutes of total failure
    results = [
        (got == want, f"pages at {got} on 3 December (expected {want})"),
        (first_page(quiet) is None, "a quiet day never pages"),
        (first_page(blip) is None, "a 4-minute blip doesn't page: the 1-hour window absorbs it"),
    ]
    return _report(results, "burn = (bad / requests over the window) / (1 - slo); page when BOTH windows >= 14.4.")


def check_exercise_5(rollback) -> bool:
    reg = D.PromptRegistry.load()
    reg.promote("production", "v13")
    out = rollback(reg, "production")
    if out is None:
        print(TODO); return False
    results = [
        (out == "v12" and reg.resolve("production") == "v12", f"production goes back to v12 (got {out!r})"),
        (reg.history["production"][-1] == "v12", "history now ends with v12, so a second rollback goes further back"),
        (rollback(reg, "production") == "v11", "a second rollback goes to v11"),
    ]
    try:
        rollback(D.PromptRegistry({"versions": {"v1": {"extra_rules": []}}, "aliases": {"x": "v1"},
                                   "history": {"x": ["v1"]}}), "x")
        results.append((False, "rolling back with no earlier version raises an error"))
    except Exception:
        results.append((True, "rolling back with no earlier version raises an error"))
    return _report(results, "history[alias] lists every version the alias pointed at; drop the last, point at the new last.")
