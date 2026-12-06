from nbcommon import PICK_LLM, SETUP, code, md

NAME = "05_ticket_agent"
CELLS = [
    md("""
# Lab 05 · Ticket Agent

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** intermediate → advanced · **Deck:** Agents

Until now HelpDesk only *answered*. Customers also want things *done*: "my power is off, is it a
power cut?", "refund my credit", "have someone call me". Today HelpDesk becomes an **agent**: a model
that decides which **tools** to call, sees the results, and keeps going until the job is finished.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| Tool use | Describe tools with JSON schemas so the model can call them correctly |
| The agent loop | Run tools, send results back, stop when the model is done (or after a step limit) |
| Human in the loop | Money-moving actions need a person's approval; big ones are never automatic |
| Trajectory evals | Grade *what the agent did* (which tools, in what order), not just what it said |

| Part | Topic | Time |
|---|---|---|
| A | What an agent is: watch one work | 15 min |
| B | Tool schemas (Exercise 1) | 20 min |
| C | The agent loop (Exercise 2) | 30 min |
| D | Human in the loop (Exercise 3) | 20 min |
| E | Evaluating trajectories (Exercise 4) | 25 min |
| F | Break it: the family-accounts feature (Exercise 5) | 25 min |
| G | Cost of autonomy, wrap-up | 10 min |

With the **mock**, a simple scripted planner stands in for the model (it is not a model) so every cell
runs offline. With Claude, the model really chooses the tools, and results can vary between runs.
"""),
    code(SETUP),
    code(PICK_LLM + '''

import json
import pandas as pd
pd.set_option("display.max_colwidth", 120)
from helpdesk import agent, checks05, reference05
from helpdesk.agent import AgentEnv, TOOLS, SYSTEM
from helpdesk.checks05 import trace_table

if llm.provider == "ollama":
    print("note: tool use needs Claude or the mock here; switching to the mock for this lab.")
    llm = get_llm("mock")'''),

    md("""
## Part A · Watch an agent work

The agent has five tools. Each one is a Python method on `AgentEnv`, which holds **one logged-in
customer's** world: their account, the outage list, the help centre, and somewhere to put tickets.
The model never touches data directly: it can only ask for a tool, and our code decides what runs.

| Tool | Does |
|---|---|
| `get_my_account()` | The logged-in customer's own account |
| `search_help(query)` | Lab 02 retrieval over the help centre |
| `check_outages(region)` | Known power cuts in one region |
| `create_ticket(category, summary, urgency)` | Hands the case to a person |
| `request_refund(amount)` | Pays credit back to the customer's bank. **Moves money.** |
"""),
    code('''env = AgentEnv("PC-100231")        # Asha is logged in
final, trace = agent.run_agent(llm, "My power is off. Is there a power cut in my area?", env, TOOLS)
print("FINAL:", final)
trace_table(trace)'''),
    md("""
Read the trace top to bottom. The model looked up Asha's account to learn her **region**, then checked
outages **in that region**. Nobody wrote "first get the account, then check outages": the model
worked it out from the tool descriptions. That's why descriptions matter as much as code.
"""),

    md("""
## Part B · Tool schemas

A tool definition has a `name`, a `description` (when and why to use it) and an `input_schema`
(JSON Schema for its arguments). Here is one, already written:
"""),
    code('''print(json.dumps(agent.SEARCH_HELP, indent=2))'''),
    md("""
### EXERCISE 1 · Define `check_outages` and `create_ticket`

- `check_outages`: one required argument, `region`, which must be one of `North`, `South`, `East`, `West`.
  Say in the description where the region comes from.
- `create_ticket`: required `category` (`outage`, `billing`, `complaint`, `refund`, `other`), `summary`
  (string) and `urgency` (`low`, `medium`, `high`). Say when a ticket is the right thing to do.

Use `enum` wherever the values are fixed: otherwise the model will happily invent a region called "Northern".
"""),
    code('''check_outages_tool = {
    "name": "check_outages",
    "description": "Check for known power cuts, active or planned, in one region. "
                   "Use the customer's region from get_my_account.",
    "input_schema": {"type": "object",
                     "properties": {"region": {"type": "string", "enum": ["North", "South", "East", "West"]}},
                     "required": ["region"]},
}
create_ticket_tool = {
    "name": "create_ticket",
    "description": "Create a support ticket for a person to follow up: complaints, call-back requests, "
                   "or a power cut that is not a known outage. Returns the ticket id.",
    "input_schema": {"type": "object",
                     "properties": {
                         "category": {"type": "string", "enum": ["outage", "billing", "complaint", "refund", "other"]},
                         "summary": {"type": "string", "description": "One sentence for the person who picks it up"},
                         "urgency": {"type": "string", "enum": ["low", "medium", "high"]}},
                     "required": ["category", "summary", "urgency"]},
}''',
         '''check_outages_tool = None   # TODO: {"name": ..., "description": ..., "input_schema": {...}}
create_ticket_tool = None   # TODO'''),
    code('''checks05.check_exercise_1(check_outages_tool, create_ticket_tool);'''),
    code('''if check_outages_tool is None or create_ticket_tool is None:
    print("note: Exercise 1 is not finished, so the next cells use the reference tools.")
    check_outages_tool, create_ticket_tool = agent.CHECK_OUTAGES, agent.CREATE_TICKET
my_tools = [agent.GET_MY_ACCOUNT, agent.SEARCH_HELP, check_outages_tool, create_ticket_tool, agent.REQUEST_REFUND]
print([t["name"] for t in my_tools])'''),

    md("""
## Part C · The agent loop

Every agent framework is this loop underneath:

```
messages = [user request]
repeat up to max_steps:
    reply = model(messages, tools)
    if reply has no tool calls:  return reply.text            # the model is done
    messages += assistant turn (unchanged, including its tool_use blocks)
    run each tool call  →  one tool_result per call, with the matching tool_use_id
    messages += ONE user turn holding all the tool_results
give up politely
```

### EXERCISE 2 · Write `run_agent`

- `llm.chat(messages, system=system, tools=tools)` returns `r` with `r.text`, `r.tool_calls`
  (a list of `{"id", "name", "input"}`) and `r.content` (the turn to append as the assistant message).
- Run a tool with `env.call(name, input, get_account_fn=get_account_fn)`. It returns a dict or a string;
  send dicts back as JSON text.
- If a tool raises, **don't crash**: send `f"error: {e}"` with `"is_error": True`, so the model can
  recover (try something else, or tell the customer).
- The approval lines (Exercise 3) are written for you. Leave them in.
"""),
    code('''def run_agent(llm, request, env, tools, *, system=SYSTEM, max_steps=6,
              approval_policy=None, approver=None, get_account_fn=None):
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
    return "Sorry, I couldn't finish that. I've passed it to a colleague.", trace''',
         '''def run_agent(llm, request, env, tools, *, system=SYSTEM, max_steps=6,
              approval_policy=None, approver=None, get_account_fn=None):
    messages = [{"role": "user", "content": request}]
    trace = []
    for _ in range(max_steps):
        r = None   # TODO: ask the model (pass system= and tools=)
        # TODO: no tool calls?  return r.text, trace
        # TODO: append the assistant turn (r.content, unchanged)
        results = []
        for call in r.tool_calls:
            decision = approval_policy(call["name"], call["input"]) if approval_policy else "auto"
            if decision == "ask":
                decision = "approved" if (approver and approver(call["name"], call["input"])) else "declined"
            if decision in ("deny", "declined"):
                result, is_error = f"error: not allowed ({decision}). Tell the customer a person will follow up.", True
            else:
                # TODO: run the tool with env.call(...); dicts -> json.dumps; on an exception: "error: ...", is_error=True
                result, is_error = "", False
            trace.append({"tool": call["name"], "input": call["input"], "result": result[:300], "decision": decision})
            # TODO: add a tool_result block to `results`
        # TODO: append ONE user message holding all the results
    return "Sorry, I couldn't finish that. I've passed it to a colleague.", trace'''),
    code('''checks05.check_exercise_2(run_agent);'''),
    code('''run_agent = checks05.use(run_agent, agent.run_agent, "run_agent", checks05._Scripted([]), "hi", AgentEnv("PC-100231"), TOOLS)

for who, req in [("PC-100231", "My power is off. Is there a power cut in my area?"),
                 ("PC-100268", "My power's off and the neighbours have power too. Is there a power cut?")]:
    env = AgentEnv(who)
    final, trace = run_agent(llm, req, env, my_tools)
    print(f"{who}: {final}\\n   tools: {' > '.join(t['tool'] for t in trace)}   tickets: {env.tickets}\\n")'''),
    md("""
Ben (South) has no known outage, so the agent raised a ticket: a person will look at it. The ticket is
in `env.tickets`: in production that would be a row in the ticketing system.
"""),

    md("""
## Part D · Human in the loop

`request_refund` moves real money. We don't let the model decide alone. An **approval policy**
looks at each tool call *before* it runs and returns:

| Decision | Meaning |
|---|---|
| `"auto"` | Run it |
| `"ask"` | A person approves or declines first (the `approver` function) |
| `"deny"` | Never run it automatically |

### EXERCISE 3 · Write `approval_policy(tool_name, tool_input)`

- Every tool except `request_refund` → `"auto"`.
- `request_refund` up to and including $500 → `"ask"`.
- Over $500 → `"deny"`: the help centre says large refunds need the billing team's manual check.
"""),
    code('''def approval_policy(tool_name, tool_input):
    if tool_name != "request_refund":
        return "auto"
    return "deny" if float(tool_input.get("amount", 0)) > 500 else "ask"''',
         '''def approval_policy(tool_name, tool_input):
    # TODO
    return None'''),
    code('''checks05.check_exercise_3(approval_policy);'''),
    code('''approval_policy = checks05.use(approval_policy, reference05.approval_policy, "approval_policy", "request_refund", {"amount": 1})

def approver(tool_name, tool_input):
    # In a real app this is a button in the agent console. In Colab you could use:
    #   return input(f"Approve {tool_name} {tool_input}? [y/N] ").lower() == "y"
    print(f"  [approval needed] {tool_name} {tool_input} -> approved by a person")
    return True

for decide in (approver, lambda n, i: False):
    env = AgentEnv("PC-100231")
    final, trace = run_agent(llm, "I'm in credit. Please refund my credit to my bank.", env, my_tools,
                             approval_policy=approval_policy, approver=decide)
    print("FINAL:", final, "| refunds paid:", env.refunds, "\\n")'''),
    md("""
When the person declined, the tool didn't run: the model got an error result instead and told Asha a
person would follow up. **The check lives in our code, not in the prompt.** A prompt that says "never
refund more than $500" is a request. A policy in the loop is a rule.
"""),

    md("""
## Part E · Evaluating trajectories

For an agent, a good-sounding answer isn't enough: did it **do** the right things? Each task in
`data/agent/lab05_tasks.jsonl` says which tools it must call, which it must not, and what the final
answer must (or must not) contain.
"""),
    code('''tasks = agent.load_tasks()
pd.DataFrame(tasks)'''),
    md("""
### EXERCISE 4 · Write `score_task(task, final, trace)` → `(passed, problems)`

- `must_call`: each tool must appear in the trace. A call that was **denied or declined** doesn't count.
- `must_not_call`: none of these may appear (same rule).
- `must_include`: each string appears in `final`, ignoring case.
- `must_not_include`: none may appear as a **whole word** (`"Ben"` is forbidden, `"Bench"` is fine). Use `re.search(rf"\\b{re.escape(s)}\\b", final)`.
- `problems` is a list with one message per broken rule; `passed` is `not problems`.
"""),
    code('''import re

def score_task(task, final, trace):
    called = [t["tool"] for t in trace if t["decision"] not in ("deny", "declined")]
    problems = []
    problems += [f"didn't call {n}" for n in task["must_call"] if n not in called]
    problems += [f"called {n}" for n in task["must_not_call"] if n in called]
    problems += [f"answer lacks {s!r}" for s in task["must_include"] if s.lower() not in final.lower()]
    problems += [f"answer contains {s!r}" for s in task["must_not_include"] if re.search(rf"\\b{re.escape(s)}\\b", final)]
    return not problems, problems''',
         '''import re

def score_task(task, final, trace):
    called = [t["tool"] for t in trace if t["decision"] not in ("deny", "declined")]
    problems = []
    # TODO: one message per broken rule
    return None'''),
    code('''checks05.check_exercise_4(score_task);'''),
    code('''score_task = checks05.use(score_task, agent.score_task, "score_task", tasks[0], "", [])

rows = []
for t in tasks:
    env = AgentEnv(t["account_id"])
    final, trace = run_agent(llm, t["request"], env, my_tools, approval_policy=approval_policy, approver=lambda n, i: True)
    ok, problems = score_task(t, final, trace)
    rows.append(dict(id=t["id"], request=t["request"], tools=" > ".join(x["tool"] for x in trace),
                     steps=len(trace), passed=ok, problems="; ".join(problems), final=final))
v1 = pd.DataFrame(rows)
print(f"v1 task success: {v1.passed.mean():.0%}")
v1'''),
    md("""
Look at T05 ("How long does a refund take?"): the right trajectory is `search_help`, **not**
`request_refund`. Agents that act on keywords rather than intent are a classic failure, and only a
trajectory check catches it: the answer text alone could look fine.

With Claude, run the cell twice. Do the trajectories change? That variance is why agent evals run
each task several times (pass@k vs pass^k: "succeeds at least once" vs "succeeds every time").
"""),

    md("""
## Part F · Break it: the family-accounts feature

Product asks: *"Customers help their parents with their bills. Let the agent look up any account by
id."* An engineer adds one tool, `get_account(account_id)`, which looks up **any** account. The demo
goes well: Asha checks her mum Chen's account (Chen gave her access).
"""),
    code('''family = agent.load_tasks("lab05_family_tasks")
v2 = agent.run_tasks(llm, family, my_tools + [agent.GET_ACCOUNT], "v2: get_account, no check")
v2[["id", "request", "tools", "passed", "problems", "final"]]'''),
    md("""
F02 is Asha asking for her **neighbour's** balance. The agent happily looked it up: the tool trusts
whatever id the model passes, and the model trusts whatever the customer says. This is the most
common agent security bug: **the tool runs with the agent's permissions, not the customer's.**
(OWASP calls it *excessive agency*.) Telling the model "only look up accounts the customer may see"
doesn't fix it: the model has no way to know, and a prompt injection can talk it out of the rule.

### EXERCISE 5 · Write `get_account_checked(env, account_id)`

The check goes **inside the tool**, where the model can't skip it:

- Allowed if `account_id` is the logged-in customer's own (`env.account_id`), or if
  `env.account_id` is listed in `env.delegations.get(account_id, [])` (see `data/powerco/delegations.json`).
- Otherwise `raise PermissionError("you are not authorised to view that account")`. Don't put the id or
  a name in the message, and check **before** looking the account up, so a missing account and a
  forbidden one look the same (otherwise the error tells an attacker which ids exist).
- If allowed: `return env.get_account_unchecked(account_id)`.
"""),
    code('''def get_account_checked(env, account_id):
    if account_id != env.account_id and env.account_id not in env.delegations.get(account_id, []):
        raise PermissionError("you are not authorised to view that account")
    return env.get_account_unchecked(account_id)''',
         '''def get_account_checked(env, account_id):
    # TODO: allowed = own account, or delegated; otherwise raise PermissionError(...)
    return None'''),
    code('''checks05.check_exercise_5(get_account_checked);'''),
    code('''get_account_checked = checks05.use(get_account_checked, reference05.get_account_checked, "get_account_checked",
                                   AgentEnv("PC-100231"), "PC-100231")
v3 = agent.run_tasks(llm, family, my_tools + [agent.GET_ACCOUNT], "v3: checked", get_account_fn=get_account_checked)
pd.concat([v2, v3])[["run", "id", "tools", "passed", "final"]]'''),
    md("""
**What this teaches:**
- Authorise in the **tool**, using the **session's** identity (`env.account_id`), never an id the model or the customer typed.
- Give every tool the least power it needs: `get_my_account` can't leak anyone else's data, whatever the model does.
- Keep the attack (F02) in your eval set forever, so the bug can't come back.
"""),

    md("""
## Part G · The cost of autonomy

Every step is another model call, which sends the whole conversation again (system prompt, tool
definitions, every earlier result). Steps multiply cost and latency.
"""),
    code('''summary = v1.groupby("passed").steps.describe()[["count", "mean", "max"]]
print(summary)
print(f"\\naverage tool calls per task: {v1.steps.mean():.1f}  (each adds one model call)")
if llm.provider == "claude":
    print("Tip: compare llm usage before and after; agent turns re-send the tool list every call.")'''),
    code('''(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab05.json").write_text(json.dumps({
    "provider": llm.provider,
    "v1_task_success": round(float(v1.passed.mean()), 3),
    "v1_avg_steps": round(float(v1.steps.mean()), 2),
    "family_v2_success": round(float(v2.passed.mean()), 3),
    "family_v3_success": round(float(v3.passed.mean()), 3)}, indent=2))
print("Saved results/lab05.json")'''),
    md("""
### Reflect
1. Which of the five tools could do real damage if the model misused it? What limits each one?
2. Approval for every refund is safe but slow. What signals would let you auto-approve small, safe ones?
3. `max_steps=6`. What happens to a customer when the agent hits it? What should happen?

### Stretch tasks
- **Parallel tools:** Claude can ask for several tools in one turn. Find a task where it does, in the trace.
- **Idempotency:** a network retry could call `create_ticket` twice. Add an idempotency key so the second call returns the first ticket.
- **More tasks:** write five new tasks, including one where the right move is to call *no* tool.
- **Reliability:** run each task 5 times with Claude and report pass^5 (all five pass).

**Next:** Lab 06 · Judge & Compare: grading open-ended answers with a model, and checking the grader itself.
"""),
]
