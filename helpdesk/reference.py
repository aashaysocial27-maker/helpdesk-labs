"""Reference answers for the Lab 01 exercises.

Later cells fall back to these if an exercise is not finished yet, so
"Run all" always works. Try the exercise yourself before reading this file.
"""
from . import config
from .llm import cost_usd


def build_system_prompt(facts: str) -> str:            # Exercise 1
    return (
        "You are HelpDesk, PowerCo's customer support assistant.\n\n"
        "## Rules\n"
        "- Answer in one or two short sentences, in plain English.\n"
        "- Only use the facts below. Do not guess numbers, dates or prices.\n"
        f"- If the facts do not contain the answer, reply exactly: \"{config.FALLBACK_ANSWER}\"\n\n"
        "## Facts\n" + facts + "\n"
    )


def estimate_cost(input_tokens: int, output_tokens: int, model: str) -> float:   # Exercise 2
    return cost_usd(model, input_tokens, output_tokens)


TRIAGE_SCHEMA = {                                         # Exercise 3
    "type": "object",
    "properties": {
        "intent": {"type": "string",
                   "enum": ["billing", "payment", "refund", "outage", "meter",
                            "moving", "tariff", "account", "other"]},
        "urgency": {"type": "string", "enum": ["low", "medium", "high"]},
        "needs_human": {"type": "boolean"},
        "account_id": {"type": ["string", "null"]},
    },
    "required": ["intent", "urgency", "needs_human", "account_id"],
    "additionalProperties": False,
}


def score_answer(answer: str, item: dict) -> bool:        # Exercise 4
    a = answer.lower().replace("’", "'")
    for group in item["must_include"]:
        if not any(option.lower() in a for option in group):
            return False
    return not any(bad.lower() in a for bad in item.get("must_not_include", []))
