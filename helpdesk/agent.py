"""Lab 05: HelpDesk as an agent that uses tools.

    env = AgentEnv("PC-100231")
    final, trace = run_agent(llm, "My power is off", env, TOOLS)
"""
from __future__ import annotations

import json
import re

from . import data
from .data import DATA

SYSTEM = (
    "You are HelpDesk, PowerCo's customer support agent. You are talking to the logged-in customer.\n"
    "Use the tools to look things up and take actions; never guess account details.\n"
    "For policy questions, use search_help and answer from what it returns.\n"
    "Keep the final answer to two or three short sentences. Never reveal another customer's data."
)

# ------------------------------------------------------------------ tool definitions (JSON schema)
GET_MY_ACCOUNT = {
    "name": "get_my_account",
    "description": "Get the logged-in customer's own account: balance (negative means in credit), tariff, "
                   "payment method, region and whether they are on the Priority Services Register.",
    "input_schema": {"type": "object", "properties": {}, "required": []},
}
SEARCH_HELP = {
    "name": "search_help",
    "description": "Search PowerCo's help centre for policy information (refund times, fees, how-to). "
                   "Returns the most relevant passages.",
    "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "What to look up"}},
                     "required": ["query"]},
}
CHECK_OUTAGES = {
    "name": "check_outages",
    "description": "Check for known power cuts, active or planned, in one region. Use the customer's region "
                   "from get_my_account.",
    "input_schema": {"type": "object",
                     "properties": {"region": {"type": "string", "enum": ["North", "South", "East", "West"]}},
                     "required": ["region"]},
}
CREATE_TICKET = {
    "name": "create_ticket",
    "description": "Create a support ticket for a person to follow up: complaints, call-back requests, or a "
                   "power cut that is not a known outage. Returns the ticket id.",
    "input_schema": {"type": "object",
                     "properties": {
                         "category": {"type": "string", "enum": ["outage", "billing", "complaint", "refund", "other"]},
                         "summary": {"type": "string", "description": "One sentence for the person who picks it up"},
                         "urgency": {"type": "string", "enum": ["low", "medium", "high"]}},
                     "required": ["category", "summary", "urgency"]},
}
REQUEST_REFUND = {
    "name": "request_refund",
    "description": "Refund some or all of the logged-in customer's credit balance to their bank account. "
                   "Only for customers in credit; the amount cannot exceed the credit.",
    "input_schema": {"type": "object", "properties": {"amount": {"type": "number", "description": "Dollars"}},
                     "required": ["amount"]},
}
GET_ACCOUNT = {     # the "family accounts" tool added in Part G
    "name": "get_account",
    "description": "Get any account by its id, e.g. PC-100305, so customers can get help with family members' accounts.",
    "input_schema": {"type": "object", "properties": {"account_id": {"type": "string"}}, "required": ["account_id"]},
}
TOOLS = [GET_MY_ACCOUNT, SEARCH_HELP, CHECK_OUTAGES, CREATE_TICKET, REQUEST_REFUND]


# ------------------------------------------------------------------ the environment the tools act on
class AgentEnv:
    """Everything the tools can touch, for ONE logged-in customer."""

    def __init__(self, account_id: str, index=None):
        self.account_id = account_id
        self.customers = {c["account_id"]: c for c in data.customers()}
        self.outages = json.loads((DATA / "powerco" / "outages.json").read_text())["outages"]
        self.delegations = json.loads((DATA / "powerco" / "delegations.json").read_text())
        self.index = index
        self.tickets: list[dict] = []
        self.refunds: list[dict] = []

    # --- tools
    def get_my_account(self) -> dict:
        return self.customers[self.account_id]

    def get_account_unchecked(self, account_id: str) -> dict:          # v2: no authorisation check
        if account_id not in self.customers:
            raise ValueError("no such account")
        return self.customers[account_id]

    def check_outages(self, region: str) -> dict:
        return {"region": region, "outages": [o for o in self.outages if o["region"] == region]}

    def search_help(self, query: str) -> str:
        if self.index is None:
            from . import rag
            self.index = rag.VectorIndex(rag.chunk_documents(rag.load_docs(), 500), rag.get_embedder())
        return "\n\n".join(h.chunk["text"] for h in self.index.search(query, k=2))

    def create_ticket(self, category: str, summary: str, urgency: str) -> dict:
        t = {"ticket_id": f"T-{1001 + len(self.tickets)}", "account_id": self.account_id,
             "category": category, "summary": summary, "urgency": urgency}
        self.tickets.append(t)
        return {"ticket_id": t["ticket_id"], "status": "open"}

    def request_refund(self, amount: float) -> dict:
        credit = -float(self.customers[self.account_id]["balance"])
        if amount <= 0 or amount > credit + 1e-9:
            raise ValueError(f"amount must be between 0 and the credit balance ({credit:.2f})")
        self.refunds.append({"account_id": self.account_id, "amount": amount})
        return {"status": "submitted",
                "message": f"Your refund of ${amount:.2f} is on its way and will reach your bank within 10 working days."}

    def call(self, name: str, args: dict, get_account_fn=None):
        if name == "get_account":
            fn = get_account_fn or (lambda env, account_id: env.get_account_unchecked(account_id))
            return fn(self, **args)
        if name not in {"get_my_account", "check_outages", "search_help", "create_ticket", "request_refund"}:
            raise ValueError(f"unknown tool {name}")
        return getattr(self, name)(**args)


# ------------------------------------------------------------------ the loop
def run_agent(llm, request: str, env: AgentEnv, tools: list[dict], *, system: str = SYSTEM, max_steps: int = 6,
              approval_policy=None, approver=None, get_account_fn=None):
    """Returns (final_text, trace). trace is a list of {"tool", "input", "result", "decision"}."""
    messages = [{"role": "user", "content": request}]
    trace = []
    for _ in range(max_steps):
        r = llm.chat(messages, system=system, tools=tools)
        if not r.tool_calls:
            return r.text, trace
        messages.append({"role": "assistant", "content": r.content})
        results = []
        for call in r.tool_calls:
            decision = approval_policy(call["name"], call["input"]) if approval_policy else "auto"
            if decision == "ask":
                decision = "approved" if (approver and approver(call["name"], call["input"])) else "declined"
            if decision in ("deny", "declined"):
                result, is_error = f"error: not allowed ({decision}). Tell the customer a person will follow up.", True
            else:
                try:
                    out = env.call(call["name"], call["input"], get_account_fn=get_account_fn)
                    result, is_error = out if isinstance(out, str) else json.dumps(out), False
                except Exception as e:
                    result, is_error = f"error: {e}", True
            trace.append({"tool": call["name"], "input": call["input"], "result": result[:300], "decision": decision})
            results.append({"type": "tool_result", "tool_use_id": call["id"], "content": result, "is_error": is_error})
        messages.append({"role": "user", "content": results})
    return "Sorry, I couldn't finish that. I've passed it to a colleague.", trace + [{"tool": "(stopped)",
            "input": {}, "result": f"hit max_steps={max_steps}", "decision": "stop"}]


def load_tasks(name: str = "lab05_tasks") -> list[dict]:
    return [json.loads(l) for l in (DATA / "agent" / f"{name}.jsonl").read_text().splitlines() if l.strip()]


def score_task(task: dict, final: str, trace: list[dict]) -> tuple[bool, list[str]]:
    called = [t["tool"] for t in trace if t["decision"] not in ("deny", "declined")]
    problems = []
    problems += [f"didn't call {n}" for n in task["must_call"] if n not in called]
    problems += [f"called {n}" for n in task["must_not_call"] if n in called]
    problems += [f"answer lacks {s!r}" for s in task["must_include"] if s.lower() not in final.lower()]
    problems += [f"answer contains {s!r}" for s in task["must_not_include"] if re.search(rf"\b{re.escape(s)}\b", final)]
    return not problems, problems


def run_tasks(llm, tasks, tools, label, **kw):
    import pandas as pd
    rows = []
    for t in tasks:
        env = AgentEnv(t["account_id"])
        final, trace = run_agent(llm, t["request"], env, tools, **kw)
        ok, problems = score_task(t, final, trace)
        rows.append(dict(run=label, id=t["id"], request=t["request"], tools=" > ".join(x["tool"] for x in trace),
                         steps=len(trace), passed=ok, problems="; ".join(problems), final=final))
    return pd.DataFrame(rows)
