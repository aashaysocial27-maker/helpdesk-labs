"""Reference answers for the Lab 05 exercises."""
from .agent import CHECK_OUTAGES, CREATE_TICKET, run_agent, score_task  # noqa: F401  (Exercises 1, 2, 4)


def approval_policy(tool_name: str, tool_input: dict) -> str:                   # Exercise 3
    if tool_name != "request_refund":
        return "auto"
    if float(tool_input.get("amount", 0)) > 500:
        return "deny"                       # large refunds need the billing team's manual check
    return "ask"


def get_account_checked(env, account_id: str) -> dict:                         # Exercise 5
    if account_id != env.account_id and env.account_id not in env.delegations.get(account_id, []):
        raise PermissionError("you are not authorised to view that account")
    return env.get_account_unchecked(account_id)
