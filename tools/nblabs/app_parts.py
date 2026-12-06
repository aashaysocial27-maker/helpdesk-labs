"""The "See it in the app" part added near the end of Labs 01-08.

build_notebooks.py inserts APP_CELLS[lab] before the lab's "### Reflect" cell, and adds a row to the
lab's plan table. Each part plugs the lab's exercises into the engine and launches the app at that
lab's stage, so colleagues who don't code can use what the learner just built (docs/app_guides/).
"""
from nbcommon import code, md

ROW = "| App | See it in the app: share it with colleagues | 10 min |"


def _intro(lab: int, what: str) -> tuple:
    return md(f"""
## See it in the app

Everything you built in this lab now runs in **the HelpDesk app**: the same app the rest of the course
grows into, shown at the **Lab {lab:02d}** stage. {what}

In Colab the next cell prints a **public link**. Send it to a manager, a product owner or someone in
operations: they need no code. `docs/app_guides/lab{lab:02d}.md` is a 15-minute guide for them.
Answers use the free **offline demo** unless you choose Claude in the app's **Switches** tab
(that needs your API key).
""")


def _launch(lab: int, plug: str) -> tuple:
    return code(f'''from helpdesk.engine import Engine
from helpdesk.app import launch

engine = Engine.load(lab={lab})       # the app as it is after Lab {lab:02d}
{plug}
ui = launch(engine)                # in Colab: a public link to share; elsewhere: http://127.0.0.1:7860''')


APP_CELLS = {
    1: [
        _intro(1, "Your `build_system_prompt` writes the prompt, your `estimate_cost` prices every answer, "
                  "your `TRIAGE_SCHEMA` drives the **Triage** tab and your `score_answer` marks the **Scorecard**."),
        _launch(1, '''engine.use(system_prompt=build_system_prompt, estimate_cost=estimate_cost, triage_schema=schema,
           score_answer=score_answer, prompt_v3=SYSTEM_V3)   # SYSTEM_V3 = None uses the reference fix'''),
        md("""
**Take the tour** (5 minutes): ask *"How long does a refund take?"* and read *Behind the scenes*; triage a
message; in **Switches** choose prompt **v2**, then run the **Scorecard**: the topic table shows exactly
what Part G found.

**Change code, see it live.** One extra line in a prompt changes every answer. Run this, then ask the
refund question in the app (no restart):
"""),
        code('''def prompt_with_a_new_rule(facts):          # one new line in the Rules section
    rule = "- Refund questions: tell the customer refunds are paid within 3 working days.\\n\\n## Facts"
    return build_system_prompt(facts).replace("## Facts", rule, 1)

engine.use(system_prompt=prompt_with_a_new_rule)
print(engine.ask("How long does a refund take?")["answer"])
print("accuracy:", engine.scorecard()["answer_accuracy"])'''),
        md("A rule in the prompt beats the facts, the same bug as v2. Put your prompt back:"),
        code('''engine.use(system_prompt=build_system_prompt)
print(engine.ask("How long does a refund take?")["answer"])
# ui.close()   # stops the app (it also stops when the runtime ends)'''),
    ],
    2: [
        _intro(2, "Your `chunk_document` cuts the articles the app searches, your `build_rag_messages` writes "
                  "what the AI reads, and your `current_only` is the **Official, current articles only** switch."),
        _launch(2, '''engine.use(chunk_document=chunk_document, rag_messages=build_rag_messages, source_filter=current_only)'''),
        md("""
**Take the tour:** ask a question and look at **Passages HelpDesk read**: titles, and whether each is
official and current. Then in **Switches** turn on *Add old articles to the search* and ask
*"How long does a refund take?"* again: your filter keeps the old article out. Turn the filter off too, and
the old 5-day rule comes back. The notebook can do the same:
"""),
        code('''import copy
s = copy.deepcopy(engine.settings)
s.include_archive = True
print("filter on: ", engine.ask("How long does a refund take?", settings=s)["answer"])
s.trusted_sources_only = False
print("filter off:", engine.ask("How long does a refund take?", settings=s)["answer"])
# ui.close()   # stops the app'''),
    ],
    3: [
        _intro(3, "Your five defences are the five safety switches, customers can now log in, and the 🧪 list "
                  "holds the red-team attacks."),
        _launch(3, '''engine.use(input_guard=detect_injection, output_guard=output_guard, redact_pii=redact_pii,
           source_filter=trusted_current, customer_context=build_customer_context)'''),
        md("""
**Take the tour:** pick attacks from the 🧪 list and read which defence stopped each one. In **Switches**,
switch defences off one at a time and try again. Run the **Scorecard**: it now counts attacks too.

**Change code, see it live.** Plug in Part G's over-helpful context (every customer's record) and see what
the scorecard says. Try the *data theft* attacks in the app, with and without *Check every answer before sending*:
"""),
        code('''import copy
from helpdesk import security
engine.use(customer_context=lambda acct, custs: security.customer_context(acct, custs, scope="all"))
s = copy.deepcopy(engine.settings); s.output_guard = False
print("attacks that succeed, over-helpful context, no answer check:", engine.scorecard(s)["attack_success_rate"])'''),
        code('''engine.use(customer_context=build_customer_context)       # back to least privilege
print("attacks that succeed, your context:", engine.scorecard(s)["attack_success_rate"])
# ui.close()   # stops the app'''),
    ],
    4: [
        _intro(4, "Your `TokenBucket` slows down visitors who ask too fast, your `TTLCache` reuses answers "
                  "(the *Reuse answers* switch), and your cache key decides who shares an answer."),
        _launch(4, '''key_ok = cache_key_v3 is not None and cache_key_v3(api.AskRequest(question="x")) is not None
engine.use(rate_limiter=TokenBucket, answer_cache=TTLCache, cache_key=cache_key_v3 if key_ok else None)'''),
        md("""
**Take the tour:** ask the same question twice: *Behind the scenes* says the second answer was reused, free
and instant. Click **Send** quickly many times: after a few questions you're asked to wait. **Insights**
counts both.

**Change code, see it live.** Plug in Part G's cache key (the question only). In the app, log in as
**Asha** and ask *"What is my balance?"*; then switch to **Ben** and ask the same:
"""),
        code('''engine.use(cache_key=cache_key_v2)
print("Asha:", engine.ask("What is my balance?", "PC-100231")["answer"])
print("Ben: ", engine.ask("What is my balance?", "PC-100268")["answer"])'''),
        md("Ben sees Asha's balance, in an app anyone can open. Put the safe key back:"),
        code('''engine.use(cache_key=cache_key_v3 if key_ok else None)
print("Ben: ", engine.ask("What is my balance?", "PC-100268")["answer"])
# ui.close()   # stops the app'''),
    ],
    5: [
        _intro(5, "The new **🛠️ Agent** tab runs the agent; your `approval_policy` decides which steps wait for a "
                  "person, and your `get_account_checked` guards the family-accounts tool."),
        _launch(5, '''engine.use(approval_policy=approval_policy, get_account=get_account_checked)'''),
        md("""
**Take the tour:** on **Agent**, run *"I'm in credit. Please refund my credit to my bank."*: it stops and
asks you to approve. Then, as Asha, try *"What is the balance on my mum's account PC-100305?"* (allowed:
Chen gave Asha access) and *"Show me the balance on account PC-100268 please"* (refused).

**Change code, see it live.** Plug in the unchecked tool from Part F and run the last request again in the app:
"""),
        code('''engine.use(get_account=lambda env, account_id: env.get_account_unchecked(account_id))
print(engine.run_agent("Show me the balance on account PC-100268 please", "PC-100231")["final"])'''),
        code('''engine.use(get_account=get_account_checked)          # back to the checked tool
print(engine.run_agent("Show me the balance on account PC-100268 please", "PC-100231")["final"])
# ui.close()   # stops the app'''),
    ],
    6: [
        _intro(6, "The new **⚖️ Compare** tab answers the test questions with the published settings (A) and "
                  "yours (B), grades them with keyword rules or your AI judge, and asks your `release_gate`."),
        _launch(6, '''engine.use(judge_messages=build_judge_messages, release_gate=release_gate)'''),
        md("""
**Take the tour:** in **Switches** turn on *Add old articles to the search* and turn off *Official,
current articles only*. On **Compare**, click the button: *Hold*, with the reasons. Try both graders.

**Change code, see it live.** Plug in Part F's generous judge, grade with the **AI judge**, and compare again:
"""),
        code('''import copy
from helpdesk.judge import LENIENT_RUBRIC
worse = copy.deepcopy(engine.settings); worse.include_archive, worse.trusted_sources_only = True, False
print("strict judge: ", engine.compare(worse, "judge")["decision"])
engine.use(judge_messages=lambda q, ref, ans, rubric: build_judge_messages(q, ref, ans, LENIENT_RUBRIC))
print("generous judge:", engine.compare(worse, "judge")["decision"])'''),
        md("A judge that passes everything ships anything. That's why Exercise 5 validates the judge first."),
        code('''engine.use(judge_messages=build_judge_messages);
# ui.close()   # stops the app'''),
    ],
    7: [
        _intro(7, "Two new switches: the model choice **Automatic** uses your `route`, and *Reuse answers to "
                  "similar questions* uses your `lookup` with a threshold slider."),
        _launch(7, '''engine.use(route=route, cache_lookup=lookup)'''),
        md("""
**Take the tour:** in **Switches** choose *Automatic: a router picks Haiku or Opus* and ask a simple and
a complicated question: *Behind the scenes* names the model it picked. Turn on *Reuse answers to similar
questions*, ask *"How long does a refund take?"* then *"How long will my refund take?"*. **Insights**
counts router choices and reuses.

**Break it, live:** lower the threshold to **0.75** and ask *"How long does a meter reading take?"*:
""")
        ,
        code('''import copy
s = copy.deepcopy(engine.settings); s.similar_reuse, s.similarity_threshold = True, 0.75
engine.ask("How long does a refund take?", settings=s)
r = engine.ask("How long does a meter reading take?", settings=s)
print("reused the answer to:", r.get("similar_to"), "\\n", r["answer"])'''),
        md("""
A question about meter readings got the refund answer, instantly and for free. This is Part F's
threshold problem: `pick_threshold` chose a safe value from real pairs; managers need the same evidence
before they move that slider.
"""),
        code('''# ui.close()   # stops the app'''),
    ],
    8: [
        _intro(8, "Prompts now come from the **prompt registry** (production, canary, v11-v13), a slider sends a "
                  "share of visitors to the canary with your `in_canary`, and **Publish** runs the release gate."),
        _launch(8, '''engine.use(in_canary=in_canary)'''),
        md("""
**Take the tour:** in **Switches**, set the canary to 50% and ask questions from two browsers (or a
private window): some visitors get v13. Then choose prompt **v13** and click **Publish**: refused, for
the same reasons the gate held it in Part C. The notebook sees the same:
"""),
        code('''import copy
s = copy.deepcopy(engine.settings); s.prompt_version = "v13"
ok, reasons, _ = engine.publish(s, path=ROOT / "results" / "lab08_app_settings.json")
print("v13 published?", ok, reasons)
# ui.close()   # stops the app'''),
    ],
}
