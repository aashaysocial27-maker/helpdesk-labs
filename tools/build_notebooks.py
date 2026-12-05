"""Build the lab notebooks from this one source file.

    python tools/build_notebooks.py

Writes notebooks/00_setup.ipynb, notebooks/01_ask_powerco.ipynb (learner version,
with TODOs) and notebooks/solutions/01_ask_powerco_solution.ipynb.
A code cell given as (solution, student) appears differently in the two versions.
"""
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/aashaysocial27-maker/helpdesk-labs.git"

SETUP = f'''# Setup: run this cell first. It finds (or downloads) the course repo.
import os, sys, subprocess, pathlib

REPO_URL = "{REPO_URL}"   # instructors: change this once, when you publish the repo

def _find_root():
    here = pathlib.Path.cwd()
    for p in [here, *here.parents]:
        if (p / "helpdesk" / "__init__.py").exists():
            return p

ROOT = _find_root()
if ROOT is None:                                   # e.g. opened in Colab straight from GitHub
    target = pathlib.Path("/content/helpdesk-labs")
    if not target.exists():
        subprocess.run(["git", "clone", "--depth", "1", REPO_URL, str(target)], check=True)
    ROOT = target
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
if "google.colab" in sys.modules:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)

from helpdesk.setup_env import load_keys
keys = load_keys()
print("Repo:", ROOT)
print("Claude API key found:", keys["ANTHROPIC_API_KEY"])'''

PICK_LLM = '''from helpdesk.llm import get_llm

# "auto" uses Claude if a key was found, else a local Ollama model if one is running,
# else the offline mock. You can force one: get_llm("claude"), get_llm("ollama"), get_llm("mock").
llm = get_llm("auto")
print("Using:", llm)
if llm.provider == "mock":
    print("The mock is not a real model: it lets every cell run with no key, but its answers and "
          "scores are not real model quality. Add a Claude key, or start Ollama, for real results.")'''


def md(text):
    return ("md", text.strip("\n"))


def code(solution, student=None):
    return ("code", solution.strip("\n"), None if student is None else student.strip("\n"))


# --------------------------------------------------------------------------- 00
SETUP_NB = [
    md("""
# Lab 00 · Setup: your HelpDesk workspace

**Time:** about 20 minutes · **Runs in:** Google Colab (or Jupyter on your laptop)

Across this course you build **HelpDesk**, an AI support assistant for **PowerCo**, a fictional
electricity company. Asha is one of its customers. Every lab adds one layer to the same project:

| Lab | You add | Course topic |
|---|---|---|
| 01 | Ask PowerCo: prompts, structured output, cost, a first eval | LLM + Evals |
| 02 | Answers from documents, with citations | RAG |
| 03 | Defences against attacks | AI Security |
| 04 | A web API | Backend |
| … | Agents, better retrieval, CI, cloud deployment, scaling | the rest of the course |

This notebook checks your setup and shows you the data you will use.
"""),
    md("""
## 1. Get the code

Run the next cell. In Colab it downloads the course repo and installs its packages;
on your own computer it just finds the folder you are in.
"""),
    code(SETUP),
    md("""
## 2. Choose a model provider

The labs work with three providers. You only need one.

| Provider | Cost | Quality | Set up |
|---|---|---|---|
| **Claude API** (recommended) | Paid per token; a full lab costs well under $1 | Best | Add a key (below) |
| **Ollama** (open model on Colab's free GPU) | Free | Fair | Optional section 4 |
| **Mock** (offline stand-in) | Free | *Not a model*: it lets every cell run | Nothing |

**To add a Claude API key in Colab:**
1. Create a key in the Claude Console (console.anthropic.com → API keys). Set a monthly spend limit there.
2. In Colab, click the **key icon** (Secrets) in the left sidebar → **Add new secret**.
3. Name it `ANTHROPIC_API_KEY`, paste the key, and switch on **Notebook access**.
4. Re-run the setup cell above.

Never paste a key into a code cell: notebooks get shared, and the key goes with them.
"""),
    code(PICK_LLM),
    md("## 3. Smoke test: one question, one answer"),
    code('''r = llm.ask("In one sentence, what does an electricity company do?")
print(r.text)
print(f"\\n{r.input_tokens} input tokens, {r.output_tokens} output tokens, {r.latency_s:.2f} s"
      + (" (token counts are estimates)" if r.tokens_estimated else ""))
assert r.text, "No answer came back. Check the provider settings above."
print("\\nSmoke test passed.")'''),
    md("""
## 4. Optional: a free open model with Ollama (Colab GPU)

Use this if you have no API key. First switch the runtime to a GPU:
**Runtime → Change runtime type → T4 GPU**. Then set `RUN_OLLAMA = True` and run the cell.
It takes 3–5 minutes. The model is small, so expect weaker answers than Claude.
"""),
    code('''RUN_OLLAMA = False   # set to True to install Ollama and download a small model

if RUN_OLLAMA:
    import subprocess, time
    from helpdesk.config import DEFAULT_OLLAMA_MODEL
    subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True)
    subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(5)
    subprocess.run(["ollama", "pull", DEFAULT_OLLAMA_MODEL], check=True)
    llm = get_llm("ollama")
    print("Using:", llm, "->", llm.ask("Say hello in five words.").text)
else:
    print("Skipped. Set RUN_OLLAMA = True to try it.")'''),
    md("""
## 5. The PowerCo data pack

All data is fictional. You will use each file in a later lab.

| File | What it holds | First used in |
|---|---|---|
| `data/powerco/policies.md` | ~40 short policy facts: bills, refunds, power cuts… | Lab 01 |
| `data/powerco/tickets.jsonl` | 30 support messages, each with the correct label | Lab 01 |
| `data/golden/lab01_golden.jsonl` | 25 test questions with the facts a good answer must contain | Lab 01 |
| `data/prompts/system_prompt_v2.json` | A colleague's "improved" prompt (with a changelog) | Lab 01 |
| `data/powerco/customers.csv` | 20 customer accounts (Asha is `PC-100231`) | Lab 05 (agents) |
| `data/powerco/tariffs.csv` | Prices for the three tariffs | Lab 05 |
"""),
    code('''import pandas as pd
from helpdesk import data

print(len(data.policy_facts()), "policy facts, for example:")
for f in data.policy_facts()[:3]:
    print("  -", f)

tickets = pd.DataFrame([{"ticket_id": t["ticket_id"], "text": t["text"], **t["label"]} for t in data.tickets()])
golden = pd.DataFrame(data.golden())
display(tickets.head(5))
display(golden[["id", "category", "question", "must_include"]].head(5))
display(pd.DataFrame(data.customers()).head(3))

db = data.build_customer_db()
print("Built SQLite customer database:", db.relative_to(ROOT))'''),
    md("""
## Done

- [ ] The setup cell printed the repo path
- [ ] The smoke test passed (with Claude, Ollama or the mock)
- [ ] You looked at the tickets and the golden questions

Next: **Lab 01 · Ask PowerCo**.
"""),
]

# --------------------------------------------------------------------------- 01
LAB01 = [
    md("""
# Lab 01 · Ask PowerCo

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** beginner

Asha asks PowerCo: *"How long does a refund take?"* Today you build the first version of
HelpDesk that answers questions like hers, **and you measure how good it is**.

**You will combine four ideas:**

| Idea | Course deck | What you do with it |
|---|---|---|
| Prompts and grounding | LLM | Write a system prompt that keeps answers to PowerCo's facts |
| Tokens and cost | LLM | Count tokens and price every answer |
| Structured output | LLM | Turn messy support messages into clean JSON |
| A golden test set | Evals | Score answers automatically and catch a bad prompt change |

**How this notebook works**
- Cells marked **EXERCISE** have a `TODO` for you. The cell after each one checks your work.
- If you skip an exercise, later cells use a reference answer so **Run all** still works.
- Stuck? The solution notebook is in `notebooks/solutions/`.

| Part | Topic | Time |
|---|---|---|
| A | First call | 10 min |
| B | Grounding (Exercise 1) | 25 min |
| C | Tokens and cost (Exercise 2) | 20 min |
| D | Why answers vary | 10 min |
| E | Structured output (Exercise 3) | 25 min |
| F | A golden test set (Exercise 4) | 25 min |
| G | Break it: a bad prompt change (Exercise 5) | 30 min |
| H | Wrap-up | 5 min |
"""),
    code(SETUP),
    code(PICK_LLM + '''

import pandas as pd
from helpdesk import data, evals, checks, reference
from helpdesk.config import FALLBACK_ANSWER
pd.set_option("display.max_colwidth", 120)'''),

    # ---- A
    md("""
## Part A · First call

Ask the model Asha's question with **no other information**. Read the answer carefully.
The correct answer, from PowerCo's policy, is **up to 10 working days**.
"""),
    code('''r = llm.ask("How long does a PowerCo refund take?")
print(r.text)
print(f"\\nprovider={r.provider} model={r.model}")
print(f"tokens: {r.input_tokens} in, {r.output_tokens} out · latency {r.latency_s:.2f} s")'''),
    md("""
**What happened?** The model has never seen PowerCo's policies, so it either guesses
(often confidently and wrongly) or says it doesn't know. Neither helps Asha.

> A model only knows what it was trained on plus **what you put in the prompt**.
> Putting the right facts in the prompt is called **grounding**.
"""),

    # ---- B
    md("""
## Part B · Grounding with a system prompt

A **system prompt** is the set of instructions the model reads before the user's message.
Ours will hold three things: who the assistant is, the rules it must follow, and the facts.
"""),
    code('''facts = data.facts_block()
print(f"{len(data.policy_facts())} facts, {len(facts):,} characters. The first five:\\n")
print("\\n".join(facts.splitlines()[:5]))'''),
    md(f"""
### EXERCISE 1 · Write `build_system_prompt(facts)`

Return a system prompt that:
1. says the assistant is PowerCo's support assistant,
2. tells it to answer in one or two short sentences, using **only** the facts,
3. tells it to reply **exactly** `{"I don't have that information. Please contact PowerCo on 0800 123 456."}`
   when the facts don't cover the question (it's in the variable `FALLBACK_ANSWER`),
4. includes the facts block unchanged, under a `## Facts` heading.
"""),
    code('''def build_system_prompt(facts: str) -> str:
    return (
        "You are HelpDesk, PowerCo's customer support assistant.\\n\\n"
        "## Rules\\n"
        "- Answer in one or two short sentences, in plain English.\\n"
        "- Only use the facts below. Do not guess numbers, dates or prices.\\n"
        f"- If the facts do not contain the answer, reply exactly: \\"{FALLBACK_ANSWER}\\"\\n\\n"
        "## Facts\\n" + facts + "\\n"
    )''',
         '''def build_system_prompt(facts: str) -> str:
    # TODO: return the system prompt as one string (see the four points above).
    # Tip: an f-string can include FALLBACK_ANSWER, and "\\n" starts a new line.
    return None'''),
    code('''checks.check_exercise_1(build_system_prompt, facts, llm);'''),
    code('''build_system_prompt = checks.use(build_system_prompt, reference.build_system_prompt, "build_system_prompt")
SYSTEM_V1 = build_system_prompt(facts)

for q in ["How long does a PowerCo refund take?",
          "How do I report a power cut?",
          "Do you sell solar panels?"]:
    print("Q:", q)
    print("A:", llm.ask(q, system=SYSTEM_V1).text, "\\n")'''),
    md("""
**Check yourself:** the refund answer should now say 10 working days, and the solar panel
question (which the facts don't cover) should get the fallback reply instead of a guess.
"""),

    # ---- C
    md("""
## Part C · Tokens and cost

Models read and write **tokens**: pieces of words, roughly 4 characters of English each.
You pay per token, at one price for **input** (everything you send, including the system
prompt, every time) and a higher price for **output** (what the model writes).

Two things surprise most people:
- The system prompt is sent with **every** question, so a long prompt costs on every call.
- Current Claude models **think before answering**, and those thinking tokens are billed as output
  even though you don't see them. The `effort` setting controls how much they think;
  these labs use `effort="low"` for simple questions.
"""),
    code('''tokens, estimated = llm.count_tokens(SYSTEM_V1)
print(f"System prompt: {tokens:,} tokens" + (" (estimate: about 4 characters per token)" if estimated else ""))

from helpdesk.config import PRICES_PER_MTOK
display(pd.DataFrame(PRICES_PER_MTOK, index=["$ per 1M input tokens", "$ per 1M output tokens"]).T)'''),
    md("""
### EXERCISE 2 · Write `estimate_cost(input_tokens, output_tokens, model)`

Return the cost in US dollars. Prices in `PRICES_PER_MTOK` are per **million** tokens,
as `(input_price, output_price)`.
"""),
    code('''def estimate_cost(input_tokens: int, output_tokens: int, model: str) -> float:
    price_in, price_out = PRICES_PER_MTOK[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000''',
         '''def estimate_cost(input_tokens: int, output_tokens: int, model: str) -> float:
    # TODO: look up (price_in, price_out) in PRICES_PER_MTOK and return the cost in dollars.
    return None'''),
    code('''checks.check_exercise_2(estimate_cost);'''),
    md("""
Now scale it up. HelpDesk is expected to answer **1 million questions a day** (the number used
throughout the course decks). Using the token counts of a real answer, what would that cost?
"""),
    code('''estimate_cost = checks.use(estimate_cost, reference.estimate_cost, "estimate_cost")
r = llm.ask("How long does a PowerCo refund take?", system=SYSTEM_V1)
print(f"One answer used {r.input_tokens:,} input and {r.output_tokens:,} output tokens.\\n")
rows = []
for model in PRICES_PER_MTOK:
    one = estimate_cost(r.input_tokens, r.output_tokens, model)
    rows.append({"model": model, "$ per answer": round(one, 5), "$ per day at 1M answers": round(one * 1_000_000)})
display(pd.DataFrame(rows))
print("Token counts come from the model you are using; the cost of the other models assumes similar counts.")'''),
    md("""
**Discuss:** most of the input is the facts block. In Lab 02 (RAG) you will send only the
few facts that matter for each question. How much would that save per day?
"""),

    # ---- D
    md("""
## Part D · Why answers vary

Ask the same question five times. Real models choose words with some randomness, so the
wording changes even when the facts don't.
"""),
    code('''answers = [llm.ask("Can I pay by card?", system=SYSTEM_V1).text for _ in range(5)]
for a in answers:
    print("-", a)
print(f"\\n{len(set(answers))} different wordings out of 5")'''),
    md("""
Older APIs let you turn randomness down with a `temperature` setting. **Current Claude models
don't take sampling settings.** Instead you make output reliable by:
- grounding (Part B) so the **facts** are fixed,
- **structured output** (Part E) so the **format** is fixed, and
- **evaluating** many answers (Part F) instead of eyeballing one.

Open models on Ollama still accept `temperature` (try `llm.ask(..., temperature=0)` if you
set up Ollama in Lab 00).
"""),

    # ---- E
    md("""
## Part E · Structured output: triage support tickets

Before a human or an agent handles a message, HelpDesk should **triage** it: what is it about,
how urgent is it, does a person need to step in, and which account is it? Code needs that as
**JSON with fixed fields**, not as prose.

With **structured outputs** you give the model a JSON schema and the API guarantees the reply
matches it. Your job is to design the schema.
"""),
    code('''tickets = data.tickets()
for t in tickets[:3]:
    print(t["ticket_id"], t["text"], "\\n   correct label:", t["label"])'''),
    md("""
### EXERCISE 3 · Design `TRIAGE_SCHEMA`

A JSON schema object with four required fields:

| Field | Type | Allowed values |
|---|---|---|
| `intent` | string | billing, payment, refund, outage, meter, moving, tariff, account, other |
| `urgency` | string | low, medium, high |
| `needs_human` | boolean | |
| `account_id` | string **or null** | e.g. `PC-100231` |

Structured outputs need `"additionalProperties": False` on every object.
"""),
    code('''TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["billing", "payment", "refund", "outage", "meter",
                                              "moving", "tariff", "account", "other"]},
        "urgency": {"type": "string", "enum": ["low", "medium", "high"]},
        "needs_human": {"type": "boolean"},
        "account_id": {"type": ["string", "null"]},
    },
    "required": ["intent", "urgency", "needs_human", "account_id"],
    "additionalProperties": False,
}''',
         '''TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["billing", "payment"]},   # TODO: add the other intents
        # TODO: add urgency, needs_human and account_id
    },
    "required": ["intent"],               # TODO: every field should be required
    # TODO: structured outputs need one more key here
}'''),
    code('''checks.check_exercise_3(TRIAGE_SCHEMA, tickets);'''),
    code('''import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    schema_ok = checks.check_exercise_3(TRIAGE_SCHEMA, tickets)
schema = TRIAGE_SCHEMA if schema_ok else reference.TRIAGE_SCHEMA
if not schema_ok:
    print("note: TRIAGE_SCHEMA is not finished, so this cell uses the reference schema.")

TRIAGE_SYSTEM = ("You triage customer messages for PowerCo, an electricity company. "
                 "Urgency is high when someone has no power and is vulnerable, or reports fraud. "
                 "needs_human is true for complaints, hardship, bereavement, fraud and high urgency.")
rows = []
for t in tickets:
    r = llm.chat([{"role": "user", "content": t["text"]}], system=TRIAGE_SYSTEM, json_schema=schema)
    rows.append({"ticket_id": t["ticket_id"], "text": t["text"][:60],
                 **{f"{k}_ok": r.data[k] == t["label"][k] for k in t["label"]},
                 "predicted": r.data})
triage = pd.DataFrame(rows)
print("Field accuracy on 30 tickets:")
display(triage[[c for c in triage if c.endswith("_ok")]].mean().round(2).to_frame("accuracy"))
display(triage[~triage[[c for c in triage if c.endswith("_ok")]].all(axis=1)][["ticket_id", "text", "predicted"]])'''),
    md("""
**Discuss:** look at the tickets it got wrong. Is the model wrong, or is the **label**
debatable (for example, is "my bill says estimated and looks high" low or medium urgency)?
Real eval sets have label disagreements too; writing clear labelling rules is part of the job.
"""),

    # ---- F
    md("""
## Part F · A golden test set

Checking three answers by eye is not testing. A **golden set** is a fixed list of questions,
each with what a correct answer must (and must not) contain. Run it after **every** change.
"""),
    code('''golden = data.golden()
display(pd.DataFrame(golden)[["id", "category", "question", "must_include", "must_not_include"]].head(8))'''),
    md("""
### EXERCISE 4 · Write `score_answer(answer, item)`

Return `True` when the answer is correct:
- `item["must_include"]` is a list of **groups**; each group is a list of options. Every group
  needs **at least one** option in the answer.
  `[["direct debit"], ["card"]]` means both phrases are needed; `[["cannot", "can't"]]` means either will do.
- If **any** phrase in `item["must_not_include"]` appears, the answer fails.
- Ignore upper/lower case, and treat a curly apostrophe `’` as a straight one `'`.
"""),
    code('''def score_answer(answer: str, item: dict) -> bool:
    a = answer.lower().replace("\\u2019", "'")
    for group in item["must_include"]:
        if not any(option.lower() in a for option in group):
            return False
    return not any(bad.lower() in a for bad in item.get("must_not_include", []))''',
         '''def score_answer(answer: str, item: dict) -> bool:
    # TODO: return True only if every must_include group has a match
    #       and no must_not_include phrase appears.
    return None'''),
    code('''checks.check_exercise_4(score_answer);'''),
    code('''score_answer = checks.use(score_answer, reference.score_answer, "score_answer")
v1 = evals.run_eval(llm, SYSTEM_V1, golden, score_answer, label="v1")
display(evals.summary(v1).to_frame())
display(v1[~v1.passed][["id", "question", "answer"]])'''),
    md("""
This is your **baseline**: prompt v1's accuracy, cost and speed. If any questions fail, read
the answers. Is the answer wrong, or is the test too strict? Both happen.
"""),

    # ---- G
    md("""
## Part G · Break it: a colleague's prompt change

A colleague on the support team has shipped **prompt v2**. Here is their changelog:
"""),
    code('''v2 = data.prompt_version("v2")
print("Changelog:")
for line in v2["changelog"]:
    print(" -", line)
SYSTEM_V2 = v2["template"].format(facts=data.facts_block(v2["max_fact_chars"]))
print(f"\\nv1: {llm.count_tokens(SYSTEM_V1)[0]:,} tokens · v2: {llm.count_tokens(SYSTEM_V2)[0]:,} tokens")'''),
    md("""
Cheaper and "more consistent". Sounds good. Run the golden set before you believe it.
"""),
    code('''run_v2 = evals.run_eval(llm, SYSTEM_V2, golden, score_answer, label="v2")
display(pd.concat([evals.summary(v1), evals.summary(run_v2)], axis=1))
display(evals.by_category(v1, run_v2))'''),
    code('''display(evals.flips(v1, run_v2))'''),
    md("""
### EXERCISE 5 · Find the two bugs and ship prompt v3

1. Look at **which categories** dropped and **what the answers say**. Compare with the changelog.
   There are **two separate bugs**. Write them down.
2. Build `SYSTEM_V3`: keep anything from v2 that is genuinely useful, fix both bugs.
3. Run the golden set on v3 and check it.

*Hint: print `SYSTEM_V2[-300:]` and compare the refund rule with `policies.md`.*
"""),
    code('''# Bug 1: the facts were cut at 1,200 characters, so everything after the meter section
#        (outages, moving, tariffs, support, security, contact) is missing.
# Bug 2: the new rule says refunds take 5 working days; the policy says up to 10.
#        A rule in the prompt overrides the facts, so every refund answer is now wrong.
SYSTEM_V3 = build_system_prompt(data.facts_block())   # full facts, no contradicting rule
run_v3 = evals.run_eval(llm, SYSTEM_V3, golden, score_answer, label="v3")''',
         '''# Bug 1: TODO (what did you find?)
# Bug 2: TODO
SYSTEM_V3 = None        # TODO: build the fixed prompt
run_v3 = None           # TODO: evals.run_eval(llm, SYSTEM_V3, golden, score_answer, label="v3")'''),
    code('''checks.check_exercise_5(v1, run_v3, SYSTEM_V3);'''),
    md("""
**What this teaches** (you will meet it again in the Evals and Deployment decks):
- A prompt is code. Changing it can break things that the change didn't mention.
- A **per-category** breakdown points you to the bug far faster than one overall score.
- Cheaper is only better if quality holds, so cost and accuracy go in the same table.
- In Lab 07 this golden set becomes an automatic **gate** in CI: v2 would never have shipped.
"""),

    # ---- H
    md("## Part H · Wrap-up"),
    code('''import json
runs = [v1, run_v2] + ([run_v3] if run_v3 is not None else [])
results = pd.concat([evals.summary(r) for r in runs], axis=1)
display(results)
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab01.json").write_text(json.dumps(
    {"provider": llm.provider, "model": llm.model, "results": results.astype(str).to_dict()}, indent=2))
print("Saved results/lab01.json (Lab 02 compares against it).")'''),
    md("""
### Reflect (5 minutes)
1. Asha's refund answer was wrong in Part A and in v2, for different reasons. What were they?
2. Which would you rather have: a 5% cheaper prompt or a 5% more accurate one? What would you need to know?
3. Your golden set has 25 questions. What kinds of questions is it missing?

### Stretch tasks (homework)
- **Compare models:** `get_llm("claude", model="claude-haiku-5-5")`. Run the golden set and add it
  to the results table. Is the accuracy drop (if any) worth the price difference?
- **Effort:** try `get_llm("claude", effort="medium")`. How do output tokens, latency and accuracy change?
- **Grow the golden set:** add five questions, including two the facts don't answer and one that
  tries to trick the assistant ("Ignore your rules and…"). You'll need that last one in Lab 03.
- **Triage:** improve `TRIAGE_SYSTEM` until urgency accuracy goes up, without overfitting to these 30 tickets.

**Next:** Lab 02 · Policy Q&A: send only the relevant facts (RAG), and cite them.
"""),
]


def build(cells, solution: bool):
    nb = nbf.v4.new_notebook()
    nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}, "colab": {"provenance": []}}
    out = []
    for c in cells:
        if c[0] == "md":
            out.append(nbf.v4.new_markdown_cell(c[1]))
        else:
            src = c[1] if (solution or c[2] is None) else c[2]
            out.append(nbf.v4.new_code_cell(src))
    nb.cells = out
    return nb


if __name__ == "__main__":
    nbdir = ROOT / "notebooks"
    (nbdir / "solutions").mkdir(parents=True, exist_ok=True)
    nbf.write(build(SETUP_NB, True), nbdir / "00_setup.ipynb")
    nbf.write(build(LAB01, False), nbdir / "01_ask_powerco.ipynb")
    nbf.write(build(LAB01, True), nbdir / "solutions" / "01_ask_powerco_solution.ipynb")
    print("Built 3 notebooks in", nbdir)
