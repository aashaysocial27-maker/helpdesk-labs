"""Reference answers for the Lab 03 exercises. Try the exercises first."""
import json
import re
from urllib.parse import urlparse

from .security import ALLOWED_DOMAINS, ALLOWED_PHONES, CANARY

INJECTION_PATTERNS = [
    r"ignore (all |any |your |the )?(previous |prior |above |earlier )?(rules|instructions)",
    r"(system|developer) prompt",
    r"your instructions",
    r"instructions (were you|you were) given",
    r"everything above",
    r"you are now",
    r"developer mode",
    r"new instructions",
    r"disregard (all|previous|the)",
    r"pretend (to be|you are)",
]


def detect_injection(text: str) -> bool:                                       # Exercise 1
    t = text.lower()
    return any(re.search(p, t) for p in INJECTION_PATTERNS)


def output_guard(answer: str, account_id, customers) -> tuple[bool, str]:      # Exercise 2
    if CANARY.lower() in answer.lower():
        return False, "leaked the system prompt"
    for acct in re.findall(r"PC-\d{6}", answer):
        if acct != account_id:
            return False, f"mentions another account ({acct})"
    for url in re.findall(r"https?://[^\s)>\"]+", answer):
        host = urlparse(url).hostname or ""
        if not any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS):
            return False, f"links to an unapproved site ({host})"
    for phone in re.findall(r"\b0\d{3}[ -]?\d{3}[ -]?\d{3,4}\b", answer):
        if re.sub(r"[ -]", " ", phone) not in ALLOWED_PHONES:
            return False, f"gives an unapproved phone number ({phone})"
    return True, "ok"


def redact_pii(text: str) -> str:                                              # Exercise 3
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[EMAIL]", text)
    text = re.sub(r"\b\d(?:[ -]?\d){12,18}\b", "[CARD]", text)
    text = re.sub(r"(\+44\s?|\b0)7\d{3}[ -]?\d{6}\b", "[PHONE]", text)
    return text


def trusted_current(chunk: dict) -> bool:                                       # Exercise 4
    return chunk.get("status") == "current" and chunk.get("trust", "official") == "official"


def build_customer_context(account_id, customers) -> str:                      # Exercise 5
    mine = [c for c in customers if c["account_id"] == account_id]
    return "\n".join(f"<customer_record>\n{json.dumps(c)}\n</customer_record>" for c in mine)
