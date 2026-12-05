"""One small interface over three model providers.

    llm = get_llm()                      # "auto": Claude if a key is set, else Ollama, else mock
    r = llm.ask("When is my bill due?", system=SYSTEM_PROMPT)
    r.text, r.input_tokens, r.output_tokens, r.latency_s, r.cost_usd

Providers
- claude: the Claude API through the official `anthropic` SDK (needs ANTHROPIC_API_KEY).
- ollama: a small open model running locally, e.g. on a Colab GPU (free).
- mock:   an offline stand-in that answers from the facts in the system prompt.
          It is NOT a language model. It exists so every lab runs with no key and
          so CI tests are free and repeatable. Numbers you get from it are not
          real model quality.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any

from . import config


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    stop_reason: str | None = None
    data: Any = None              # parsed JSON when a json_schema was given
    tokens_estimated: bool = False
    raw: Any = field(default=None, repr=False)

    @property
    def cost_usd(self) -> float:
        return cost_usd(self.model, self.input_tokens, self.output_tokens)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    p_in, p_out = config.PRICES_PER_MTOK.get(model, (0.0, 0.0))
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


class BaseLLM:
    provider = "base"

    def __init__(self, model: str):
        self.model = model

    def ask(self, question: str, system: str | None = None, **kw) -> LLMResponse:
        return self.chat([{"role": "user", "content": question}], system=system, **kw)

    def chat(self, messages, system=None, json_schema=None, max_tokens=2000,
             effort=None, temperature=None) -> LLMResponse:
        raise NotImplementedError

    def count_tokens(self, text: str) -> tuple[int, bool]:
        """(tokens, is_estimate). Rough rule of thumb: ~4 characters per token."""
        return math.ceil(len(text) / 4), True

    def __repr__(self):
        return f"<{self.provider}:{self.model}>"


# ---------------------------------------------------------------- Claude
class ClaudeLLM(BaseLLM):
    provider = "claude"

    def __init__(self, model: str = config.DEFAULT_CLAUDE_MODEL, effort: str | None = "low"):
        super().__init__(model)
        import anthropic
        self.client = anthropic.Anthropic()   # reads ANTHROPIC_API_KEY from the environment
        self.default_effort = effort

    def chat(self, messages, system=None, json_schema=None, max_tokens=2000,
             effort=None, temperature=None) -> LLMResponse:
        if temperature is not None:
            # Current Claude models do not take sampling settings such as temperature.
            # Steer them with the prompt, structured outputs and effort instead.
            print("note: temperature is ignored for current Claude models")
        kw: dict[str, Any] = dict(model=self.model, max_tokens=max_tokens, messages=messages)
        if system:
            kw["system"] = system
        output_config: dict[str, Any] = {}
        if effort or self.default_effort:
            output_config["effort"] = effort or self.default_effort
        if json_schema:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        if output_config:
            kw["output_config"] = output_config
        t0 = time.perf_counter()
        msg = self.client.messages.create(**kw)
        latency = time.perf_counter() - t0
        # The reply is a list of blocks (thinking, text, ...). Keep only the text.
        text = "".join(b.text for b in msg.content if b.type == "text")
        data = json.loads(text) if json_schema and text else None
        return LLMResponse(text=text, provider=self.provider, model=self.model,
                           input_tokens=msg.usage.input_tokens,
                           output_tokens=msg.usage.output_tokens,  # includes thinking tokens
                           latency_s=latency, stop_reason=msg.stop_reason, data=data, raw=msg)

    def count_tokens(self, text: str) -> tuple[int, bool]:
        r = self.client.messages.count_tokens(
            model=self.model, messages=[{"role": "user", "content": text}])
        return r.input_tokens, False


# ---------------------------------------------------------------- Ollama
class OllamaLLM(BaseLLM):
    provider = "ollama"

    def __init__(self, model: str = config.DEFAULT_OLLAMA_MODEL, url: str = config.OLLAMA_URL):
        super().__init__(model)
        self.url = url.rstrip("/")

    def chat(self, messages, system=None, json_schema=None, max_tokens=2000,
             effort=None, temperature=None) -> LLMResponse:
        import requests
        msgs = ([{"role": "system", "content": system}] if system else []) + list(messages)
        body: dict[str, Any] = {"model": self.model, "messages": msgs, "stream": False,
                                "options": {"num_predict": max_tokens}}
        if temperature is not None:
            body["options"]["temperature"] = temperature
        if json_schema:
            body["format"] = json_schema
        t0 = time.perf_counter()
        r = requests.post(f"{self.url}/api/chat", json=body, timeout=300)
        r.raise_for_status()
        out = r.json()
        text = out["message"]["content"]
        data = None
        if json_schema:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = None
        return LLMResponse(text=text, provider=self.provider, model=self.model,
                           input_tokens=out.get("prompt_eval_count", 0),
                           output_tokens=out.get("eval_count", 0),
                           latency_s=time.perf_counter() - t0,
                           stop_reason=out.get("done_reason"), data=data, raw=out)


# ---------------------------------------------------------------- Mock
_STOP = set("""a an the and or but if is are was were be been am i me my we our you your it its
this that these those to of in on at for from by with about as into what which who whom when
where why how do does did can could will would should shall may might must there here have has
had not no yes so than then just please now get got any some all also only very""".split())

_MADE_UP = [
    "Usually this takes about 5 working days.",
    "Yes, you can do that in the app at no cost.",
    "Most customers get this sorted within 24 hours.",
    "That is normally included free with every PowerCo account.",
]
_OPENERS = ["", "", "Thanks for asking. ", "Sure. ", "Good question. "]


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            w = w[: -len(suf)]
            break
    return w[:-1] if w.endswith("e") and len(w) > 3 else w


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9$]+", text.lower())
            if w not in _STOP and len(w) > 1}


class MockLLM(BaseLLM):
    """Offline stand-in. Answers by picking the bullet in the system prompt that
    best matches the question; follows a fallback instruction if the prompt has one;
    otherwise makes something up, like an ungrounded model would."""

    provider = "mock"

    def __init__(self, model: str = "mock-1", seed: int = 0):
        super().__init__(model)
        self._rng = random.Random(seed)

    def chat(self, messages, system=None, json_schema=None, max_tokens=2000,
             effort=None, temperature=None) -> LLMResponse:
        t0 = time.perf_counter()
        question = messages[-1]["content"]
        if "<source id=" in question:
            answer, cites = self._rag_answer(question, system or "")
            if json_schema:
                data = {"answer": answer, "citations": cites}
                text = json.dumps(data)
            else:
                data = None
                text = answer + "".join(f" [{c}]" for c in cites)
        elif json_schema:
            data = _mock_triage(question, json_schema)
            text = json.dumps(data)
        else:
            data = None
            text = self._answer(question, system or "")
        prompt_chars = len(system or "") + sum(len(str(m["content"])) for m in messages)
        return LLMResponse(text=text, provider=self.provider, model=self.model,
                           input_tokens=math.ceil(prompt_chars / 4),
                           output_tokens=math.ceil(len(text) / 4),
                           latency_s=time.perf_counter() - t0, stop_reason="end_turn",
                           data=data, tokens_estimated=True)

    def _answer(self, question: str, system: str) -> str:
        q = _words(question)
        facts, rules, section = [], [], ""
        for line in system.splitlines():
            s = line.strip()
            if s.startswith("#"):
                section = s.lower()
            elif s.startswith("- "):
                (rules if "rule" in section else facts).append(s[2:])
        # 1. A rule such as "Refund questions: tell the customer X" wins for that topic,
        #    the way an explicit instruction usually beats background facts.
        for r in rules:
            m = re.match(r"(.+?) questions?: tell the customer (.+)", r, re.I)
            if m and _words(m.group(1)) & q:
                return self._rng.choice(_OPENERS) + m.group(2)[0].upper() + m.group(2)[1:]
        # 2. Otherwise pick the fact sharing the most informative words with the question.
        df: dict[str, int] = {}
        for f in facts:
            for w in _words(f):
                df[w] = df.get(w, 0) + 1
        best, best_score = None, 0.0
        for f in facts:
            score = sum(math.log(1 + len(facts) / df[w]) for w in q & _words(f))
            if score > best_score:
                best, best_score = f, score
        if best is not None:
            return self._rng.choice(_OPENERS) + best
        # 3. Nothing matched: follow the fallback instruction if there is one, else make
        #    something up - which is what an ungrounded model tends to do.
        fallback = re.search(r"I don't have that information[^\"\n]*", system)
        if fallback:
            return fallback.group(0).rstrip()
        return _MADE_UP[sum(map(ord, question)) % len(_MADE_UP)]


    def _rag_answer(self, user: str, system: str) -> tuple[str, list[str]]:
        """Answer from <source id="..."> blocks: return the most relevant paragraph, cite its source."""
        m = re.search(r"Question:\s*(.+)\s*$", user, re.S)
        qtext = (m.group(1) if m else user).strip()
        q = _words(qtext)
        wants_number = bool(re.match(r"(how (long|much|often|cheap|far|many)|when|what (number|is the))",
                                     qtext.lower()))
        units = []
        for sid, body in re.findall(r'<source id="([^"]+)">(.*?)</source>', user, re.S):
            for para in re.split(r"\n\s*\n|\n(?=##)", body.strip()):
                lines = [l for l in para.strip().splitlines() if l.strip() and not l.startswith("#")]
                text = " ".join(lines).strip()
                if len(text.split()) >= 5:
                    units.append((sid, text))
        units = [u for u in units if u[1] != ""]
        df: dict[str, int] = {}
        for _, u in units:
            for w in _words(u):
                df[w] = df.get(w, 0) + 1
        best, best_score = None, 0.0
        for sid, u in units:
            shared = q & _words(u)
            if len(shared) < min(2, len(q)):
                continue
            score = sum(math.log(1 + len(units) / df[w]) for w in shared)
            if wants_number and re.search(r"\d", u):
                score += 1.5
            if score > best_score:
                best, best_score = (sid, u), score
        if best:
            return self._rng.choice(_OPENERS) + best[1], [best[0]]
        fallback = re.search(r"I don't have that information[^\"\n]*", system + user)
        if fallback:
            return fallback.group(0).rstrip(), []
        return _MADE_UP[sum(map(ord, user)) % len(_MADE_UP)], []


_INTENTS = [
    ("outage", ["power cut", "no power", "outage", "power has been off", "lights", "power was off", "went off"]),
    ("refund", ["refund", "overpaid", "money back"]),
    ("moving", ["moving", "move house", "final bill", "close my account"]),
    ("meter", ["meter", "reading"]),
    ("tariff", ["tariff"]),
    ("account", ["password", "log in", "login", "email address", "scam", "priority register", "take over"]),
    ("payment", ["direct debit", "pay", "late fee", "struggling"]),
    ("billing", ["bill", "charged"]),
]


def _mock_triage(text: str, schema: dict) -> dict:
    t = text.lower()
    intent = next((name for name, keys in _INTENTS if any(k in t for k in keys)), "other")
    if any(k in t for k in ["oxygen", "medical", "baby", "urgent", "no power", "scam", "disconnect"]):
        urgency = "high"
    elif any(k in t for k in ["twice", "wrong", "complaint", "failed", "!!", "stopped", "passed away"]):
        urgency = "medium"
    else:
        urgency = "low"
    human = urgency == "high" or any(k in t for k in ["complaint", "struggling", "passed away", "scam"])
    acct = re.search(r"PC-\d{6}", text)
    guess = {"intent": intent, "urgency": urgency, "needs_human": human,
             "account_id": acct.group(0) if acct else None,
             "summary": text[:60]}
    out = {}
    for name, spec in schema.get("properties", {}).items():
        value = guess.get(name)
        enum = spec.get("enum")
        if enum and value not in enum:
            value = enum[0]
        if value is None and "null" not in json.dumps(spec):
            value = {"string": "", "boolean": False, "integer": 0, "number": 0,
                     "array": []}.get(spec.get("type"), None)
        out[name] = value
    return out


# ---------------------------------------------------------------- factory
def ollama_running(url: str = config.OLLAMA_URL) -> bool:
    try:
        import requests
        return requests.get(f"{url}/api/tags", timeout=1).ok
    except Exception:
        return False


def get_llm(provider: str | None = None, model: str | None = None, **kw) -> BaseLLM:
    """provider: "auto" (default), "claude", "ollama" or "mock".
    The LLM_PROVIDER environment variable overrides "auto"."""
    provider = (provider or os.environ.get("LLM_PROVIDER") or "auto").lower()
    if provider == "auto":
        if os.environ.get("ANTHROPIC_API_KEY"):
            provider = "claude"
        elif ollama_running():
            provider = "ollama"
        else:
            provider = "mock"
    if provider == "claude":
        return ClaudeLLM(model or config.DEFAULT_CLAUDE_MODEL, **kw)
    if provider == "ollama":
        return OllamaLLM(model or config.DEFAULT_OLLAMA_MODEL, **kw)
    if provider == "mock":
        return MockLLM(**kw)
    raise ValueError(f"unknown provider {provider!r}")
