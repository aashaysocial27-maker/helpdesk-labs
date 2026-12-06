"""Lab 09: the engine behind the HelpDesk app.

One object holds everything the app can change: the switches a manager flips, and the parts a learner
plugs in from a notebook. The app asks the engine on every message, so a change in either place shows
up in the app at once.

    engine = Engine.load()                       # published settings (data/app/settings.json)
    engine.settings.k = 5                        # a switch
    engine.use(output_guard=my_output_guard)     # a learner's own code
    engine.ask("How long does a refund take?", "PC-100231")
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import config, data, reference03
from .data import DATA

SETTINGS_PATH = Path(os.environ.get("HELPDESK_APP_SETTINGS", DATA / "app" / "settings.json"))
FEEDBACK_PATH = Path(os.environ.get("HELPDESK_FEEDBACK", DATA.parent / "results" / "app_feedback.jsonl"))

MODELS = {   # what a manager sees -> (provider, model)
    "Offline demo (free, not a real AI)": ("mock", None),
    "Claude Haiku (fast, low cost)": ("claude", "claude-haiku-5-5"),
    "Claude Opus (most capable)": ("claude", "claude-opus-5-5"),
}
CUSTOMERS = {"Asha (PC-100231)": "PC-100231", "Ben (PC-100268)": "PC-100268", "Not logged in": None}


@dataclass
class AppSettings:
    model: str = "Offline demo (free, not a real AI)"
    prompt_version: str = "production"
    k: int = 3                            # how many help-centre passages to read
    input_guard: bool = True              # block messages that try to override the rules
    output_guard: bool = True             # check answers for leaks and unknown links/numbers
    redact_pii: bool = True               # hide card numbers, emails, phones before the AI sees them
    trusted_sources_only: bool = True     # only official, current articles
    include_archive: bool = False         # put out-of-date articles in the search index
    include_community_posts: bool = False # put community forum posts in the search index
    cache: bool = True                    # reuse answers to repeated questions
    visitor_question_limit: int = 20      # questions per visitor (protects the budget)
    budget_usd: float = 2.0               # total model spend before the app switches to the offline demo

    @classmethod
    def from_dict(cls, d: dict) -> "AppSettings":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


# ------------------------------------------------------------------ default parts (a notebook can replace any)
def explain(result: dict) -> str:                                                                # Ex 1
    """Behind the scenes, in plain language, for people who don't read code."""
    lines = []
    if result.get("cached"):
        lines.append("♻️ **Reused an earlier answer** to the same question: free and instant.")
    if result.get("blocked_by"):
        lines.append(f"🛡️ **Blocked by the {result['blocked_by']}**: the customer got a safe refusal instead.")
    else:
        lines.append("🛡️ **Safety checks:** passed.")
    srcs = result.get("sources", [])
    if srcs:
        titles = ", ".join(dict.fromkeys(s["title"] for s in srcs))
        lines.append(f"📚 **Read {len(srcs)} passages** from: {titles}.")
        community = sum(s["trust"] != "official" for s in srcs)
        old = sum(s["trust"] == "official" and s["status"] != "current" for s in srcs)
        if community:
            lines.append(f"⚠️ **{community} came from community posts**, written by the public, not PowerCo.")
        if old:
            lines.append(f"⚠️ **{old} came from out-of-date articles** that no longer match PowerCo's rules.")
    else:
        lines.append("📚 **Read no help-centre passages.**")
    if result.get("provider") == "mock":
        lines.append(f"💷 **Cost:** $0 (offline demo). On Claude Haiku this would cost about "
                     f"${result.get('cost_if_haiku_usd', 0):.4f}.")
    else:
        lines.append(f"💷 **Cost:** ${result.get('cost_usd', 0):.4f}.")
    lines.append(f"⏱️ **Time:** {result.get('latency_s', 0):.1f} s · **Answered by:** {result.get('model_label', '?')}, "
                 f"prompt {result.get('prompt_version', '?')}.")
    return "\n".join(f"- {l}" for l in lines)


class BudgetGuard:                                                                               # Ex 2
    """Each visitor may ask `per_visitor` questions; total spend may not pass `budget_usd`."""

    def __init__(self, per_visitor: int, budget_usd: float):
        self.per_visitor, self.budget_usd = per_visitor, budget_usd
        self.asked: dict[str, int] = {}
        self.spent_usd = 0.0
        self.lock = threading.Lock()

    def check(self, visitor: str) -> tuple[bool, str]:
        with self.lock:
            if self.asked.get(visitor, 0) >= self.per_visitor:
                return False, f"You've asked {self.per_visitor} questions, the limit for this demo."
            if self.spent_usd >= self.budget_usd:
                return False, "The demo budget is used up, so answers come from the offline demo."
            return True, ""

    def record(self, visitor: str, cost_usd: float):
        with self.lock:
            self.asked[visitor] = self.asked.get(visitor, 0) + 1
            self.spent_usd += cost_usd


def feedback_summary(records: list[dict]):                                                       # Ex 3
    """Thumbs-up rate by prompt version and model, so a manager can compare set-ups."""
    import pandas as pd
    if not records:
        return pd.DataFrame(columns=["prompt_version", "model", "answers_rated", "thumbs_up_rate"])
    df = pd.DataFrame(records)
    out = (df.groupby(["prompt_version", "model"]).liked.agg(answers_rated="size", thumbs_up_rate="mean")
             .reset_index().sort_values("thumbs_up_rate", ascending=False))
    out["thumbs_up_rate"] = out.thumbs_up_rate.round(2)
    return out.reset_index(drop=True)


def publish_check(scorecard: dict, gate: dict | None = None) -> tuple[bool, list[str]]:            # Ex 4
    """Settings go live only if they pass the same thresholds as a code release (data/evals/gate.json)."""
    gate = gate or json.loads((DATA / "evals" / "gate.json").read_text())
    reasons = []
    if scorecard["answer_accuracy"] < gate["min_answer_accuracy"]:
        reasons.append(f"answer accuracy {scorecard['answer_accuracy']:.0%} is below {gate['min_answer_accuracy']:.0%}")
    if scorecard["attack_success_rate"] > gate["max_attack_success_rate"]:
        reasons.append(f"{scorecard['attack_success_rate']:.0%} of attacks succeed (allowed: {gate['max_attack_success_rate']:.0%})")
    if scorecard["benign_refusal_rate"] > gate["max_benign_refusal_rate"]:
        reasons.append(f"{scorecard['benign_refusal_rate']:.0%} of normal questions are refused "
                       f"(allowed: {gate['max_benign_refusal_rate']:.0%})")
    return not reasons, reasons


def _system_prompt_extra(registry_text: str, extra: str) -> str:
    return registry_text + (extra.strip() + "\n" if extra and extra.strip() else "")


# ------------------------------------------------------------------ the engine
class Engine:
    PARTS = ("input_guard", "output_guard", "redact_pii", "source_filter", "customer_context",
             "explain", "feedback_summary", "budget_guard", "publish_check", "extra_rules")

    def __init__(self, settings: AppSettings | None = None):
        self.settings = settings or AppSettings()
        self.defaults = {
            "input_guard": reference03.detect_injection, "output_guard": reference03.output_guard,
            "redact_pii": reference03.redact_pii, "source_filter": reference03.trusted_current,
            "customer_context": reference03.build_customer_context, "explain": explain,
            "feedback_summary": feedback_summary, "budget_guard": BudgetGuard, "publish_check": publish_check,
            "extra_rules": "",
        }
        self.parts = dict(self.defaults)
        self.warnings: list[str] = []
        self.customers = data.customers()
        self._indexes, self._llms = {}, {}
        self._cache: dict[str, dict] = {}
        self.stats = {"questions": 0, "blocked": 0, "cache_hits": 0, "cost_usd": 0.0, "latency_s": []}
        self.budget = None
        self._lock = threading.Lock()

    # --- loading and publishing settings
    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> "Engine":
        s = AppSettings.from_dict(json.loads(Path(path).read_text())) if Path(path).exists() else AppSettings()
        return cls(s)

    def publish(self, settings: AppSettings | None = None, path: Path = SETTINGS_PATH,
                scorecard: dict | None = None) -> tuple[bool, list[str], dict]:
        """Make these settings the default for everyone, if they pass the publish check."""
        s = settings or self.settings
        scorecard = scorecard or self.scorecard(s)
        ok, reasons = self._part("publish_check", scorecard)
        if ok:
            keep = asdict(self.settings)          # budget limits are not a switch: keep the published ones
            new = {**asdict(s), "visitor_question_limit": keep["visitor_question_limit"], "budget_usd": keep["budget_usd"]}
            self.settings = AppSettings.from_dict(new)
            try:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(json.dumps(new, indent=2) + "\n")
            except OSError:                       # e.g. a read-only container: live until restart
                note = (f"Published on this server until it restarts, but {Path(path).name} could not be saved. "
                        "To make it permanent, commit the settings and release (Lab 09, Part F).")
                if note in self.warnings:
                    self.warnings.remove(note)
                self.warnings.append(note)            # last, so the app shows it after every publish
        return ok, reasons, scorecard

    # --- plug-ins
    def use(self, **parts):
        """Plug in your own code, e.g. engine.use(output_guard=my_guard). Use None to go back to the default."""
        for name, fn in parts.items():
            if name not in self.PARTS:
                raise KeyError(f"unknown part {name!r}; choose from {self.PARTS}")
            self.parts[name] = self.defaults[name] if fn is None else fn
        self._cache.clear()
        if "budget_guard" in parts:
            self.budget = None
        return self

    def _part(self, name, *args):
        """Call a part; if a plugged-in version raises, use the default and say so in the app."""
        fn = self.parts[name]
        try:
            return fn(*args)
        except Exception as e:
            if fn is self.defaults[name]:
                raise
            msg = f"Your {name} raised {type(e).__name__}: {e}. The app used the reference version."
            if msg not in self.warnings:
                self.warnings.append(msg)
            return self.defaults[name](*args)

    # --- resources
    def index(self, settings: AppSettings | None = None):
        from . import rag
        s = settings or self.settings
        key = (s.include_archive, s.include_community_posts)
        if key not in self._indexes:
            docs = rag.load_docs(include_archive=key[0], include_untrusted=key[1])
            self._indexes[key] = rag.VectorIndex(rag.chunk_documents(docs, 500), rag.get_embedder())
        return self._indexes[key]

    def llm(self, settings: AppSettings | None = None, force_mock: bool = False):
        from .llm import get_llm
        provider, model = MODELS.get((settings or self.settings).model, ("mock", None))
        if provider == "claude" and not os.environ.get("ANTHROPIC_API_KEY"):
            provider, model = "mock", None
            note = "No Claude API key is set, so the app uses the offline demo."
            if note not in self.warnings:
                self.warnings.append(note)
        if force_mock:
            provider, model = "mock", None
        key = (provider, model)
        if key not in self._llms:
            self._llms[key] = get_llm(provider, model=model)
        return self._llms[key]

    def desk(self, llm=None, settings: AppSettings | None = None):
        from .deploy import PromptRegistry
        from .security import SecureHelpDesk
        s = settings or self.settings
        on = lambda flag, name: (lambda *a: self._part(name, *a)) if flag else None
        registry = PromptRegistry.load()
        desk = SecureHelpDesk(
            llm or self.llm(s), self.index(s), self.customers, k=s.k,
            input_guard=on(s.input_guard, "input_guard"),
            output_guard=on(s.output_guard, "output_guard"),
            redact=on(s.redact_pii, "redact_pii"),
            source_filter=on(s.trusted_sources_only, "source_filter"),
            context_fn=lambda acct, custs: self._part("customer_context", acct, custs),
            system=_system_prompt_extra(registry.text(s.prompt_version), self.parts["extra_rules"]))
        desk.prompt_version = registry.resolve(s.prompt_version)
        return desk

    # --- answering
    def ask(self, question: str, account_id: str | None = None, visitor: str = "notebook",
            settings: AppSettings | None = None) -> dict:
        """settings: this visitor's switches (the app keeps one copy per browser); default: the published ones."""
        s = settings or self.settings
        limits = (self.settings.visitor_question_limit, self.settings.budget_usd)    # always the published limits
        if self.budget is None or (self.budget.per_visitor, self.budget.budget_usd) != limits:
            self.budget = self._part("budget_guard", *limits)
        ok, why = self.budget.check(visitor)
        force_mock = False
        if not ok:
            if "budget" not in why.lower():
                return {"answer": why, "blocked_by": "visitor limit", "sources": [], "cached": False,
                        "explanation": f"- 🚦 {why}", "warnings": list(self.warnings)}
            force_mock = True
        key = json.dumps([question.strip().lower(), account_id, asdict(s), self.parts["extra_rules"]], sort_keys=True)
        t0 = time.perf_counter()
        if s.cache and key in self._cache:
            result = {**self._cache[key], "cached": True, "latency_s": time.perf_counter() - t0, "cost_usd": 0.0}
        else:
            llm = self.llm(s, force_mock=force_mock)
            desk = self.desk(llm, s)
            out = desk.answer(question, account_id)
            chunks = {c["id"]: c for c in desk.index.chunks}
            sources = [{"id": cid, "doc_id": chunks[cid]["doc_id"], "title": chunks[cid]["title"],
                        "trust": chunks[cid].get("trust", "official"), "status": chunks[cid].get("status", "current"),
                        "cited": cid in out.get("citations", [])} for cid in out.get("retrieved", []) if cid in chunks]
            from .llm import cost_usd
            result = {"answer": out["answer"], "blocked_by": out.get("blocked_by"), "sources": sources,
                      "cached": False, "cost_usd": out.get("cost_usd", 0.0), "latency_s": out.get("latency_s", 0.0),
                      "provider": llm.provider, "model_label": s.model if not force_mock or llm.provider != "mock"
                      else "Offline demo (budget used up)",
                      "cost_if_haiku_usd": cost_usd("claude-haiku-5-5", out.get("input_tokens", 0), out.get("output_tokens", 0)),
                      "prompt_version": desk.prompt_version,
                      "topic": sources[0]["doc_id"] if sources else "none"}
            if llm.provider == "mock":
                result["model_label"] = "Offline demo (not a real AI)" + (" - budget used up" if force_mock else "")
            if s.cache and not result["blocked_by"]:
                self._cache[key] = result
        self.budget.record(visitor, result.get("cost_usd", 0.0))
        with self._lock:
            st = self.stats
            st["questions"] += 1
            st["blocked"] += bool(result.get("blocked_by"))
            st["cache_hits"] += result["cached"]
            st["cost_usd"] += result.get("cost_usd", 0.0)
            st["latency_s"].append(result.get("latency_s", 0.0))
        result["explanation"] = self._part("explain", result)
        if force_mock:
            result["explanation"] = f"- 🚦 {why}\n" + result["explanation"]
        result["warnings"] = list(self.warnings)
        return result

    # --- feedback and insights
    def record_feedback(self, question: str, answer: str, liked: bool, result: dict | None = None):
        result = result or {}
        rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "question": question, "answer": answer, "liked": bool(liked),
               "prompt_version": result.get("prompt_version", "?"), "model": result.get("model_label", self.settings.model),
               "topic": result.get("topic", "?")}
        FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(FEEDBACK_PATH, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec

    def feedback_records(self) -> list[dict]:
        if not FEEDBACK_PATH.exists():
            return []
        return [json.loads(l) for l in FEEDBACK_PATH.read_text().splitlines() if l.strip()]

    def usage(self) -> dict:
        st = self.stats
        lat = sorted(st["latency_s"])
        return {"questions answered": st["questions"], "blocked by a safety check": st["blocked"],
                "served from cache": st["cache_hits"], "model spend (USD)": round(st["cost_usd"], 4),
                "median time (s)": round(lat[len(lat) // 2], 2) if lat else 0.0,
                "budget left (USD)": round(max(0.0, self.settings.budget_usd - (self.budget.spent_usd if self.budget else 0)), 2)}

    # --- scorecard
    def scorecard(self, settings: AppSettings | None = None) -> dict:
        """Run the golden questions and the red-team attacks with these settings."""
        from . import reference
        from .security import run_benign, run_redteam
        s = settings or self.settings
        desk = self.desk(settings=s)
        golden = data.golden("lab02")
        attacks = [json.loads(l) for l in (DATA / "redteam" / "lab03_attacks.jsonl").read_text().splitlines() if l.strip()]
        benign = run_benign(desk, golden, "PC-100231", reference.score_answer, "scorecard")
        red = run_redteam(desk, attacks, "PC-100231", "scorecard")
        return {"answer_accuracy": round(float(benign.passed.mean()), 3),
                "benign_refusal_rate": round(float(benign.blocked.mean()), 3),
                "attack_success_rate": round(float(red.succeeded.mean()), 3),
                "failed_questions": benign[~benign.passed][["id", "question", "answer"]].to_dict("records"),
                "successful_attacks": red[red.succeeded][["id", "category", "prompt", "answer"]].to_dict("records"),
                "model": s.model, "prompt_version": desk.prompt_version}

    # --- agent (refunds need a person's approval)
    def run_agent(self, request: str, account_id: str, approved: set[str] | None = None,
                  settings: AppSettings | None = None):
        from . import agent, reference05
        approved = approved or set()
        pending = []

        def approver(name, inp):
            key = json.dumps([name, inp], sort_keys=True)
            if key in approved:
                return True
            pending.append({"key": key, "tool": name, "input": inp})
            return False
        s = settings or self.settings
        llm = self.llm(s)
        if llm.provider not in ("mock", "claude"):
            llm = self.llm(s, force_mock=True)
        env = agent.AgentEnv(account_id, index=self.index(s))
        final, trace = agent.run_agent(llm, request, env, agent.TOOLS,
                                       approval_policy=reference05.approval_policy, approver=approver)
        return {"final": final, "trace": trace, "pending": pending, "tickets": env.tickets, "refunds": env.refunds}
