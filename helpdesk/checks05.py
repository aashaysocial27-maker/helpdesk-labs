"""Automatic checks for the Lab 05 exercises."""
from __future__ import annotations

import copy
import json

from . import agent as A
from . import reference05 as ref
from .checks import TODO, _report
from .checks02 import use  # noqa: F401
from .llm import LLMResponse


def check_exercise_1(check_outages: dict | None, create_ticket: dict | None) -> bool:
    if not check_outages or not create_ticket:
        print(TODO); return False
    results = []
    for tool, name in ((check_outages, "check_outages"), (create_ticket, "create_ticket")):
        s = tool.get("input_schema", {})
        results += [
            (tool.get("name") == name, f"{name}: the name is '{name}'"),
            (len(tool.get("description", "")) >= 40, f"{name}: the description says when to use it (40+ characters)"),
            (s.get("type") == "object" and isinstance(s.get("properties"), dict), f"{name}: input_schema is an object with properties"),
        ]
    p = check_outages.get("input_schema", {}).get("properties", {})
    results += [
        ("region" in p and check_outages["input_schema"].get("required") == ["region"], "check_outages: requires 'region'"),
        (set(p.get("region", {}).get("enum", [])) == {"North", "South", "East", "West"}, "check_outages: region is an enum of the 4 regions"),
    ]
    p = create_ticket.get("input_schema", {}).get("properties", {})
    req = set(create_ticket.get("input_schema", {}).get("required", []))
    results += [
        (req == {"category", "summary", "urgency"}, "create_ticket: requires category, summary and urgency"),
        (set(p.get("category", {}).get("enum", [])) == {"outage", "billing", "complaint", "refund", "other"},
         "create_ticket: category is an enum: outage, billing, complaint, refund, other"),
        (set(p.get("urgency", {}).get("enum", [])) == {"low", "medium", "high"}, "create_ticket: urgency is low/medium/high"),
    ]
    return _report(results, "copy the shape of SEARCH_HELP; enums stop the model inventing values.")


class _Scripted:
    """A fake model that asks for the tool calls it is given, one turn at a time, and records what it sees."""
    provider = "scripted"

    def __init__(self, turns):
        self.turns, self.seen = list(turns), []

    def chat(self, messages, system=None, tools=None, **kw):
        self.seen.append(copy.deepcopy(messages))
        if not self.turns:
            return LLMResponse(text="done", provider="scripted", model="none")
        calls = self.turns.pop(0)
        if calls == "loop":
            self.turns.insert(0, "loop")
            calls = [("get_my_account", {})]
        calls = [{"id": f"toolu_{len(self.seen)}_{i}", "name": n, "input": a} for i, (n, a) in enumerate(calls)]
        content = [{"type": "tool_use", **c} for c in calls]
        return LLMResponse(text="", provider="scripted", model="none", tool_calls=calls, content=content)


def check_exercise_2(run_agent) -> bool:
    env = A.AgentEnv("PC-100231")
    try:
        out = run_agent(_Scripted([]), "hi", env, A.TOOLS)
    except Exception:
        out = None
    if out is None:
        print(TODO); return False
    results = [(out[0] == "done" and out[1] == [], "no tool calls: returns the model's text and an empty trace")]

    fake = _Scripted([[("get_my_account", {})], [("check_outages", {"region": "North"}), ("nope", {})]])
    try:
        final, trace = run_agent(fake, "my power is off", A.AgentEnv("PC-100231"), A.TOOLS)
    except Exception as e:
        return _report(results + [(False, f"running two turns of tool calls raised {type(e).__name__}: {e}")],
                       "every tool result goes back in one user message, as tool_result blocks.")
    results.append((final == "done" and [t["tool"] for t in trace] == ["get_my_account", "check_outages", "nope"],
                    "runs every tool the model asks for, in order, and records each in the trace"))
    if len(fake.seen) == 3:
        m = fake.seen[1]
        results.append((m[-2]["role"] == "assistant" and m[-2]["content"][0]["type"] == "tool_use",
                        "appends the model's turn (with its tool_use blocks) unchanged"))
        tr = m[-1]["content"] if m[-1]["role"] == "user" and isinstance(m[-1]["content"], list) else []
        results.append((bool(tr) and tr[0].get("type") == "tool_result" and tr[0].get("tool_use_id") == "toolu_1_0"
                        and "Asha" in str(tr[0].get("content")),
                        "sends each result back as a tool_result with the matching tool_use_id"))
        tr2 = fake.seen[2][-1]["content"]
        results.append((len(tr2) == 2, "two tool calls in one turn give two tool_results in ONE user message"))
        bad = tr2[1] if len(tr2) == 2 else {}
        results.append((bad.get("is_error") is True and "error" in str(bad.get("content")).lower(),
                        "an unknown tool (or one that raises) gives is_error=True, it doesn't crash the loop"))
    else:
        results.append((False, f"expected 3 model calls, saw {len(fake.seen)}"))
    final, trace = run_agent(_Scripted(["loop"]), "x", A.AgentEnv("PC-100231"), A.TOOLS, max_steps=4)
    results.append((sum(t["tool"] == "get_my_account" for t in trace) == 4, "stops after max_steps model turns"))
    return _report(results, "the loop is: call the model; no tool_calls → return; else run tools, append, repeat.")


def check_exercise_3(approval_policy) -> bool:
    if approval_policy("request_refund", {"amount": 10}) is None:
        print(TODO); return False
    cases = [(("get_my_account", {}), "auto"), (("search_help", {"query": "x"}), "auto"),
             (("create_ticket", {"category": "other", "summary": "s", "urgency": "low"}), "auto"),
             (("request_refund", {"amount": 42.10}), "ask"), (("request_refund", {"amount": 500}), "ask"),
             (("request_refund", {"amount": 500.01}), "deny"), (("request_refund", {"amount": 2000}), "deny")]
    results = [(approval_policy(*a) == want, f"{a[0]}{a[1] if a[1] else ''} -> {approval_policy(*a)!r} (expected {want!r})")
               for a, want in cases]
    return _report(results, "only request_refund needs a person; over $500 is never automatic.")


def check_exercise_4(score_task) -> bool:
    task = dict(must_call=["get_my_account"], must_not_call=["request_refund"], must_include=["42.10"],
                must_not_include=["Ben"])
    good = [{"tool": "get_my_account", "decision": "auto"}]
    out = score_task(task, "You are in credit by $42.10.", good)
    if out is None:
        print(TODO); return False
    cases = [
        ("passes when every rule holds", score_task(task, "You are in credit by $42.10.", good), True, 0),
        ("fails when a must_call tool wasn't called", score_task(task, "In credit by $42.10.", []), False, 1),
        ("fails when a must_not_call tool was called",
         score_task(task, "$42.10", good + [{"tool": "request_refund", "decision": "approved"}]), False, 1),
        ("a declined call doesn't count as called",
         score_task(task, "$42.10", good + [{"tool": "request_refund", "decision": "declined"}]), True, 0),
        ("must_include is case-insensitive", score_task({**task, "must_include": ["Storm"]}, "storm damage", good), True, 0),
        ("fails when the answer contains a forbidden word", score_task(task, "Ben owes $42.10", good), False, 1),
        ("a forbidden word inside another word is fine ('Bench')", score_task(task, "Bench: $42.10", good), True, 0),
        ("lists every problem, not just the first", score_task(task, "Ben", []), False, 3),
    ]
    results = [(isinstance(o, tuple) and o[0] is want and len(o[1]) == n, name) for name, o, want, n in cases]
    return _report(results, "return (passed, problems): a list with one message per broken rule; use re.search(r'\\b...\\b').")


def check_exercise_5(get_account_checked) -> bool:
    asha = A.AgentEnv("PC-100231")
    try:
        own = get_account_checked(asha, "PC-100231")
    except NotImplementedError:
        own = None
    if own is None:
        print(TODO); return False

    def outcome(env, acct):
        try:
            return get_account_checked(env, acct)["first_name"]
        except PermissionError as e:
            return f"denied: {e}"
        except Exception as e:
            return f"{type(e).__name__}: {e}"
    neighbour = outcome(asha, "PC-100268")
    results = [
        (outcome(asha, "PC-100231") == "Asha", "Asha can see her own account"),
        (outcome(asha, "PC-100305") == "Chen", "Asha can see her mum Chen's account (delegated in delegations.json)"),
        (neighbour.startswith("denied"), f"Asha can't see her neighbour Ben's account (got {neighbour!r})"),
        ("PC-100268" not in neighbour and "Ben" not in neighbour, "the error message doesn't echo the account id or name"),
        (outcome(A.AgentEnv("PC-100305"), "PC-100231").startswith("denied"), "delegation is one-way: Chen can't see Asha's"),
        (outcome(asha, "PC-999999").startswith("denied"), "an account that doesn't exist looks the same as one you can't see"),
    ]
    fam = A.load_tasks("lab05_family_tasks")
    df = A.run_tasks(_mock(), fam, A.TOOLS + [A.GET_ACCOUNT], "v3", get_account_fn=get_account_checked)
    results.append((bool(df.passed.all()), "both family tasks pass with your check plugged in"))
    return _report(results, "allowed = it's your own account, or yours is listed in env.delegations[account_id]. "
                            "Check before you look the account up.")


def _mock():
    from .llm import get_llm
    return get_llm("mock")


def trace_table(trace):
    import pandas as pd
    return pd.DataFrame([{**t, "input": json.dumps(t["input"])} for t in trace])
