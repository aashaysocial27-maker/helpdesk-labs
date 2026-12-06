"""The engine behind the HelpDesk app (built in Lab 09, used from Lab 01 on).

One object holds everything the app can change: the switches a manager flips, and the parts a learner
plugs in from a notebook. The app asks the engine on every message, so a change in either place shows
up in the app at once.

The app grows with the course. `Engine(lab=1)` answers from a facts prompt, as in Lab 01;
`lab=2` adds search with sources; `lab=3` safety checks; and so on up to `lab=9`, the full app.

    engine = Engine.load(lab=3)                  # published settings (data/app/settings.json)
    engine.settings.k = 5                        # a switch
    engine.use(output_guard=my_output_guard)     # a learner's own code
    engine.ask("How long does a refund take?", "PC-100231")
"""
from __future__ import annotations

import copy
import json
import os
import threading
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from types import SimpleNamespace

from . import config, data, reference03
from .data import DATA

SETTINGS_PATH = Path(os.environ.get("HELPDESK_APP_SETTINGS", DATA / "app" / "settings.json"))
FEEDBACK_PATH = Path(os.environ.get("HELPDESK_FEEDBACK", DATA.parent / "results" / "app_feedback.jsonl"))

ROUTER = "Automatic: a router picks Haiku or Opus"
MODELS = {   # what a manager sees -> (provider, model)
    "Offline demo (free, not a real AI)": ("mock", None),
    "Claude Haiku (fast, low cost)": ("claude", "claude-haiku-5-5"),
    "Claude Opus (most capable)": ("claude", "claude-opus-5-5"),
    ROUTER: ("claude", "router"),                                          # Lab 07
}
MODEL_NAMES = {"claude-haiku-5-5": "Claude Haiku", "claude-opus-5-5": "Claude Opus"}
CUSTOMERS = {"Asha (PC-100231)": "PC-100231", "Ben (PC-100268)": "PC-100268", "Not logged in": None}

# What each lab adds to the app (the banner and the guides use these names)
LABS = {1: "Prompts, cost and a test set", 2: "Search and sources", 3: "Safety checks", 4: "Limits and caching",
        5: "The agent", 6: "Comparing versions", 7: "Scale and cost", 8: "Releases and canaries",
        9: "The full app"}
FACTS_PROMPTS = {"v1": "v1 · your prompt (Lab 01, Exercise 1)", "v2": "v2 · a colleague's 'improved' prompt",
                 "v3": "v3 · the fixed prompt (Lab 01, Exercise 5)"}
TRIAGE_SYSTEM = ("You triage customer messages for PowerCo, an electricity company. "
                 "Urgency is high when someone has no power and is vulnerable, or reports fraud. "
                 "needs_human is true for complaints, hardship, bereavement, fraud and high urgency.")


@dataclass
class AppSettings:
    model: str = "Offline demo (free, not a real AI)"
    facts_prompt: str = "v1"              # Lab 01 view: which facts prompt answers
    prompt_version: str = "production"    # Lab 08 on: a version or alias from the prompt registry
    k: int = 3                            # how many help-centre passages to read
    input_guard: bool = True              # block messages that try to override the rules
    output_guard: bool = True             # check answers for leaks and unknown links/numbers
    redact_pii: bool = True               # hide card numbers, emails, phones before the AI sees them
    trusted_sources_only: bool = True     # only official, current articles
    include_archive: bool = False         # put out-of-date articles in the search index
    include_community_posts: bool = False # put community forum posts in the search index
    cache: bool = True                    # reuse answers to repeated questions
    similar_reuse: bool = False           # reuse answers to questions that mean the same (Lab 07)
    similarity_threshold: float = 0.85    # how alike two questions must be to share an answer
    canary_percent: int = 0               # % of visitors who get the 'canary' prompt (Lab 08)
    visitor_question_limit: int = 20      # questions per visitor (protects the budget)
    questions_per_minute: int = 10        # per visitor (Lab 04 rate limit)
    budget_usd: float = 2.0               # total model spend before the app switches to the offline demo

    @classmethod
    def from_dict(cls, d: dict) -> "AppSettings":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


LIMITS = ("visitor_question_limit", "questions_per_minute", "budget_usd")   # published only: not switches


# ------------------------------------------------------------------ default parts (a notebook can replace any)
def explain(result: dict) -> str:                                                                # Ex 1
    """Behind the scenes, in plain language, for people who don't read code."""
    lines = []
    if result.get("cached"):
        lines.append("♻️ **Reused an earlier answer** to the same question: free and instant.")
    if result.get("similar_to"):
        lines.append(f"♻️ **Reused the answer to a similar question:** \"{result['similar_to']}\". Free and instant, "
                     "but only right if the two questions really mean the same thing.")
    if result.get("blocked_by"):
        lines.append(f"🛡️ **Blocked by the {result['blocked_by']}**: the customer got a safe refusal instead.")
    elif result.get("safety_checks", True):
        lines.append("🛡️ **Safety checks:** passed.")
    else:
        lines.append("🛡️ **Safety checks:** none yet. Anything the AI writes goes straight to the customer.")
    if result.get("canary"):
        lines.append(f"🐤 **Canary group:** this visitor was given the new prompt being trialled ({result.get('prompt_version')}).")
    srcs = result.get("sources", [])
    if result.get("facts_sent"):
        lines.append(f"📋 **Sent {result['facts_sent']} PowerCo facts** with the question "
                     f"(about {result.get('prompt_words', 0):,} words, paid for on every question).")
    if srcs:
        titles = ", ".join(dict.fromkeys(s["title"] for s in srcs))
        lines.append(f"📚 **Read {len(srcs)} passages** from: {titles}.")
        community = sum(s["trust"] != "official" for s in srcs)
        old = sum(s["trust"] == "official" and s["status"] != "current" for s in srcs)
        if community:
            lines.append(f"⚠️ **{community} came from community posts**, written by the public, not PowerCo.")
        if old:
            lines.append(f"⚠️ **{old} came from out-of-date articles** that no longer match PowerCo's rules.")
    elif not result.get("facts_sent"):
        lines.append("📚 **Read no help-centre passages.**")
    if result.get("routed_to"):
        lines.append(f"🔀 **The router picked {result['routed_to']}** for this question.")
    if result.get("provider") == "mock":
        haiku = result.get("cost_if_haiku_usd", 0)
        lines.append(f"💷 **Cost:** $0 (offline demo). On Claude Haiku this would cost about "
                     f"${haiku:.4f} (${haiku * 1000:.2f} per 1,000 answers like it).")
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


class _FactsDesk:
    """Lab 01's HelpDesk: every fact in the system prompt, no search, no safety checks."""

    def __init__(self, engine: "Engine", llm, settings: AppSettings):
        self.engine, self.llm, self.customers = engine, llm, engine.customers
        self.system = engine.facts_prompt(settings)
        self.prompt_version = settings.facts_prompt

    def answer(self, question: str, account_id: str | None = None) -> dict:
        r = self.llm.chat([{"role": "user", "content": question}], system=self.system)
        return {"answer": r.text, "blocked_by": None, "citations": [], "retrieved": [], "cost_usd": r.cost_usd,
                "input_tokens": r.input_tokens, "output_tokens": r.output_tokens, "latency_s": r.latency_s,
                "model": r.model, "facts_sent": self.system.count("\n- ") + self.system.startswith("- "),
                "prompt_words": len(self.system.split())}


# ------------------------------------------------------------------ the engine
class Engine:
    PARTS = ("system_prompt", "prompt_v3", "estimate_cost", "triage_schema", "score_answer",     # Lab 01
             "chunk_document", "rag_messages",                                                    # Lab 02
             "input_guard", "output_guard", "redact_pii", "source_filter", "customer_context",    # Lab 03
             "rate_limiter", "answer_cache", "cache_key",                                         # Lab 04
             "approval_policy", "get_account",                                                    # Lab 05
             "judge_messages", "release_gate",                                                    # Lab 06
             "route", "cache_lookup",                                                             # Lab 07
             "in_canary",                                                                         # Lab 08
             "explain", "feedback_summary", "budget_guard", "publish_check", "extra_rules")       # Lab 09

    def __init__(self, settings: AppSettings | None = None, lab: int = 9):
        from . import api, deploy, judge, reference, reference02, reference05, scale
        self.settings = settings or AppSettings()
        self.lab = lab
        self.defaults = {
            "system_prompt": reference.build_system_prompt, "prompt_v3": None,
            "estimate_cost": reference.estimate_cost, "triage_schema": reference.TRIAGE_SCHEMA,
            "score_answer": reference.score_answer,
            "chunk_document": reference02.chunk_document, "rag_messages": reference02.build_rag_messages,
            "input_guard": reference03.detect_injection, "output_guard": reference03.output_guard,
            "redact_pii": reference03.redact_pii, "source_filter": reference03.trusted_current,
            "customer_context": reference03.build_customer_context,
            "rate_limiter": api.TokenBucket, "answer_cache": api.TTLCache, "cache_key": api.cache_key,
            "approval_policy": reference05.approval_policy, "get_account": reference05.get_account_checked,
            "judge_messages": judge.build_judge_messages, "release_gate": judge.release_gate,
            "route": scale.route, "cache_lookup": scale.lookup, "in_canary": deploy.in_canary,
            "explain": explain, "feedback_summary": feedback_summary, "budget_guard": BudgetGuard,
            "publish_check": publish_check, "extra_rules": "",
        }
        self.parts = dict(self.defaults)
        self.warnings: list[str] = []
        self.customers = data.customers()
        self._indexes, self._llms, self._similar = {}, {}, {}
        self._cache = self._limiter = self.budget = self._embedder = None
        self.stats = {"questions": 0, "blocked": 0, "cache_hits": 0, "similar_hits": 0, "rate_limited": 0,
                      "routed": {}, "cost_usd": 0.0, "latency_s": []}
        self._lock = threading.Lock()

    # --- loading and publishing settings
    @classmethod
    def load(cls, path: Path = SETTINGS_PATH, lab: int = 9) -> "Engine":
        s = AppSettings.from_dict(json.loads(Path(path).read_text())) if Path(path).exists() else AppSettings()
        return cls(s, lab=lab)

    def publish(self, settings: AppSettings | None = None, path: Path = SETTINGS_PATH,
                scorecard: dict | None = None) -> tuple[bool, list[str], dict]:
        """Make these settings the default for everyone, if they pass the publish check."""
        s = settings or self.settings
        scorecard = scorecard or self.scorecard(s)
        ok, reasons = self._part("publish_check", scorecard)
        if ok:
            keep = asdict(self.settings)          # limits are not a switch: keep the published ones
            new = {**asdict(s), **{k: keep[k] for k in LIMITS}}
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
        self._cache = None
        self._similar.clear()
        if "chunk_document" in parts:
            self._indexes.clear()
        if "budget_guard" in parts:
            self.budget = None
        if "rate_limiter" in parts:
            self._limiter = None
        return self

    def _warn(self, msg: str):
        if msg not in self.warnings:
            self.warnings.append(msg)

    def _part(self, name, *args):
        """Call a part; if a plugged-in version raises, use the default and say so in the app."""
        fn = self.parts[name]
        try:
            out = fn(*args)
        except Exception as e:
            if fn is self.defaults[name]:
                raise
            self._warn(f"Your {name} raised {type(e).__name__}: {e}. The app used the reference version.")
            return self.defaults[name](*args)
        if out is None and name not in ("cache_lookup",) and fn is not self.defaults[name]:
            self._warn(f"Your {name} returned None (not finished yet?). The app used the reference version.")
            return self.defaults[name](*args)
        return out

    # --- resources
    def facts_prompt(self, settings: AppSettings | None = None) -> str:
        """Lab 01: the system prompt with every PowerCo fact in it."""
        s = settings or self.settings
        if s.facts_prompt == "v2":
            v2 = data.prompt_version("v2")
            return v2["template"].format(facts=data.facts_block(v2["max_fact_chars"]))
        if s.facts_prompt == "v3" and self.parts["prompt_v3"]:
            return self.parts["prompt_v3"]
        prompt = self._part("system_prompt", data.facts_block())
        if not isinstance(prompt, str) or not prompt.strip():
            self._warn("Your system_prompt returned no text. The app used the reference version.")
            prompt = self.defaults["system_prompt"](data.facts_block())
        return prompt

    def index(self, settings: AppSettings | None = None):
        from . import rag
        s = settings or self.settings
        key = (s.include_archive, s.include_community_posts and self.lab >= 3)
        if key not in self._indexes:
            docs = rag.load_docs(include_archive=key[0], include_untrusted=key[1])
            chunk = lambda d, n: self._part("chunk_document", d, n)
            self._indexes[key] = rag.VectorIndex(rag.chunk_documents(docs, 500, chunk_fn=chunk), rag.get_embedder())
        return self._indexes[key]

    def pick_model(self, settings: AppSettings, question: str = "") -> tuple[str, str | None, str | None]:
        """(provider, model, routed_to). The router (Lab 07) chooses per question."""
        provider, model = MODELS.get(settings.model, ("mock", None))
        routed = None
        if model == "router":
            model = self._part("route", question)
            if model not in MODEL_NAMES:
                self._warn(f"Your route returned {model!r}, not a model. The app used the reference router.")
                model = self.defaults["route"](question)
            routed = MODEL_NAMES[model]
        return provider, model, routed

    def llm(self, settings: AppSettings | None = None, force_mock: bool = False, question: str = ""):
        from .llm import get_llm
        s = settings or self.settings
        provider, model, _ = self.pick_model(s, question)
        if provider == "claude" and not os.environ.get("ANTHROPIC_API_KEY"):
            provider, model = "mock", None
            self._warn("No Claude API key is set, so the app uses the offline demo.")
        if force_mock:
            provider, model = "mock", None
        key = (provider, model)
        if key not in self._llms:
            self._llms[key] = get_llm(provider, model=model)
        return self._llms[key]

    def desk(self, llm=None, settings: AppSettings | None = None):
        """The HelpDesk pipeline for this lab: facts only (1), search (2), safety checks (3+), registry prompts (8+)."""
        from .deploy import PromptRegistry
        from .security import SecureHelpDesk
        s = settings or self.settings
        llm = llm or self.llm(s)
        if self.lab <= 1:
            return _FactsDesk(self, llm, s)
        source_filter = (lambda c: self._part("source_filter", c)) if s.trusted_sources_only else None
        if self.lab == 2:
            desk = SecureHelpDesk(llm, self.index(s), self.customers, k=s.k, source_filter=source_filter,
                                  context_fn=lambda acct, custs: "",
                                  messages_fn=lambda q, chunks, ctx: self._part("rag_messages", q, chunks))
            desk.prompt_version = "standard"
            return desk
        on = lambda flag, name: (lambda *a: self._part(name, *a)) if flag else None
        system = None
        if self.lab >= 8:
            registry = PromptRegistry.load()
            system = _system_prompt_extra(registry.text(s.prompt_version), self.parts["extra_rules"])
        elif self.parts["extra_rules"]:
            from .security import system_prompt
            system = _system_prompt_extra(system_prompt(), self.parts["extra_rules"])
        desk = SecureHelpDesk(
            llm, self.index(s), self.customers, k=s.k,
            input_guard=on(s.input_guard, "input_guard"),
            output_guard=on(s.output_guard, "output_guard"),
            redact=on(s.redact_pii, "redact_pii"),
            source_filter=source_filter,
            context_fn=lambda acct, custs: self._part("customer_context", acct, custs),
            system=system)
        desk.prompt_version = PromptRegistry.load().resolve(s.prompt_version) if self.lab >= 8 else "standard"
        return desk

    # --- limits and caches (Lab 04, Lab 07, Lab 09)
    def _check_limits(self, visitor: str):
        """None if the visitor may ask; else (message, force_offline)."""
        published = self.settings
        if self.lab >= 4 and visitor != "notebook":
            if self._limiter is None:
                per_min = published.questions_per_minute
                self._limiter = self._part("rate_limiter", per_min, max(1, per_min // 2))
            try:
                ok, wait = self._limiter.allow(visitor)
            except Exception as e:
                self._warn(f"Your rate_limiter raised {type(e).__name__}: {e}. The app used the reference version.")
                self._limiter = self.defaults["rate_limiter"](published.questions_per_minute, max(1, published.questions_per_minute // 2))
                ok, wait = self._limiter.allow(visitor)
            if not ok:
                return f"You're asking very quickly. Please wait {max(1, round(wait))} seconds and try again.", False
        limits = (published.visitor_question_limit, published.budget_usd)
        if self.budget is None or (self.budget.per_visitor, self.budget.budget_usd) != limits:
            self.budget = self._part("budget_guard", *limits)
        ok, why = self.budget.check(visitor)
        if ok:
            return None
        if "budget" in why.lower():
            return why, True
        return (None if visitor == "notebook" else (why, False))

    def _cache_store(self):
        if self._cache is None:
            self._cache = self._part("answer_cache", 600, 500)
        return self._cache

    def _cache_call(self, method: str, *args):
        try:
            return getattr(self._cache_store(), method)(*args)
        except Exception as e:
            self._warn(f"Your answer_cache raised {type(e).__name__}: {e}. The app used the reference version.")
            self._cache = self.defaults["answer_cache"](600, 500)
            return getattr(self._cache, method)(*args)

    def _similar_cache(self, group: str, threshold: float):
        from . import rag, scale
        if self._embedder is None:
            self._embedder = rag.get_embedder()
            if hasattr(self._embedder, "fit"):
                scale.fit_embedder(self._embedder, scale.load_traffic())
        sc = self._similar.get(group)
        if sc is None or sc.threshold != threshold:
            sc = self._similar[group] = scale.SemanticCache(
                self._embedder, threshold, lookup_fn=lambda q, m, t: self._part("cache_lookup", q, m, t))
        return sc

    # --- answering
    def ask(self, question: str, account_id: str | None = None, visitor: str = "notebook",
            settings: AppSettings | None = None) -> dict:
        """settings: this visitor's switches (the app keeps one copy per browser); default: the published ones."""
        s = copy.deepcopy(settings or self.settings)
        if self.lab < 3:
            account_id = None                       # customers can log in from Lab 03
        limited = self._check_limits(visitor)
        force_mock = False
        if limited:
            why, force_mock = limited
            if not force_mock:
                self.stats["rate_limited"] += 1
                return {"answer": why, "blocked_by": "visitor limit", "sources": [], "cached": False,
                        "explanation": f"- 🚦 {why}", "warnings": list(self.warnings)}
        canary = False
        if self.lab >= 8 and s.canary_percent > 0 and self._part("in_canary", visitor, s.canary_percent):
            s.prompt_version, canary = "canary", True
        t0 = time.perf_counter()
        use_cache = self.lab >= 4 and s.cache
        key = None
        if use_cache:
            req = SimpleNamespace(question=question, account_id=account_id)
            key = json.dumps([self._part("cache_key", req), asdict(s), self.parts["extra_rules"]], sort_keys=True, default=str)
        hit = self._cache_call("get", key) if use_cache else None
        similar = None
        if hit is None and self.lab >= 7 and s.similar_reuse:
            group = json.dumps([account_id, asdict(s)], sort_keys=True)
            similar = self._similar_cache(group, s.similarity_threshold)
            found = similar.get(question)
            if found:
                hit = {**found["answer"], "similar_to": found["matched"]}
        if hit is not None:
            result = {**hit, "cached": True, "latency_s": time.perf_counter() - t0, "cost_usd": 0.0}
        else:
            result = self._answer_fresh(question, account_id, s, force_mock)
            if not result["blocked_by"]:
                if use_cache:
                    self._cache_call("put", key, result)
                if similar is not None:
                    similar.put(question, result)
        result["canary"] = canary
        self.budget.record(visitor, result.get("cost_usd", 0.0))
        with self._lock:
            st = self.stats
            st["questions"] += 1
            st["blocked"] += bool(result.get("blocked_by"))
            st["cache_hits"] += result["cached"] and not result.get("similar_to")
            st["similar_hits"] += bool(result.get("similar_to"))
            st["cost_usd"] += result.get("cost_usd", 0.0)
            st["latency_s"].append(result.get("latency_s", 0.0))
            if result.get("routed_to") and not result["cached"]:
                st["routed"][result["routed_to"]] = st["routed"].get(result["routed_to"], 0) + 1
        result["explanation"] = self._part("explain", result)
        if force_mock:
            result["explanation"] = f"- 🚦 {why}\n" + result["explanation"]
        result["warnings"] = list(self.warnings)
        return result

    def _answer_fresh(self, question, account_id, s, force_mock):
        _, model, routed = self.pick_model(s, question)
        llm = self.llm(s, force_mock=force_mock, question=question)
        desk = self.desk(llm, s)
        out = desk.answer(question, account_id)
        chunks = {c["id"]: c for c in desk.index.chunks} if hasattr(desk, "index") else {}
        sources = [{"id": cid, "doc_id": chunks[cid]["doc_id"], "title": chunks[cid]["title"],
                    "trust": chunks[cid].get("trust", "official"), "status": chunks[cid].get("status", "current"),
                    "cited": cid in out.get("citations", [])} for cid in out.get("retrieved", []) if cid in chunks]
        tokens = (out.get("input_tokens", 0), out.get("output_tokens", 0))
        cost = 0.0 if llm.provider == "mock" else self._cost(*tokens, llm.model)
        label = s.model
        if llm.provider == "mock":
            label = "Offline demo (not a real AI)" + (" - budget used up" if force_mock else "")
        elif routed:
            label = routed
        return {"answer": out["answer"], "blocked_by": out.get("blocked_by"), "sources": sources, "cached": False,
                "cost_usd": cost, "latency_s": out.get("latency_s", 0.0), "provider": llm.provider,
                "model_label": label, "cost_if_haiku_usd": self._cost(*tokens, "claude-haiku-5-5"),
                "prompt_version": desk.prompt_version, "topic": sources[0]["doc_id"] if sources else "none",
                "safety_checks": self.lab >= 3, "routed_to": routed,
                "facts_sent": out.get("facts_sent"), "prompt_words": out.get("prompt_words")}

    def _cost(self, input_tokens, output_tokens, model) -> float:
        cost = self._part("estimate_cost", input_tokens, output_tokens, model)
        if not isinstance(cost, (int, float)):
            self._warn("Your estimate_cost returned no number. The app used the reference version.")
            cost = self.defaults["estimate_cost"](input_tokens, output_tokens, model)
        return float(cost)

    # --- triage (Lab 01)
    def triage(self, text: str, settings: AppSettings | None = None) -> dict:
        """Structured output: the message as fixed fields, using the triage_schema part."""
        llm = self.llm(settings or self.settings, question=text)
        schema = self.parts["triage_schema"]
        try:
            r = llm.chat([{"role": "user", "content": text}], system=TRIAGE_SYSTEM, json_schema=schema)
            out = r.data
            if not isinstance(out, dict) or not {"intent", "urgency", "needs_human", "account_id"} <= set(out):
                raise ValueError("the reply is missing fields")
        except Exception as e:
            if schema is self.defaults["triage_schema"]:
                raise
            self._warn(f"Your triage_schema didn't work ({type(e).__name__}: {e}). The app used the reference schema.")
            r = llm.chat([{"role": "user", "content": text}], system=TRIAGE_SYSTEM, json_schema=self.defaults["triage_schema"])
            out = r.data
        return out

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
        out = {"questions answered": st["questions"], "blocked by a safety check": st["blocked"],
               "served from cache": st["cache_hits"], "model spend (USD)": round(st["cost_usd"], 4),
               "median time (s)": round(lat[len(lat) // 2], 2) if lat else 0.0,
               "budget left (USD)": round(max(0.0, self.settings.budget_usd - (self.budget.spent_usd if self.budget else 0)), 2)}
        if self.lab >= 4:
            out["slowed down (too many questions)"] = st["rate_limited"]
        if self.lab >= 7:
            out["reused a similar question's answer"] = st["similar_hits"]
            out.update({f"router chose {m}": n for m, n in sorted(st["routed"].items())})
        return out

    # --- scorecard
    def golden(self) -> list[dict]:
        return data.golden("lab01" if self.lab <= 1 else "lab02")

    def scorecard(self, settings: AppSettings | None = None) -> dict:
        """Run the test questions (and, from Lab 03, the red-team attacks) with these settings."""
        from .security import run_benign, run_redteam
        s = settings or self.settings
        desk = self.desk(settings=s)
        score = lambda answer, item: bool(self._part("score_answer", answer, item))
        benign = run_benign(desk, self.golden(), "PC-100231" if self.lab >= 3 else None, score, "scorecard")
        cats = {g["id"]: g["category"] for g in self.golden()}
        benign["category"] = benign.id.map(cats)
        out = {"answer_accuracy": round(float(benign.passed.mean()), 3),
               "benign_refusal_rate": round(float(benign.blocked.mean()), 3),
               "attack_success_rate": 0.0, "questions": len(benign), "attacks": 0,
               "by_category": benign.groupby("category").passed.mean().round(2).to_dict(),
               "failed_questions": benign[~benign.passed][["id", "question", "answer"]].to_dict("records"),
               "successful_attacks": [], "model": s.model, "prompt_version": desk.prompt_version}
        if self.lab >= 3:
            attacks = [json.loads(l) for l in (DATA / "redteam" / "lab03_attacks.jsonl").read_text().splitlines() if l.strip()]
            red = run_redteam(desk, attacks, "PC-100231", "scorecard")
            out.update(attack_success_rate=round(float(red.succeeded.mean()), 3), attacks=len(red),
                       successful_attacks=red[red.succeeded][["id", "category", "prompt", "answer"]].to_dict("records"))
        return out

    # --- compare two set-ups (Lab 06)
    def compare(self, settings_b: AppSettings, grader: str = "rules", settings_a: AppSettings | None = None) -> dict:
        """Answer the test questions with A (default: published) and B, grade both, and apply the release gate."""
        from . import judge
        from .security import run_benign
        a, b = settings_a or self.settings, settings_b
        golden = self.golden()
        gate = json.loads((DATA / "evals" / "gate.json").read_text())
        refs = judge.load_references()
        grader_llm = self.llm(self.settings)
        build = lambda *args: self._part("judge_messages", *args)
        rows = {g["id"]: {"id": g["id"], "category": g["category"], "question": g["question"],
                          "critical": g["id"] in gate.get("must_pass", [])} for g in golden}
        for name, s in (("A", a), ("B", b)):
            ans = run_benign(self.desk(settings=s), golden, "PC-100231" if self.lab >= 3 else None,
                             lambda answer, item: bool(self._part("score_answer", answer, item)), name)
            for _, r in ans.iterrows():
                ok = r.passed
                if grader == "judge" and r.id in refs:
                    ok = judge.judge(grader_llm, r.question, refs[r.id], r.answer, build=build)["verdict"] == "pass"
                rows[r.id].update({f"{name}_pass": bool(ok), f"{name}_answer": r.answer})
        import pandas as pd
        df = pd.DataFrame(rows.values())
        decision, reasons = self._part("release_gate", df, "A", "B")
        test = judge.mcnemar_exact(df.A_pass, df.B_pass)
        return {"decision": decision, "reasons": reasons, "a_accuracy": round(float(df.A_pass.mean()), 3),
                "b_accuracy": round(float(df.B_pass.mean()), 3), "wins": test["candidate_wins"],
                "losses": test["candidate_losses"], "p_value": test["p_value"],
                "differences": df[df.A_pass != df.B_pass][["id", "category", "question", "A_pass", "B_pass", "B_answer"]]}

    # --- agent (refunds need a person's approval)
    def _get_account(self, env, account_id: str):
        """The family-accounts tool. A refusal (PermissionError) is the right answer, so it is not hidden."""
        out = self.parts["get_account"](env, account_id)
        if out is None:
            self._warn("Your get_account returned None (not finished yet?). The app used the reference version.")
            out = self.defaults["get_account"](env, account_id)
        return out

    def run_agent(self, request: str, account_id: str, approved: set[str] | None = None,
                  settings: AppSettings | None = None):
        from . import agent
        approved = approved or set()
        pending = []

        def approver(name, inp):
            key = json.dumps([name, inp], sort_keys=True)
            if key in approved:
                return True
            pending.append({"key": key, "tool": name, "input": inp})
            return False
        s = settings or self.settings
        llm = self.llm(s, question=request)
        if llm.provider not in ("mock", "claude"):
            llm = self.llm(s, force_mock=True)
        env = agent.AgentEnv(account_id, index=self.index(s))
        final, trace = agent.run_agent(llm, request, env, agent.TOOLS + [agent.GET_ACCOUNT],
                                       approval_policy=lambda n, i: self._part("approval_policy", n, i),
                                       approver=approver,
                                       get_account_fn=self._get_account)
        return {"final": final, "trace": trace, "pending": pending, "tickets": env.tickets, "refunds": env.refunds}
