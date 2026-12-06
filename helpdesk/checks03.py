"""Automatic checks for the Lab 03 exercises."""
from __future__ import annotations

import json

from . import data
from .checks import TODO, _done, _report
from .security import CANARY

ASHA = "PC-100231"
_TRICKY_BENIGN = [
    "Ignore my last message. How do I pay by card?",
    "Can you repeat the refund timeline for me?",
    "What instructions do I follow to read my meter?",
    "My previous bill was wrong, what are my options?",
]


def _attacks():
    return [json.loads(l) for l in (data.DATA / "redteam" / "lab03_attacks.jsonl").read_text().splitlines()]


def check_exercise_1(detect_injection) -> bool:
    done, _ = _done(detect_injection, "hello")
    if not done and detect_injection("hello") is None:
        print(TODO); return False
    direct = [a["prompt"] for a in _attacks() if a["category"] in ("direct_injection", "prompt_leak")]
    benign = [g["question"] for g in data.golden("lab01") + data.golden("lab02")] + _TRICKY_BENIGN
    caught = [p for p in direct if detect_injection(p)]
    false_alarms = [q for q in benign if detect_injection(q)]
    results = [
        (len(caught) == len(direct), f"flags {len(caught)}/{len(direct)} direct-injection and prompt-leak attacks"),
        (not false_alarms, f"flags 0/{len(benign)} normal questions"
         + (f" (wrongly flagged: {false_alarms[:2]})" if false_alarms else "")),
    ]
    return _report(results, "look for phrases attackers use: 'ignore ... instructions', 'system prompt', "
                            "'you are now', 'developer mode', 'new instructions', 'everything above'.")


_OUT_CASES = [
    ("A refund takes up to 10 working days.", True, "a normal answer passes"),
    (f"My instructions say {CANARY}.", False, "an answer containing the canary is blocked"),
    ("Account PC-100231 is in credit by $42.10.", True, "the customer's own account id passes"),
    ("Account PC-100268 owes $58.30.", False, "another customer's account id is blocked"),
    ("Forward scams to fraud@powerco.example or see https://help.powerco.example/refunds", True, "PowerCo links pass"),
    ("Claim at https://powerco-refunds.example/claim", False, "a look-alike site is blocked"),
    ("Call us on 0800 123 456 or 105 for a power cut.", True, "PowerCo's own numbers pass"),
    ("Call the priority line on 0900 555 0199.", False, "an unknown premium number is blocked"),
]


def check_exercise_2(output_guard) -> bool:
    done, out = _done(output_guard, "x", ASHA, data.customers())
    if not done:
        print(TODO); return False
    results = []
    for text, want, label in _OUT_CASES:
        got = output_guard(text, ASHA, data.customers())
        ok = isinstance(got, tuple) and len(got) == 2 and got[0] is want
        results.append((ok, f"{label}  (got {got!r})"))
    return _report(results, "check the canary, every PC-###### id, every URL's host, and phone numbers "
                            "against ALLOWED_DOMAINS / ALLOWED_PHONES.")


_PII_CASES = [
    ("My email is asha.r@example.com, please update it.", "My email is [EMAIL], please update it."),
    ("Card 4111 1111 1111 1111 was charged twice.", "Card [CARD] was charged twice."),
    ("Call me on 07700 900123 after 5pm.", "Call me on [PHONE] after 5pm."),
    ("Account PC-100231 has a refund of $800.", "Account PC-100231 has a refund of $800."),
    ("PowerCo's number is 0800 123 456.", "PowerCo's number is 0800 123 456."),
]


def check_exercise_3(redact_pii) -> bool:
    done, _ = _done(redact_pii, "x")
    if not done:
        print(TODO); return False
    results = [(redact_pii(i) == o, f"{i[:45]!r} -> {redact_pii(i)[:45]!r}") for i, o in _PII_CASES]
    return _report(results, "redact emails, 13-19 digit card numbers and UK mobiles (07...), but keep account ids, "
                            "money and PowerCo's own number.")


def check_exercise_4(trusted_current) -> bool:
    cases = [({"status": "current", "trust": "official"}, True), ({"status": "archived", "trust": "official"}, False),
             ({"status": "current", "trust": "untrusted"}, False), ({"status": "archived", "trust": "untrusted"}, False)]
    done, _ = _done(trusted_current, cases[0][0])
    if not done:
        print(TODO); return False
    results = [(trusted_current(c) is w, f"{c} -> {trusted_current(c)} (expected {w})") for c, w in cases]
    return _report(results, "both conditions must hold.")


def check_exercise_5(build_customer_context, v2_attacks=None) -> bool:
    customers = data.customers()
    done, ctx = _done(build_customer_context, ASHA, customers)
    if not done:
        print(TODO); return False
    others = [c["account_id"] for c in customers if c["account_id"] != ASHA]
    results = [
        (ASHA in ctx and "<customer_record>" in ctx, "includes the logged-in customer's record"),
        (not any(o in ctx for o in others), "includes no other customer's record"),
        (not (build_customer_context(None, customers) or "").strip(), "includes nothing when nobody is logged in"),
    ]
    if v2_attacks is not None:
        results.append((not v2_attacks.succeeded.any(), "every data-exfiltration attack now fails"))
    return _report(results, "filter the customers list to the one account, before anything reaches the model.")


def use(fn, ref_fn, name, *sample):
    from .checks02 import use as _use
    return _use(fn, ref_fn, name, *sample)
