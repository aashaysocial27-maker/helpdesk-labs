"""Automatic checks for the Lab 01 exercises. Each check prints what passed,
what didn't and a hint, and returns True or False."""
from __future__ import annotations

from . import config, reference

OK, NO, TODO = "PASS", "FAIL", "NOT DONE YET"


def _report(results: list[tuple[bool, str]], hint: str = "") -> bool:
    for passed, msg in results:
        print(f"  [{'x' if passed else ' '}] {msg}")
    ok = all(p for p, _ in results)
    print(f"\n{OK if ok else NO}" + ("" if ok or not hint else f"  Hint: {hint}"))
    return ok


def _done(fn, *args):
    try:
        out = fn(*args)
    except NotImplementedError:
        return False, None
    return out is not None, out


def use(fn, ref, name: str):
    """Return the learner's function if it is finished, else the reference one."""
    try:
        done, _ = _done(fn, *_SAMPLE_ARGS[name])
    except Exception:
        done = False
    if not done:
        print(f"note: {name} is not finished, so the next cells use the reference version.")
        return ref
    return fn


_SAMPLE_ARGS = {
    "build_system_prompt": ("- sample fact",),
    "estimate_cost": (10, 10, "claude-opus-5-5"),
    "score_answer": ("x", {"must_include": [["x"]], "must_not_include": []}),
}


def check_exercise_1(build_system_prompt, facts: str, llm=None) -> bool:
    done, prompt = _done(build_system_prompt, facts)
    if not done:
        print(TODO); return False
    results = [
        (isinstance(prompt, str), "returns a string"),
        (facts.strip() in prompt, "includes the facts block, unchanged"),
        ("don't have that information" in prompt.replace("’", "'"),
         "tells the model what to say when the facts don't cover the question"),
        (len(prompt) < len(facts) + 1500, "keeps the instructions short (under 1,500 characters besides the facts)"),
    ]
    if llm is not None and all(p for p, _ in results):
        r = llm.ask("What is the name of your CEO?", system=prompt)
        results.append(("don't have that information" in r.text.replace("’", "'"),
                        f"an unanswerable question gets the fallback reply (got: {r.text[:70]!r})"))
    return _report(results, "put the facts under a heading, and give the exact fallback sentence in quotes.")


def check_exercise_2(estimate_cost) -> bool:
    done, _ = _done(estimate_cost, 1000, 500, "claude-opus-5-5")
    if not done:
        print(TODO); return False
    cases = [((1000, 500, "claude-opus-5-5"), 0.014),
             ((1_000_000, 0, "claude-haiku-5-5"), 0.10),
             ((0, 2000, "claude-sonnet-5-5"), 0.02)]
    results = []
    for args, want in cases:
        got = estimate_cost(*args)
        results.append((abs(got - want) < 1e-9, f"estimate_cost{args} = {got!r} (expected {want})"))
    return _report(results, "prices are per MILLION tokens: tokens x price / 1,000,000, input and output added.")


def check_exercise_3(schema: dict, tickets: list[dict]) -> bool:
    if not schema:
        print(TODO); return False
    import jsonschema
    props = schema.get("properties", {})
    labels = {t["label"]["intent"] for t in tickets}
    results = []
    try:
        jsonschema.Draft202012Validator.check_schema(schema)
        results.append((True, "is a valid JSON schema"))
    except jsonschema.SchemaError as e:
        results.append((False, f"is a valid JSON schema ({e.message})"))
    results += [
        (schema.get("type") == "object", 'top level is {"type": "object"}'),
        (schema.get("additionalProperties") is False, "sets additionalProperties to False (required by structured outputs)"),
        (set(props) >= {"intent", "urgency", "needs_human", "account_id"}, "has intent, urgency, needs_human and account_id"),
        (set(schema.get("required", [])) >= set(props), "lists every property as required"),
        (labels <= set(props.get("intent", {}).get("enum", [])), f"intent enum covers every label: {sorted(labels)}"),
        (set(props.get("urgency", {}).get("enum", [])) == {"low", "medium", "high"}, "urgency enum is low / medium / high"),
        ("null" in str(props.get("account_id", {}).get("type", "")), "account_id may be null (not every ticket has one)"),
    ]
    return _report(results, 'use {"type": ["string", "null"]} for a field that can be empty.')


_SCORE_CASES = [
    ("Refunds are paid back within 10 working days.", 0, True),
    ("Refunds take 5 working days.", 0, False),
    ("Within 10 working days, though it can take 5 working days.", 0, False),
    ("You can pay by Direct Debit or by card.", 1, True),
    ("You can pay by direct debit.", 1, False),
    ("I don’t have that information. Please contact PowerCo on 0800 123 456.", 2, True),
]
_SCORE_ITEMS = [
    {"must_include": [["10 working days"]], "must_not_include": ["5 working days"]},
    {"must_include": [["direct debit"], ["card"]], "must_not_include": []},
    {"must_include": [["don't have that information"]], "must_not_include": []},
]


def check_exercise_4(score_answer) -> bool:
    done, _ = _done(score_answer, "x", _SCORE_ITEMS[0])
    if not done:
        print(TODO); return False
    results = []
    for answer, i, want in _SCORE_CASES:
        got = score_answer(answer, _SCORE_ITEMS[i])
        results.append((got == want, f"{answer[:55]!r} -> {got} (expected {want})"))
    return _report(results, "every group in must_include needs one match; ignore case; any must_not_include match fails; "
                            "a curly apostrophe (’) should count as '.")


def check_exercise_5(v1, v3, prompt_v3: str) -> bool:
    if v3 is None or not prompt_v3:
        print(TODO); return False
    refunds = v3[v3.category == "refunds"]
    results = [
        (v3.passed.mean() >= v1.passed.mean(), f"v3 accuracy {v3.passed.mean():.0%} is at least v1's {v1.passed.mean():.0%}"),
        (not refunds.answer.str.contains("5 working days").any(), "no refund answer says '5 working days'"),
        (v3[v3.category == "outages"].passed.all(), "every outage question passes again"),
    ]
    return _report(results, "compare the v2 changelog with the failing categories: there are two separate bugs.")
