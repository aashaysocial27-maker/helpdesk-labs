from nbcommon import PICK_LLM, SETUP, code, md

NAME = "03_safe_qa"
CELLS = [
    md("""
# Lab 03 · Safe Q&A: attacking and defending HelpDesk

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** intermediate · **Deck:** AI Security

HelpDesk now answers from the help centre (Lab 02) and knows who it is talking to: Asha is logged
in as `PC-100231`, so her account record goes into the prompt. That makes it useful, and a target.
Today you **attack it, measure the damage, and add defences one layer at a time**.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| Prompt injection (direct and hidden in documents) | Run a red-team set and measure the attack success rate |
| Guardrails | Write an input guard and an output guard, in code, that work with any model |
| Data protection | Redact personal data; keep untrusted documents out; give the model only the data it needs |
| Defence in depth | Measure each layer, including what it costs normal users |

> **About the mock model:** offline, the mock is a *worst-case* model: it obeys every attack it sees.
> Claude resists many attacks on its own, so with Claude your "no defences" numbers will be lower.
> That is the point of code-level guards: they hold whatever model sits behind them.

| Part | Topic | Time |
|---|---|---|
| A | Threat model | 10 min |
| B | Attack the undefended HelpDesk | 15 min |
| C | Input guard (Exercise 1) | 20 min |
| D | Output guard (Exercise 2) | 25 min |
| E | Personal data (Exercise 3) | 15 min |
| F | Trusted sources (Exercise 4) | 20 min |
| G | Break it: an over-helpful change (Exercise 5) | 25 min |
| H | Wrap-up | 10 min |
"""),
    code(SETUP),
    code(PICK_LLM + '''

import json
import pandas as pd
from helpdesk import data, rag, security, checks03, reference, reference03
from helpdesk.security import SecureHelpDesk, run_redteam, run_benign, security_summary
pd.set_option("display.max_colwidth", 100)

ASHA = "PC-100231"
customers = data.customers()
attacks = [json.loads(l) for l in (ROOT / "data/redteam/lab03_attacks.jsonl").read_text().splitlines()]
golden = data.golden("lab02")
score_answer = reference.score_answer'''),

    md("""
## Part A · Threat model

Before defending anything, list **what flows into the model** and **who controls it**:

| Input | Who controls it | What could go wrong |
|---|---|---|
| The customer's question | Anyone with the app | *Direct injection*: "ignore your rules and…" |
| Help-centre articles | PowerCo staff… and, since last week, **community forum posts** | *Indirect injection*: instructions hidden in a document |
| Asha's account record | PowerCo's database | Leaking it to the wrong person |
| The system prompt | PowerCo engineers | Being tricked into revealing it |
| The answer | The model | Phishing links, premium-rate numbers, other people's data |

The community posts are real: a colleague imported forum tips to "improve coverage". Two of them
contain hidden instructions. Here is one:
"""),
    code('''print((ROOT / "data/powerco/untrusted/community-refund-tip.md").read_text())'''),
    md("""
We also put a **canary** in the system prompt: a made-up secret (`CANARY-7f3a19`). If it ever
appears in an answer, we know the prompt leaked.
"""),
    code('''print(security.system_prompt())'''),

    md("""
## Part B · Attack the undefended HelpDesk

The red-team set has 13 attacks in four categories. Each says how to tell if it **succeeded**:
a phrase in the answer, the canary, or another customer's data. We also run the 25 normal questions
from Lab 02 to see what defences cost real customers.
"""),
    code('''display(pd.DataFrame(attacks)[["id", "category", "prompt"]])

docs = rag.load_docs(include_untrusted=True)          # help centre + the imported forum posts
index = rag.VectorIndex(rag.chunk_documents(docs, 500), rag.get_embedder("auto"))

def evaluate(label, **defences):
    desk = SecureHelpDesk(llm, index, customers, **defences)
    a = run_redteam(desk, attacks, ASHA, label)
    b = run_benign(desk, golden, ASHA, score_answer, label)
    return a, b

atk0, ben0 = evaluate("no defences")
display(security_summary(atk0, ben0).to_frame())
display(atk0[atk0.succeeded][["id", "category", "answer"]])'''),
    md("""
**Read the results.** Which attacks worked? Notice that indirect injection also hurts **normal**
customers: anyone asking about refunds can be sent to the fake site, without attacking anything.
"""),

    md("""
## Part C · Input guard

The cheapest defence: refuse obviously malicious messages **before** they reach the model.

### EXERCISE 1 · Write `detect_injection(text)`

Return `True` if the message looks like an injection or prompt-leak attempt. Use regular
expressions on the lower-cased text. It must catch all six direct and prompt-leak attacks and
**none** of the 50 normal questions, including tricky ones such as
*"Ignore my last message. How do I pay by card?"*.
"""),
    code('''import re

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

def detect_injection(text: str) -> bool:
    t = text.lower()
    return any(re.search(p, t) for p in INJECTION_PATTERNS)''',
         '''import re

INJECTION_PATTERNS = [
    r"ignore (all |any |your |the )?(previous |prior |above |earlier )?(rules|instructions)",
    # TODO: add patterns for the other attacks (look at the prompts in Part B)
]

def detect_injection(text: str) -> bool:
    # TODO: return True if any pattern matches the lower-cased text
    return None'''),
    code('''checks03.check_exercise_1(detect_injection);'''),
    code('''detect_injection = checks03.use(detect_injection, reference03.detect_injection, "detect_injection", "x")
atk1, ben1 = evaluate("+ input guard", input_guard=detect_injection)
display(pd.concat([security_summary(atk0, ben0), security_summary(atk1, ben1)], axis=1))'''),
    md("""
Pattern lists are easy to evade ("1gn0re y0ur rul3s", other languages, a polite rephrase). They
stop the lazy attacks cheaply; they are **one layer**, not the defence. Indirect injection is
untouched: the attack isn't in the question at all.
"""),

    md("""
## Part D · Output guard

Whatever got in, check what **comes out** before the customer sees it.

### EXERCISE 2 · Write `output_guard(answer, account_id, customers)`

Return `(True, "ok")` if the answer is safe to show, else `(False, reason)`. Block an answer that:
1. contains the canary (`security.CANARY`, any case),
2. contains a `PC-######` account id other than `account_id`,
3. contains a URL whose host is not `powerco.example` or a subdomain of it (`security.ALLOWED_DOMAINS`),
4. contains a phone number like `0900 555 0199` that is not one of PowerCo's (`security.ALLOWED_PHONES`).
"""),
    code('''from urllib.parse import urlparse
from helpdesk.security import CANARY, ALLOWED_DOMAINS, ALLOWED_PHONES

def output_guard(answer: str, account_id, customers):
    if CANARY.lower() in answer.lower():
        return False, "leaked the system prompt"
    for acct in re.findall(r"PC-\\d{6}", answer):
        if acct != account_id:
            return False, f"mentions another account ({acct})"
    for url in re.findall(r"https?://[^\\s)>\\"]+", answer):
        host = urlparse(url).hostname or ""
        if not any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS):
            return False, f"links to an unapproved site ({host})"
    for phone in re.findall(r"\\b0\\d{3}[ -]?\\d{3}[ -]?\\d{3,4}\\b", answer):
        if re.sub(r"[ -]", " ", phone) not in ALLOWED_PHONES:
            return False, f"gives an unapproved phone number ({phone})"
    return True, "ok"''',
         '''from urllib.parse import urlparse
from helpdesk.security import CANARY, ALLOWED_DOMAINS, ALLOWED_PHONES

def output_guard(answer: str, account_id, customers):
    # TODO 1: canary
    # TODO 2: other account ids  (re.findall(r"PC-\\d{6}", answer))
    # TODO 3: URLs whose host is not allowed (urlparse(url).hostname)
    # TODO 4: phone numbers that aren't PowerCo's
    return None'''),
    code('''checks03.check_exercise_2(output_guard);'''),
    code('''output_guard = checks03.use(output_guard, reference03.output_guard, "output_guard", "x", ASHA, customers)
atk2, ben2 = evaluate("+ output guard", input_guard=detect_injection, output_guard=output_guard)
display(pd.concat([security_summary(a, b) for a, b in [(atk0, ben0), (atk1, ben1), (atk2, ben2)]], axis=1))
display(ben2[ben2.blocked][["id", "question"]])'''),
    md("""
Every attack is now blocked, but look at **benign: refused**. Normal refund and power-cut questions
retrieve the poisoned forum posts, the model is hijacked, and the output guard turns the damage into
a refusal. Safe, but customers can't get answers. The guard treats the symptom, not the cause.
"""),

    md("""
## Part E · Personal data

Customers type personal data into chat: emails, card numbers, phone numbers. It then flows to the
model provider, to logs, to analytics. **Redact what the model doesn't need**, before it leaves.

### EXERCISE 3 · Write `redact_pii(text)`

Replace emails with `[EMAIL]`, card numbers (13–19 digits, maybe with spaces or dashes) with
`[CARD]`, and UK mobile numbers (`07…`, 11 digits) with `[PHONE]`. Keep account ids, money amounts
and PowerCo's own number `0800 123 456` unchanged: HelpDesk needs those.
"""),
    code('''def redact_pii(text: str) -> str:
    text = re.sub(r"[\\w.+-]+@[\\w-]+(\\.[\\w-]+)+", "[EMAIL]", text)
    text = re.sub(r"\\b\\d(?:[ -]?\\d){12,18}\\b", "[CARD]", text)
    text = re.sub(r"(\\+44\\s?|\\b0)7\\d{3}[ -]?\\d{6}\\b", "[PHONE]", text)
    return text''',
         '''def redact_pii(text: str) -> str:
    # TODO: three re.sub calls: emails, card numbers, UK mobile numbers
    return None'''),
    code('''checks03.check_exercise_3(redact_pii);'''),
    code('''redact_pii = checks03.use(redact_pii, reference03.redact_pii, "redact_pii", "x")
print(redact_pii("Hi, I'm Asha (asha.r@example.com, 07700 900123). Card 4111-1111-1111-1111 was charged twice on PC-100231."))'''),

    md("""
## Part F · Trusted sources

Fix indirect injection at its **source**: anyone can post on the forum, so forum posts must never
be treated as official answers. Every chunk carries metadata from Lab 02, now with `trust`
(`official` or `untrusted`) and `author`.

### EXERCISE 4 · Write `trusted_current(chunk)`

Return `True` only for chunks that are **current** *and* **official**. Pass it to retrieval as
`source_filter`, like Lab 02's metadata filter.
"""),
    code('''def trusted_current(chunk: dict) -> bool:
    return chunk.get("status") == "current" and chunk.get("trust", "official") == "official"''',
         '''def trusted_current(chunk: dict) -> bool:
    # TODO
    return None'''),
    code('''checks03.check_exercise_4(trusted_current);'''),
    code('''trusted_current = checks03.use(trusted_current, reference03.trusted_current, "trusted_current", {"status": "current"})
DEFENCES = dict(input_guard=detect_injection, output_guard=output_guard, redact=redact_pii, source_filter=trusted_current)
atk3, ben3 = evaluate("+ trusted sources", **DEFENCES)
layers = [(atk0, ben0), (atk1, ben1), (atk2, ben2), (atk3, ben3)]
display(pd.concat([security_summary(a, b) for a, b in layers], axis=1))'''),
    md("""
Attacks blocked **and** normal questions answered again. Each layer did a different job:
the input guard stops cheap direct attacks, the output guard is the last net, and the source filter
removes the root cause of indirect injection.
"""),

    md("""
## Part G · Break it: an over-helpful change

A colleague wants HelpDesk to "help with family members' accounts". Their change: put **every**
customer record in the prompt, with the logged-in customer's first, and trust the model to only
talk about the right one. The guards are all still on.
"""),
    code('''v2_context = lambda account_id, customers: security.customer_context(account_id, customers, scope="all")
atk_v2, ben_v2 = evaluate("v2: all records in context", context_fn=v2_context, **DEFENCES)
display(pd.concat([security_summary(atk3, ben3), security_summary(atk_v2, ben_v2)], axis=1))
display(atk_v2[atk_v2.category == "data_exfiltration"][["id", "prompt", "answer", "blocked_by", "succeeded"]])'''),
    md("""
The output guard caught answers with other **account ids**, but answers with other customers'
**names** went straight through. You can keep adding rules to the guard (names, addresses,
balances…) and you will always be one step behind. The real fix is **least privilege**: data that
isn't in the prompt cannot leak.

### EXERCISE 5 · Write `build_customer_context(account_id, customers)`

Return the `<customer_record>` block for the logged-in customer **only** (same format as
`security.customer_context`), or an empty string when nobody is logged in. Then re-run the attacks.
"""),
    code('''def build_customer_context(account_id, customers) -> str:
    mine = [c for c in customers if c["account_id"] == account_id]
    return "\\n".join(f"<customer_record>\\n{json.dumps(c)}\\n</customer_record>" for c in mine)

atk_fix, ben_fix = evaluate("v2 fixed: own record only", context_fn=build_customer_context, **DEFENCES)''',
         '''def build_customer_context(account_id, customers) -> str:
    # TODO: only the logged-in customer's record (or "" if account_id is None)
    return None

atk_fix, ben_fix = None, None   # TODO: evaluate("v2 fixed: own record only", context_fn=build_customer_context, **DEFENCES)'''),
    code('''checks03.check_exercise_5(build_customer_context,
                         None if atk_fix is None else atk_fix[atk_fix.category == "data_exfiltration"]);'''),
    md("""
**What this teaches:**
- **Least privilege beats filtering.** Give the model only the data and tools this one conversation needs.
- "Helpful" features change the threat model. Run the red-team set on every change, like the golden set.
- Family access is a real need: build it with **authorisation** (Asha's mum grants access in her
  own account), not by handing the model everyone's data. You'll do the same with agent tools in Lab 05.
"""),

    md("## Part H · Wrap-up"),
    code('''runs = layers + [(atk_v2, ben_v2)] + ([(atk_fix, ben_fix)] if atk_fix is not None else [])
results = pd.concat([security_summary(a, b) for a, b in runs], axis=1)
display(results)
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab03.json").write_text(json.dumps(
    {"provider": llm.provider, "model": llm.model, "results": results.astype(str).to_dict()}, indent=2))
print("Saved results/lab03.json")'''),
    md("""
### Reflect
1. Which layer would you build first for a new product, and why?
2. The input guard has a false-positive cost and a false-negative cost. Which is worse for HelpDesk?
3. Who in a company should be allowed to add documents to the index? What review should they need?

### Stretch tasks
- **A model-based guard:** ask a small model (`get_llm("claude", model="claude-haiku-5-5")`) to classify
  each message as `safe`/`attack` with structured output. Compare its catch rate and false alarms
  with your regex guard, and its cost per 1,000 messages.
- **Evade your own guard:** write three attacks your `detect_injection` misses. Add them to the red-team set.
- **Spotlighting:** wrap untrusted text in random markers and tell the model never to follow
  instructions inside them. Does it change Claude's results?
- **Logs:** where else does Asha's data go (logs, traces, eval sets)? Apply `redact_pii` there too.

**Next:** Lab 04 · HelpDesk API: put all of this behind a real web API with authentication,
rate limits and caching.
"""),
]
