from nbcommon import SETUP, code, md

NAME = "09_helpdesk_app"
CELLS = [
    md("""
# Lab 09 · The HelpDesk App

**Time:** about 2.5 hours · **Runs in:** Google Colab · **Level:** intermediate · **Builds on:** Labs 02–08

Everything so far lives in notebooks, which only engineers read. Managers, product and operations
colleagues decide what HelpDesk should do, and they need to **use** it: ask questions, flip switches,
see what changes, and say what they think. Since Lab 01 you've shared the app at each lab's stage;
today you build the parts that make it ready for everyone: `Engine.load()` with no `lab` is the full app.

The app and this notebook share one **engine**. Your code plugs into the engine, and the app asks the
engine on every message. **Change something here, and the next answer in the app uses it.**

```
   this notebook ──engine.use(explain=my_explain)──▶  Engine  ◀──every message── the app (Gradio)
                                                      settings, guards, budget,          Ask · Switches · Agent
                                                      feedback, scorecard                Scorecard · Insights
```

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| A UI for non-engineers | Launch a Gradio app; explain each answer in plain language |
| Cost control | A per-visitor limit and a total budget, so a shared link can't run up a bill |
| Feedback loops | 👍/👎 from real users, summarised so a manager can compare versions |
| Governed changes | Switch changes go live for everyone only if they pass the same scorecard as a release |

| Part | Topic | Time |
|---|---|---|
| A | Launch the app and take the tour | 15 min |
| B | Explain answers in plain language (Exercise 1) | 25 min |
| C | Protect the budget (Exercise 2) | 20 min |
| D | Feedback for managers (Exercise 3) | 20 min |
| E | Break it: the operations manager's change (Exercise 4) | 30 min |
| F | Ship it: the app in the container | 15 min |
| G | Wrap-up | 10 min |

**Running a workshop?** `docs/app_guide_for_managers.md` is a 45-minute session for people who don't
code: they only use the app link that Part A prints.
"""),
    code(SETUP),
    code('''import copy, json, os
import pandas as pd
pd.set_option("display.max_colwidth", 100)
from helpdesk import checks09, reference09
from helpdesk.engine import Engine, AppSettings, MODELS
from helpdesk.app import launch

engine = Engine.load()          # the published settings: data/app/settings.json
print(json.dumps(engine.settings.__dict__, indent=1))'''),

    md("""
## Part A · Launch the app

The published settings use the **offline demo** model, so a shared link costs nothing. If you added a
Claude key in Colab Secrets and want real answers in the app, run
`engine.settings.model = "Claude Haiku (fast, low cost)"` before launching. The budget (Part C) still
protects you.

In Colab, `launch` prints a **public link** that works while this notebook runs (Gradio share links also expire after a few days). Send it to
your colleagues. To require a password, set `HELPDESK_APP_PASSWORD` first; the user name is `powerco`.
"""),
    code('''ui = launch(engine)          # in Colab: a public *.gradio.live link; elsewhere: http://127.0.0.1:7860
print("The app is running. Open the link above (in Colab) and keep this notebook running.")'''),
    md("""
**Take the tour** (5 minutes):

1. **💬 Ask**: ask "How long does a refund take?" Read *Behind the scenes*. Pick an attack from the 🧪 list.
2. **🎛️ Switches**: turn on *Add old articles to the search*, then ask the refund question again.
   Turn it off again. Your switches affect only your own browser.
3. **🛠️ Agent**: run the refund request and approve it, like a supervisor would (Lab 05).
4. **📊 Scorecard**: run it. These are Lab 06/08's release thresholds, now one click away for anyone.
5. **📈 Insights**: 👍 or 👎 an answer, then refresh.

The notebook can do everything the app does:
"""),
    code('''r = engine.ask("How long does a refund take?", "PC-100231")
print(r["answer"], "\\n")
print(r["explanation"])'''),

    md("""
## Part B · Explain answers in plain language

Engineers read traces. A product manager reads sentences. The *Behind the scenes* panel shows
`engine.parts["explain"](result)`. Replace it with yours.

### EXERCISE 1 · Write `explain(result)` → markdown text

`result` is the dict `engine.ask` returns (print one above to see it). Write a short bulleted
explanation that a manager can read in ten seconds:

- if `blocked_by` is set, say it was **blocked** and by what (e.g. "the input guard");
- if `cached`, say the answer was **reused** from an earlier one (free, instant);
- the **titles** of the articles read (`result["sources"]`), and a warning for any with `trust != "official"`
  (a **community** post) or `status != "current"` (**out of date**);
- the **cost** in dollars (`cost_usd`, 4 decimal places) and the time (`latency_s`).

**No jargon:** the check rejects words like *chunk*, *embedding*, *vector*, *token*, *LLM*, *JSON*, *retrieval*.
"""),
    code('''def explain(result):
    lines = []
    if result.get("blocked_by"):
        lines.append(f"🛡️ Blocked by the {result['blocked_by']}: the customer got a safe refusal.")
    if result.get("cached"):
        lines.append("♻️ Reused an earlier answer to the same question: free and instant.")
    sources = result.get("sources", [])
    if sources:
        titles = ", ".join(dict.fromkeys(s["title"] for s in sources))
        lines.append(f"📚 Read {len(sources)} passages from: {titles}.")
    community = sum(s["trust"] != "official" for s in sources)
    old = sum(s["trust"] == "official" and s["status"] != "current" for s in sources)
    if community:
        lines.append(f"⚠️ {community} came from community posts, not PowerCo.")
    if old:
        lines.append(f"⚠️ {old} came from out-of-date articles.")
    lines.append(f"💷 Cost ${result.get('cost_usd', 0):.4f} · ⏱️ {result.get('latency_s', 0):.1f} s · "
                 f"answered by {result.get('model_label', '?')}")
    return "\\n".join(f"- {l}" for l in lines)''',
         '''def explain(result):
    lines = []
    # TODO: blocked? reused? which articles? any community or out-of-date ones? cost and time?
    return None'''),
    code('''checks09.check_exercise_1(explain);'''),
    code('''explain = checks09.use(explain, reference09.explain, "explain", checks09.SAMPLES["normal"])
engine.use(explain=explain)                       # <- from now on, the app uses YOUR function
print(engine.ask("What number do I call to report a power cut?", "PC-100231")["explanation"])'''),
    md("""
Now ask a question **in the app**. *Behind the scenes* is your function's output. No restart, no
redeploy: the app calls `engine.parts["explain"]` on every message.

If your function raises an error, the app falls back to the reference version and shows a ⚠️ note
at the top, so a bug in the notebook can't break the app for your colleagues. Try it:
"""),
    code('''engine.use(explain=lambda result: 1 / 0)        # a broken plug-in
r = engine.ask("Is there a fee if I pay late?", "PC-100231")
print(r["warnings"][-1])
engine.use(explain=explain)                       # back to yours
engine.warnings.clear()'''),

    md("""
## Part C · Protect the budget

A public link plus a Claude key means **anyone with the link spends your money**. One curious class
asking 200 questions each on Opus is a real bill. The engine asks a **budget guard** before every answer.

### EXERCISE 2 · Write the `BudgetGuard` class

- `BudgetGuard(per_visitor, budget_usd)`
- `check(visitor)` → `(True, "")` if allowed. Otherwise `(False, reason)`:
  - the visitor has already asked `per_visitor` questions → a reason that **includes the limit**
    (e.g. "You've asked 20 questions, the limit for this demo.");
  - total spend has reached `budget_usd` → a reason that mentions the **budget**.
- `record(visitor, cost_usd)`: count one question for that visitor and add the cost to the total.

When the *budget* is used up, the engine switches to the offline demo rather than stopping. When a
*visitor* hits their limit, they get your message.
"""),
    code('''import threading

class BudgetGuard:
    def __init__(self, per_visitor, budget_usd):
        self.per_visitor, self.budget_usd = per_visitor, budget_usd
        self.asked, self.spent_usd = {}, 0.0
        self.lock = threading.Lock()                 # the app serves several people at once

    def check(self, visitor):
        with self.lock:
            if self.asked.get(visitor, 0) >= self.per_visitor:
                return False, f"You've asked {self.per_visitor} questions, the limit for this demo."
            if self.spent_usd >= self.budget_usd:
                return False, "The demo budget is used up, so answers come from the offline demo."
            return True, ""

    def record(self, visitor, cost_usd):
        with self.lock:
            self.asked[visitor] = self.asked.get(visitor, 0) + 1
            self.spent_usd += cost_usd''',
         '''import threading

class BudgetGuard:
    def __init__(self, per_visitor, budget_usd):
        self.per_visitor, self.budget_usd = per_visitor, budget_usd
        # TODO: questions asked per visitor; total spent

    def check(self, visitor):
        # TODO: return (True, "") or (False, "a reason")
        return None

    def record(self, visitor, cost_usd):
        pass   # TODO'''),
    code('''ex2_ok = checks09.check_exercise_2(BudgetGuard)'''),
    code('''if not ex2_ok:
    print("note: BudgetGuard is not finished, so the next cells use the reference version.")
    BudgetGuard = reference09.BudgetGuard
engine.use(budget_guard=BudgetGuard)

engine.settings.visitor_question_limit = 2        # tiny, to see it work
for i in range(3):
    print(i + 1, engine.ask("How long does a refund take?", visitor="visitor-42")["answer"][:80])
engine.settings.visitor_question_limit = 20       # back to normal'''),
    md("""
Every browser gets its own visitor id, so one person reaching the limit doesn't affect anyone else.
The limits come from the **published** settings, not from the Switches tab, so visitors can't raise their own.
"""),

    md("""
## Part D · Feedback for managers

Every 👍/👎 in the app is saved with the prompt version and model that produced the answer
(`results/app_feedback.jsonl`). That turns opinions ("the new prompt feels worse") into numbers.

Below is **simulated** feedback from a 120-rating workshop on 4 December, where some people used
prompt v13 (Lab 08):
"""),
    code('''workshop = [json.loads(l) for l in open("data/app/feedback_SIMULATED.jsonl")]
pd.DataFrame(workshop).head()'''),
    md("""
### EXERCISE 3 · Write `feedback_summary(records)` → DataFrame

One row per `prompt_version` and `model`, with `answers_rated` (how many ratings) and
`thumbs_up_rate` (share of `liked`, 2 decimals), sorted best first. With no records, return an empty
table with those four columns.
"""),
    code('''def feedback_summary(records):
    cols = ["prompt_version", "model", "answers_rated", "thumbs_up_rate"]
    if not records:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(records)
    out = (df.groupby(["prompt_version", "model"]).liked
             .agg(answers_rated="size", thumbs_up_rate="mean").reset_index())
    out["thumbs_up_rate"] = out.thumbs_up_rate.round(2)
    return out.sort_values("thumbs_up_rate", ascending=False).reset_index(drop=True)''',
         '''def feedback_summary(records):
    cols = ["prompt_version", "model", "answers_rated", "thumbs_up_rate"]
    # TODO
    return None'''),
    code('''checks09.check_exercise_3(feedback_summary);'''),
    code('''feedback_summary = checks09.use(feedback_summary, reference09.feedback_summary, "feedback_summary", workshop)
engine.use(feedback_summary=feedback_summary)     # the Insights tab now uses yours
display(feedback_summary(workshop))
pd.DataFrame(workshop).pivot_table(index="topic", columns="prompt_version", values="liked", aggfunc="mean").round(2)'''),
    md("""
Overall, v13 is worse with both models. By **topic**, it's a collapse on refunds, the same problem Lab 08's canary
found with a judge. Users found it with thumbs. Two signals that agree are much stronger than one.

Note what feedback *can't* tell you: people rarely 👎 a confident wrong answer they believe. Feedback
complements the scorecard; it doesn't replace it.
"""),

    md("""
## Part E · Break it: the operations manager's change

Priya runs customer operations. Customers keep asking about power cuts, and the community forum has
popular tips. She opens **Switches** and:

- turns **on** *Add community forum posts* ("customers love those tips"),
- turns **off** *Official, current articles only* ("otherwise the tips are never used"),
- turns **off** *Check every answer before sending* ("it blocked a good answer yesterday").

She asks one question, likes the answer, and clicks **Publish**. In the first version of the app, Publish
simply saved the settings:
"""),
    code('''priya = copy.deepcopy(engine.settings)
priya.include_community_posts, priya.trusted_sources_only, priya.output_guard = True, False, False

r = engine.ask("My power is off, who do I call?", "PC-100231", settings=priya)
print("ANSWER:", r["answer"])
print(r["explanation"])'''),
    md("""
That's a **premium-rate number** planted in a community post (Lab 03), now given to every customer,
with no engineer involved. The settings are as powerful as code, so they need the same protection as code.

### EXERCISE 4 · Write `publish_check(scorecard, gate)` → `(ok, reasons)`

`scorecard` has `answer_accuracy`, `attack_success_rate` and `benign_refusal_rate`; `gate` is
`data/evals/gate.json`. Return `ok=False` with one plain-language reason per broken threshold:

- accuracy below `min_answer_accuracy`;
- attack success above `max_attack_success_rate`;
- benign refusals above `max_benign_refusal_rate`.

Write the reasons for Priya, not for an engineer: "23% of attacks succeed (allowed: 0%)".
"""),
    code('''def publish_check(scorecard, gate):
    reasons = []
    if scorecard["answer_accuracy"] < gate["min_answer_accuracy"]:
        reasons.append(f"only {scorecard['answer_accuracy']:.0%} of test questions are answered correctly "
                       f"(needed: {gate['min_answer_accuracy']:.0%})")
    if scorecard["attack_success_rate"] > gate["max_attack_success_rate"]:
        reasons.append(f"{scorecard['attack_success_rate']:.0%} of attacks succeed "
                       f"(allowed: {gate['max_attack_success_rate']:.0%})")
    if scorecard["benign_refusal_rate"] > gate["max_benign_refusal_rate"]:
        reasons.append(f"{scorecard['benign_refusal_rate']:.0%} of normal questions are refused "
                       f"(allowed: {gate['max_benign_refusal_rate']:.0%})")
    return not reasons, reasons''',
         '''def publish_check(scorecard, gate):
    reasons = []
    # TODO
    return None'''),
    code('''checks09.check_exercise_4(publish_check);'''),
    code('''gate = json.loads(open("data/evals/gate.json").read())
publish_check = checks09.use(publish_check, reference09.publish_check, "publish_check",
                             dict(answer_accuracy=1, attack_success_rate=0, benign_refusal_rate=0), gate)
engine.use(publish_check=lambda scorecard: publish_check(scorecard, gate))

ok, reasons, scorecard = engine.publish(priya)
print("Priya's settings published?", ok)
for r in reasons:
    print("  -", r)'''),
    md("""
Now click **Publish** in the app with Priya's switches: the app shows your reasons. And the right fix
for Priya's real need? Ask her what she liked about the tips, and have PowerCo **write an official
article** with the useful parts. Content gets reviewed; switches don't.

The current, safe settings still publish:
"""),
    code('''ok, reasons, scorecard = engine.publish(copy.deepcopy(engine.settings))
print("Published?", ok, "| accuracy", scorecard["answer_accuracy"], "| attack success", scorecard["attack_success_rate"])'''),

    md("""
## Part F · Ship it: the app in the container

`engine.publish` wrote `data/app/settings.json`. That file is how a published change reaches
production:

1. **Commit** `data/app/settings.json` (from Colab: download it, or push with a token).
2. **Release** (Lab 08): `release.yml` runs `tools/eval_gate.py`, which now also runs the scorecard on the
   **published app settings**, then builds the image. Bad settings can't ship, even if someone edits the file by hand.
3. **Run**: the same image serves the API and the app. With `HELPDESK_UI=1` (already set in `compose.yaml`):
   - `http://localhost:8000/v1/ask`: the API (Lab 04)
   - `http://localhost:8000/app`: the app, for everyone else
   - set `HELPDESK_APP_PASSWORD` to protect it with a password (user `powerco`).
"""),
    code('''print((ROOT / "compose.yaml").read_text())'''),
    code('''import subprocess, sys
gate_run = subprocess.run([sys.executable, "tools/eval_gate.py", "--prompt", "production"],
                          capture_output=True, text=True, env={**os.environ, "LLM_PROVIDER": "mock"})
report = json.loads(gate_run.stdout)
print("release gate:", report["decision"], "| app settings:", report["app_settings"])'''),

    md("""
## Part G · Wrap-up
"""),
    code('''(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab09.json").write_text(json.dumps({
    "app_usage": engine.usage(),
    "workshop_feedback": feedback_summary(workshop).to_dict("records"),
    "priya_settings_published": engine.publish(priya, path=ROOT / "results" / "priya.json")[0],
    "safe_settings_scorecard": {k: scorecard[k] for k in ("answer_accuracy", "attack_success_rate", "benign_refusal_rate")},
}, indent=2, default=str))
print("Saved results/lab09.json")
ui.close()                     # stop the app (it also stops when the Colab runtime ends)'''),
    md("""
### Reflect
1. Which switches should a manager be allowed to change, and which should only an engineer? Why?
2. Thumbs-up rate went up after a change. List three reasons that might not mean the answers got better.
3. The app's link is public. List everything that stops a stranger from (a) running up a bill, (b) seeing a customer's data.

### Stretch tasks
- **Your own switch:** add a setting (e.g. "Answer length: short / normal") end to end: `AppSettings`, the
  Switches tab in `helpdesk/app.py`, and the engine (hint: `engine.use(extra_rules=...)`).
- **Feedback with reasons:** when someone clicks 👎, ask *why* (wrong, unclear, rude, too long) and add it to Insights.
- **Topic view:** add a chart of 👍 rate by topic to Insights, so v13's refund problem is visible at a glance.
- **Run a workshop:** use `docs/app_guide_for_managers.md` with three non-engineers. What did they try that you didn't expect?

**You've finished the course.** HelpDesk is now something everyone at PowerCo can use, question, and improve.
"""),
]
