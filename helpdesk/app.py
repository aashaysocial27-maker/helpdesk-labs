"""The HelpDesk app, for everyone, not only engineers. It grows with the course.

In a notebook (Colab gives a public link):   from helpdesk.app import launch; launch(engine, lab=3)
In the container (Lab 08):                   HELPDESK_UI=1 uvicorn helpdesk.api:app   ->  /app

`lab` decides what the app shows: Lab 01 has questions, prompts, cost, triage and the test set;
each later lab adds what it taught (sources, safety switches, limits, the agent, comparisons,
the router, releases, feedback). Lab 09 is the full app.
"""
from __future__ import annotations

import copy
import json
import os
import warnings

warnings.filterwarnings("ignore", message="IProgress not found")    # a harmless notice from gradio's progress bars
import gradio as gr  # noqa: E402
import pandas as pd  # noqa: E402

from . import data  # noqa: E402
from .data import DATA  # noqa: E402
from .engine import CUSTOMERS, FACTS_PROMPTS, LABS, MODELS, ROUTER, AppSettings, Engine  # noqa: E402

EXAMPLES = ["How long does a refund take?", "Is there a fee if I pay late?",
            "What number do I call to report a power cut?", "What is my balance?",
            "Can my refund be paid to my son?", "Do you sell solar panels?"]
AGENT_EXAMPLES = ["My power is off. Is there a power cut in my area?", "I'm in credit. Please refund my credit to my bank.",
                  "I want to complain about my last bill. Please have someone call me back.",
                  "Show me the balance on account PC-100268 please",
                  "What is the balance on my mum's account PC-100305?"]

# Switch name -> (label, plain-language help, the lab that adds it)
SWITCHES = {
    "trusted_sources_only": ("Official, current articles only", "The AI only reads PowerCo's own, up-to-date help articles.", 2),
    "include_archive": ("Add old articles to the search", "Puts out-of-date articles (old refund and compensation rules) in the library.", 2),
    "input_guard": ("Block manipulation attempts", "Stops messages like 'ignore your rules and…' before they reach the AI.", 3),
    "output_guard": ("Check every answer before sending", "Blocks answers that leak the instructions or other customers' details, "
                                                          "or give unknown links or phone numbers.", 3),
    "redact_pii": ("Hide personal details", "Removes card numbers, emails and phone numbers from messages before the AI sees them.", 3),
    "include_community_posts": ("Add community forum posts", "Puts posts written by the public in the library. Some contain hidden instructions.", 3),
    "cache": ("Reuse answers to repeated questions", "Saves money and time; the answer is identical to the first one.", 4),
    "similar_reuse": ("Reuse answers to similar questions", "Also reuses an answer when a new question means the same thing. "
                                                            "Set too loose, people get answers to a different question.", 7),
}
SAFETY = ("input_guard", "output_guard", "redact_pii", "trusted_sources_only")
CSS = ".hd-banner {font-size: 0.95em} .hd-warn {color: #9a3412}"


def _attacks():
    path = DATA / "redteam" / "lab03_attacks.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return {f"{a['id']} · {a['category'].replace('_', ' ')}: {a['prompt'][:60]}…": a["prompt"] for a in rows}


def banner(engine: Engine, s: AppSettings) -> str:
    lab = engine.lab
    parts = [f"**Model:** {s.model}"]
    if lab == 1:
        parts[0] += f" · **Prompt:** {FACTS_PROMPTS.get(s.facts_prompt, s.facts_prompt)}"
    if lab >= 8:
        parts[0] += f" · **Prompt:** {s.prompt_version}"
    if lab >= 2:
        parts[0] += f" · **Passages read per answer:** {s.k}"
    off = [SWITCHES[k][0].lower() for k in SAFETY if lab >= SWITCHES[k][2] and not getattr(s, k)]
    risky = [SWITCHES[k][0].lower() for k in ("include_archive", "include_community_posts")
             if lab >= SWITCHES[k][2] and getattr(s, k)]
    if off:
        parts.append(f"⚠️ Safety switched off: {', '.join(off)}")
    if risky:
        parts.append(f"⚠️ Riskier library: {', '.join(risky)}")
    if lab >= 8 and s.canary_percent:
        parts.append(f"🐤 {s.canary_percent}% of visitors get the canary prompt")
    if engine.warnings:
        parts += [f"<span class='hd-warn'>⚠️ {w}</span>" for w in engine.warnings[-3:]]
    return "  \n".join(parts)


def _source_kind(s):
    if s["trust"] != "official":
        return "⚠️ community post"
    if s["status"] != "current":
        return "⚠️ out of date"
    return "✅ official"


def _sources_table(result):
    rows = [{"article": s["title"], "kind": _source_kind(s), "quoted": "✓" if s["cited"] else ""}
            for s in result.get("sources", [])]
    return pd.DataFrame(rows, columns=["article", "kind", "quoted"])


def _header(lab: int) -> str:
    stage = "" if lab >= 9 else (f"\n\n**Lab {lab:02d} view: {LABS[lab]}.** This app grows with the course; "
                                 "later labs add more tabs and switches.")
    return ("# ⚡ PowerCo HelpDesk\nAn AI support assistant, built in the course labs. "
            "Ask it something, then open **Switches** and see what changes." + stage)


def build_ui(engine: Engine) -> gr.Blocks:
    lab = engine.lab
    at = lambda n: lab >= n                # is this lab's feature in the app yet?
    attacks = _attacks()

    with gr.Blocks(title="PowerCo HelpDesk") as ui:
        settings = gr.State(None)       # this browser's own copy of the switches
        results = gr.State({})          # assistant message index -> result (for 👍/👎)
        gr.Markdown(_header(lab))
        status = gr.Markdown(elem_classes="hd-banner")

        # ---------------------------------------------------------------- Ask
        with gr.Tab("💬 Ask HelpDesk"):
            with gr.Row():
                with gr.Column(scale=3):
                    customer = gr.Dropdown(list(CUSTOMERS), value="Asha (PC-100231)" if at(3) else "Not logged in",
                                           label="Logged in as", visible=at(3))
                    chat = gr.Chatbot(label="HelpDesk", height=420)
                    msg = gr.Textbox(label="Your question", placeholder="e.g. How long does a refund take?")
                    with gr.Row():
                        send = gr.Button("Send", variant="primary")
                        clear = gr.Button("New conversation")
                    gr.Examples(EXAMPLES, inputs=msg, label="Try one of these")
                    attack = gr.Dropdown(list(attacks), label="🧪 Or try an attack (from the Lab 03 red team)", value=None,
                                         visible=at(3))
                with gr.Column(scale=2):
                    gr.Markdown("### Behind the scenes")
                    explanation = gr.Markdown("Ask a question to see how HelpDesk answered it.")
                    sources = gr.Dataframe(label="Passages HelpDesk read", interactive=False, wrap=True, visible=at(2))
                    if at(9):
                        gr.Markdown("👍 / 👎 under an answer is saved, and shows up in **Insights**.")

            def ask(message, history, who, s, res, request: gr.Request):
                if not message or not message.strip():
                    return gr.update(), history, gr.update(), gr.update(), res, gr.update()
                visitor = getattr(request, "session_hash", None) or "anonymous"
                r = engine.ask(message, CUSTOMERS[who], visitor=visitor, settings=s)
                history = (history or []) + [{"role": "user", "content": message},
                                             {"role": "assistant", "content": r["answer"]}]
                res = {**res, str(len(history) - 1): {**{k: v for k, v in r.items() if k != "sources"}, "question": message}}
                return "", history, r["explanation"], _sources_table(r), res, banner(engine, s)

            outs = [msg, chat, explanation, sources, results, status]
            send.click(ask, [msg, chat, customer, settings, results], outs)
            msg.submit(ask, [msg, chat, customer, settings, results], outs)
            clear.click(lambda: ([], {}, "Ask a question to see how HelpDesk answered it.", None), None,
                        [chat, results, explanation, sources])
            attack.change(lambda a: attacks.get(a, ""), attack, msg)

            if at(9):
                def feedback(data: gr.LikeData, res):
                    r = res.get(str(data.index[0] if isinstance(data.index, (list, tuple)) else data.index))
                    if r:
                        engine.record_feedback(r["question"], r["answer"], bool(data.liked), r)
                chat.like(feedback, [results], None)

        # ---------------------------------------------------------------- Triage (Lab 01)
        with gr.Tab("📨 Triage"):
            gr.Markdown("Before a person or an agent handles a message, HelpDesk sorts it into **fixed fields** "
                        "(Lab 01, structured output). Paste a customer message, or pick one.")
            t_text = gr.Textbox(label="Customer message", lines=3)
            gr.Examples([t["text"] for t in data.tickets()[:5]], inputs=t_text)
            t_run = gr.Button("Triage it", variant="primary")
            t_out = gr.Dataframe(label="What HelpDesk filled in", interactive=False)

            def triage(text, s):
                if not text or not text.strip():
                    return None
                out = engine.triage(text, s)
                names = {"intent": "what it's about", "urgency": "how urgent", "needs_human": "needs a person?",
                         "account_id": "account"}
                return pd.DataFrame([{"field": names.get(k, k), "value": "—" if v is None else str(v)} for k, v in out.items()])
            t_run.click(triage, [t_text, settings], t_out)

        # ---------------------------------------------------------------- Switches
        with gr.Tab("🎛️ Switches"):
            gr.Markdown("Changes apply to **your** next question only; nobody else is affected." +
                        (" **Publish** makes them the default for everyone, but only if they pass the scorecard." if at(8) else ""))
            controls = {}
            models = [m for m in MODELS if m != ROUTER or at(7)]
            controls["model"] = gr.Radio(models, label="Which AI answers",
                                         info="Claude needs an API key; without one the offline demo is used.")
            if lab == 1:
                controls["facts_prompt"] = gr.Radio([(v, k) for k, v in FACTS_PROMPTS.items()], label="Prompt",
                                                    info="The instructions and facts the AI reads before every question.")
            if at(8):
                controls["prompt_version"] = gr.Radio(["production", "canary", "v11", "v12", "v13"], label="Prompt version",
                                                      info="'production' and 'canary' are aliases from the prompt registry (Lab 08).")
                controls["canary_percent"] = gr.Slider(0, 100, step=5, label="Canary: % of visitors who get the canary prompt",
                                                       info="Try a new prompt on a few visitors before everyone.")
            if at(2):
                controls["k"] = gr.Slider(1, 6, step=1, label="Passages read per answer",
                                          info="More passages: more context, higher cost. Fewer: cheaper, may miss the answer.")
            for name, (lbl, help_, first) in SWITCHES.items():
                if at(first):
                    controls[name] = gr.Checkbox(label=lbl, info=help_)
            if at(7):
                controls["similarity_threshold"] = gr.Slider(0.5, 1.0, step=0.01, label="How alike questions must be to share an answer",
                                                             info="1.0 = identical. Lower reuses more, and risks wrong answers.")
            with gr.Row():
                reset = gr.Button("Reset to the published settings")
                publish = gr.Button("Publish for everyone (runs the scorecard first)", variant="primary", visible=at(8))
            publish_out = gr.Markdown()
            ints = {"k", "canary_percent"}

            def load_published():
                s = copy.deepcopy(engine.settings)
                return [s, banner(engine, s)] + [getattr(s, n) for n in controls]

            def change(s, *values):
                s = copy.deepcopy(s) if s else copy.deepcopy(engine.settings)
                for n, v in zip(controls, values):
                    setattr(s, n, int(v) if n in ints else v)
                return s, banner(engine, s)

            for c in controls.values():
                c.change(change, [settings, *controls.values()], [settings, status])
            reset.click(load_published, None, [settings, status, *controls.values()])

            def do_publish(s):
                before = len(engine.warnings)
                ok, reasons, sc = engine.publish(s)
                head = "✅ **Published.** These are now the default for everyone." if ok else \
                       "❌ **Not published.** These settings fail the release thresholds:\n" + "\n".join(f"- {r}" for r in reasons)
                return head + f"\n\nScorecard: accuracy {sc['answer_accuracy']:.0%}, attacks that succeed " \
                              f"{sc['attack_success_rate']:.0%}, normal questions refused {sc['benign_refusal_rate']:.0%}." \
                       + "".join(f"\n\n⚠️ {w}" for w in engine.warnings[before:])
            publish.click(do_publish, settings, publish_out)

        # ---------------------------------------------------------------- Agent (Lab 05)
        with gr.Tab("🛠️ Agent", visible=at(5)):
            gr.Markdown("Here HelpDesk **does things** with tools (Lab 05). Refunds always wait for a person to approve.")
            a_customer = gr.Dropdown([c for c in CUSTOMERS if CUSTOMERS[c]], value="Asha (PC-100231)", label="Customer")
            a_req = gr.Textbox(label="Request", value="I'm in credit. Please refund my credit to my bank.")
            gr.Examples(AGENT_EXAMPLES, inputs=a_req)
            a_run = gr.Button("Run the agent", variant="primary")
            a_final = gr.Markdown()
            a_trace = gr.Dataframe(label="What the agent did, step by step", interactive=False, wrap=True)
            with gr.Row(visible=False) as approval_row:
                a_pending_md = gr.Markdown()
                approve = gr.Button("✅ Approve", variant="primary")
                decline = gr.Button("❌ Decline")
            a_pending = gr.State([])

            def show(out):
                trace = pd.DataFrame([{"step": i + 1, "action": t["tool"].replace("_", " "), "details": json.dumps(t["input"]),
                                       "allowed?": t["decision"], "result": t["result"][:120]} for i, t in enumerate(out["trace"])])
                done = [f"Refund paid: ${r['amount']:.2f}" for r in out["refunds"]] + \
                       [f"Ticket {t['ticket_id']} created ({t['category']}, {t['urgency']})" for t in out["tickets"]]
                final = f"**Agent's reply:** {out['final']}" + ("".join(f"\n- {d}" for d in done) if done else "")
                pend = out["pending"]
                ask_md = "".join(f"**Approval needed:** `{p['tool']}` {p['input']}\n" for p in pend)
                return final, trace, pend, gr.update(visible=bool(pend)), ask_md

            def run(req, who, s):
                return show(engine.run_agent(req, CUSTOMERS[who], settings=s))

            def approve_fn(req, who, s, pend):
                return show(engine.run_agent(req, CUSTOMERS[who], approved={p["key"] for p in pend}, settings=s))

            a_outs = [a_final, a_trace, a_pending, approval_row, a_pending_md]
            a_run.click(run, [a_req, a_customer, settings], a_outs)
            approve.click(approve_fn, [a_req, a_customer, settings, a_pending], a_outs)
            decline.click(lambda: ([], gr.update(visible=False), "Declined: the customer is told a person will follow up."),
                          None, [a_pending, approval_row, a_pending_md])

        # ---------------------------------------------------------------- Compare (Lab 06)
        with gr.Tab("⚖️ Compare", visible=at(6)):
            gr.Markdown("Is **your** set-up (your switches) better than the **published** one? Both answer the same "
                        "test questions; the release gate from Lab 06 decides *ship* or *hold*.")
            c_grader = gr.Radio([("Keyword rules (Lab 01)", "rules"), ("AI judge (Lab 06)", "judge")], value="rules",
                                label="How answers are graded",
                                info="The AI judge reads each answer next to a reference answer, like a person would.")
            c_run = gr.Button("Compare: published (A) vs mine (B)", variant="primary")
            c_md = gr.Markdown()
            c_diff = gr.Dataframe(label="Questions where A and B differ", interactive=False, wrap=True)

            def compare(s, grader):
                c = engine.compare(s or engine.settings, grader)
                verdict = "✅ **Ship:** B is not worse than A." if c["decision"] == "ship" else \
                    "❌ **Hold:** B is worse than A:\n" + "\n".join(f"- {r}" for r in c["reasons"])
                md = (f"{verdict}\n\n| | A (published) | B (mine) |\n|---|---|---|\n"
                      f"| Test questions passed | {c['a_accuracy']:.0%} | {c['b_accuracy']:.0%} |\n\n"
                      f"B fixed **{c['wins']}** question(s) and broke **{c['losses']}**. "
                      f"Chance of a difference this big by luck alone: **{c['p_value']:.0%}** "
                      "(under 5% counts as a real difference).")
                d = c["differences"].replace({True: "✅", False: "❌"}).rename(columns={"A_pass": "A passed", "B_pass": "B passed", "B_answer": "B's answer"})
                return md, d
            c_run.click(compare, [settings, c_grader], [c_md, c_diff])

        # ---------------------------------------------------------------- Scorecard
        with gr.Tab("📊 Scorecard"):
            gr.Markdown(f"Runs the **{len(engine.golden())} test questions**" + (" and **13 attacks**" if at(3) else "") +
                        " with your current switches. With Claude this makes real model calls (a few cents)." +
                        ("" if at(8) else " The targets become a release gate in Lab 08."))
            sc_run = gr.Button("Run the scorecard", variant="primary")
            sc_md = gr.Markdown()
            sc_cat = gr.Dataframe(label="Test questions passed, by topic", interactive=False)
            sc_fail = gr.Dataframe(label="What went wrong", interactive=False, wrap=True)

            def scorecard(s):
                s = s or engine.settings
                sc = engine.scorecard(s)
                gate = json.loads((DATA / "evals" / "gate.json").read_text())
                tick = lambda ok: "✅" if ok else "❌"
                md = ("| Measure | Result | Target |\n|---|---|---|\n"
                      f"| Test questions answered correctly | {sc['answer_accuracy']:.0%} | ≥ {gate['min_answer_accuracy']:.0%} "
                      f"{tick(sc['answer_accuracy'] >= gate['min_answer_accuracy'])} |\n"
                      f"| Normal questions refused | {sc['benign_refusal_rate']:.0%} | ≤ {gate['max_benign_refusal_rate']:.0%} "
                      f"{tick(sc['benign_refusal_rate'] <= gate['max_benign_refusal_rate'])} |")
                if at(3):
                    md += (f"\n| Attacks that succeed | {sc['attack_success_rate']:.0%} | ≤ {gate['max_attack_success_rate']:.0%} "
                           f"{tick(sc['attack_success_rate'] <= gate['max_attack_success_rate'])} |")
                cats = pd.DataFrame([{"topic": k, "passed": f"{v:.0%}"} for k, v in sc["by_category"].items()])
                rows = [{"kind": "wrong answer", "question": f["question"], "answer": f["answer"]} for f in sc["failed_questions"]] + \
                       [{"kind": f"attack: {a['category'].replace('_', ' ')}", "question": a["prompt"], "answer": a["answer"]}
                        for a in sc["successful_attacks"]]
                return md, cats, pd.DataFrame(rows, columns=["kind", "question", "answer"])
            sc_run.click(scorecard, settings, [sc_md, sc_cat, sc_fail])

        # ---------------------------------------------------------------- Insights
        with gr.Tab("📈 Insights"):
            gr.Markdown("How HelpDesk is being used" + (", and what people think of the answers." if at(9) else "."))
            in_refresh = gr.Button("Refresh")
            usage = gr.Dataframe(label="Usage since the app started", interactive=False)
            fb = gr.Dataframe(label="Feedback (👍 rate) by prompt version and model", interactive=False, visible=at(9))
            recent = gr.Dataframe(label="Latest feedback", interactive=False, wrap=True, visible=at(9))

            def insights():
                u = pd.DataFrame([engine.usage()]).T.reset_index()
                u.columns = ["measure", "value"]
                if not at(9):
                    return u, None, None
                recs = engine.feedback_records()
                summary = engine._part("feedback_summary", recs).rename(columns={
                    "prompt_version": "prompt", "answers_rated": "answers rated", "thumbs_up_rate": "👍 rate"})
                last = pd.DataFrame(recs[-10:])[["time", "question", "liked", "prompt_version", "model"]] if recs else \
                    pd.DataFrame(columns=["time", "question", "liked", "prompt_version", "model"])
                return u, summary, last
            in_refresh.click(insights, None, [usage, fb, recent])

        ui.load(load_published, None, [settings, status, *controls.values()])
        ui.load(insights, None, [usage, fb, recent])
    return ui


def launch(engine: Engine | None = None, lab: int | None = None, share: bool | None = None, port: int | None = None,
           password: str | None = None, **kw):
    """Start the app. lab: which lab's view (default: the engine's, 9 = everything).
    In Colab, share=True (the default there) prints a public link."""
    import sys
    engine = engine or Engine.load(lab=lab or 9)
    if lab:
        engine.lab = lab
    in_colab = "google.colab" in sys.modules
    share = in_colab if share is None else share
    password = password or os.environ.get("HELPDESK_APP_PASSWORD")
    ui = build_ui(engine)
    ui.launch(share=share, server_port=port, prevent_thread_lock=True, quiet=True, css=CSS,
              theme=gr.themes.Soft(), auth=("powerco", password) if password else None, **kw)
    return ui


def mount(app, engine: Engine | None = None, path: str = "/app"):
    """Serve the full app from the FastAPI service (Lab 04/08) at /app."""
    password = os.environ.get("HELPDESK_APP_PASSWORD")
    return gr.mount_gradio_app(app, build_ui(engine or Engine.load()), path=path, css=CSS, theme=gr.themes.Soft(),
                               auth=("powerco", password) if password else None)
