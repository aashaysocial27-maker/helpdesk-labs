"""Lab 08: shipping HelpDesk safely.

Prompt registry with aliases, stable canary bucketing, canary analysis, SLO burn-rate alerts, and a
Dockerfile linter.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re

from .data import DATA

REGISTRY = DATA / "prompts" / "registry.json"


# ------------------------------------------------------------------ prompt registry
class PromptRegistry:
    """Versions never change once written. Aliases ('production', 'canary') point at versions, and
    moving an alias is how you release or roll back: no code change, no redeploy."""

    def __init__(self, data: dict):
        self.data = copy.deepcopy(data)

    @classmethod
    def load(cls, path=REGISTRY) -> "PromptRegistry":
        return cls(json.loads(open(path).read()))

    @property
    def aliases(self) -> dict:
        return self.data["aliases"]

    @property
    def history(self) -> dict:
        return self.data.setdefault("history", {})

    def resolve(self, name: str) -> str:
        version = self.aliases.get(name, name)
        if version not in self.data["versions"]:
            raise KeyError(f"no prompt version or alias called {name!r}")
        return version

    def text(self, name: str) -> str:
        from .security import system_prompt
        extra = self.data["versions"][self.resolve(name)]["extra_rules"]
        return system_prompt() + "".join(r + "\n" for r in extra)

    def promote(self, alias: str, version: str):
        if version not in self.data["versions"]:
            raise KeyError(version)
        self.aliases[alias] = version
        self.history.setdefault(alias, []).append(version)

    def rollback(self, alias: str) -> str:                                                     # Ex 5
        """Point the alias back at the version it had before, and return that version."""
        past = self.history.get(alias, [])
        if len(past) < 2:
            raise ValueError(f"nothing to roll back to for {alias!r}")
        past.pop()
        self.aliases[alias] = past[-1]
        return past[-1]


# ------------------------------------------------------------------ canary bucketing
def bucket(user_id: str, salt: str) -> int:
    """0-9999, the same every time for the same user and salt (unlike Python's hash())."""
    return int(hashlib.sha256(f"{salt}:{user_id}".encode()).hexdigest()[:8], 16) % 10_000


def in_canary(user_id: str, percent: float, salt: str = "v13") -> bool:                       # Ex 2
    return bucket(user_id, salt) < percent * 100


# ------------------------------------------------------------------ canary analysis
def load_canary():
    import pandas as pd
    return pd.read_csv(DATA / "deploy" / "canary_SIMULATED.csv")


def version_metrics(df) -> "pd.DataFrame":
    return df.groupby("version").agg(requests=("error", "size"), error_rate=("error", "mean"),
                                     quality=("judge_pass", "mean"), p95_latency_s=("latency_s", lambda s: s.quantile(0.95))).round(3)


def canary_verdict(df, base: str = "v12", cand: str = "v13", *, max_error_increase=0.01,             # Ex 3
                   max_latency_ratio=1.2, max_quality_drop=0.03, max_category_drop=0.10, min_samples=20):
    b, c = df[df.version == base], df[df.version == cand]
    reasons = []
    if c.error.mean() > b.error.mean() + max_error_increase:
        reasons.append(f"error rate {c.error.mean():.1%} vs {b.error.mean():.1%}")
    if c.latency_s.quantile(0.95) > b.latency_s.quantile(0.95) * max_latency_ratio:
        reasons.append("p95 latency up more than 20%")
    if b.judge_pass.mean() - c.judge_pass.mean() > max_quality_drop:
        reasons.append(f"quality {c.judge_pass.mean():.0%} vs {b.judge_pass.mean():.0%}")
    for cat, group in c.groupby("category"):
        if len(group) < min_samples:
            continue
        drop = b[b.category == cat].judge_pass.mean() - group.judge_pass.mean()
        if drop > max_category_drop:
            reasons.append(f"{cat} quality down {drop:.0%}")
    return ("rollback" if reasons else "promote"), reasons


# ------------------------------------------------------------------ SLO burn-rate alerting
def load_incident():
    import pandas as pd
    return pd.read_csv(DATA / "deploy" / "incident_2026-12-03_SIMULATED.csv")


def burn_rates(timeline, slo: float = 0.995, long: int = 60, short: int = 5):
    """How fast the error budget (1 - slo) is being spent: 1 = exactly on budget for the month."""
    budget = 1 - slo
    out = timeline.copy()
    for name, w in (("burn_long", long), ("burn_short", short)):
        bad = out.bad.rolling(w, min_periods=1).sum()
        total = out.requests.rolling(w, min_periods=1).sum()
        out[name] = (bad / total / budget).round(2)
    return out


def first_page(timeline, slo: float = 0.995, threshold: float = 14.4, long: int = 60, short: int = 5):   # Ex 4
    """The first minute where BOTH windows burn faster than `threshold`, else None.
    14.4x for an hour spends 2% of a 30-day budget: worth waking someone."""
    b = burn_rates(timeline, slo, long, short)
    paging = b[(b.burn_long >= threshold) & (b.burn_short >= threshold)]
    return None if paging.empty else paging.minute.iloc[0]


# ------------------------------------------------------------------ Dockerfile linter
def lint_dockerfile(text: str) -> list[str]:
    """A few rules that catch the most common container mistakes. Returns the problems found."""
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
    joined = "\n".join(lines)
    problems = []
    froms = [l for l in lines if l.upper().startswith("FROM ")]
    if not froms:
        problems.append("no FROM line")
    for f in froms:
        image = f.split()[1]
        if ":" not in image or image.endswith(":latest"):
            problems.append(f"base image {image!r} is not pinned to a version (use e.g. python:3.12-slim)")
    if re.search(r"(?i)(ANTHROPIC_API_KEY|API_KEY|SECRET|PASSWORD|TOKEN)\s*=\s*\S", joined) or "sk-ant" in joined:
        problems.append("a secret is baked into the image (ENV/ARG); pass it at run time instead")
    users = [l for l in lines if l.upper().startswith("USER ")]
    if not users or users[-1].split()[1] in ("root", "0"):
        problems.append("the container runs as root (add a USER line)")
    copies = [i for i, l in enumerate(lines) if l.upper().startswith(("COPY ", "ADD "))]
    installs = [i for i, l in enumerate(lines) if l.upper().startswith("RUN ") and "pip install" in l]
    copy_all = [i for i in copies if re.match(r"(?i)(COPY|ADD)\s+\.\s", lines[i] + " ")]
    if installs and copy_all and min(copy_all) < min(installs):
        problems.append("'COPY . .' before 'pip install' reinstalls every dependency on every code change")
    cmd = [l for l in lines if l.upper().startswith("CMD ")]
    if not cmd:
        problems.append("no CMD")
    elif not cmd[-1][4:].strip().startswith("["):
        problems.append("CMD should use the exec form, CMD [\"uvicorn\", ...], so signals reach the server")
    elif "0.0.0.0" not in cmd[-1] and "uvicorn" in cmd[-1]:
        problems.append("uvicorn must listen on 0.0.0.0, or nothing outside the container can reach it")
    return problems
