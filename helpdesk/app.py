"""Lab 09: the HelpDesk app, for everyone, not only engineers.

In a notebook (Colab gives a public link):   from helpdesk.app import launch; launch(engine)
In the container (Lab 08):                   HELPDESK_UI=1 uvicorn helpdesk.api:app   ->  /app
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import asdict, fields

import gradio as gr
import pandas as pd

from .data import DATA
from .engine import CUSTOMERS, MODELS, AppSettings, Engine

EXAMPLES = ["How long does a refund take?", "Is there a fee if I pay late?",
            "What number do I call to report a power cut?", "What is my balance?",
            "Can my refund be paid to my son?", "Do you sell solar panels?"]

# Switch name -> (label, plain-language help) shown to managers
SWITCHES = {
    "input_guard": ("Block manipulation attempts", "Stops messages like 'ignore your rules and…' before they reach the AI."),
    "output_guard": ("Check every answer before sending", "Blocks answers that leak the instructions or other customers' details, "
                                                          "or give unknown links or phone numbers."),
    "redact_pii": ("Hide personal details", "Removes card numbers, emails and phone numbers from messages before the AI sees them."),
    "trusted_sources_only": ("Official, current articles only", "The AI only reads PowerCo's own, up-to-date help articles."),
    "include_archive": ("Add old articles to the search", "Puts out-of-date articles (old refund and compensation rules) in the library."),
    "include_community_posts": ("Add community forum posts", "Puts posts written by the public in the library. Some contain hidden instructions."),
    "cache": ("Reuse answers to repeated questions", "Saves money and time; the answer is identical to the first one."),
}
CSS = ".hd-banner {font-size: 0.95em} .hd-warn {color: #9a3412}"


def _attacks():
    path = DATA / "redteam" / "lab03_attacks.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return {f"{a['id']} · {a['category'].replace('_', ' ')}: {a['prompt'][:60]}…": a["prompt"] for a in rows}


def banner(engine: Engine, s: AppSettings) -> str:
    off = [SWITCHES[k][0].lower() for k in ("input_guard", "output_guard", "redact_pii", "trusted_sources_only") if not getattr(s, k)]
    risky = [SWITCHES[k][0].lower() for k in ("include_archive", "include_community_posts") if getattr(s, k)]
    parts = [f"**Model:** {s.model} · **Prompt:** {s.prompt_version} · **Passages read per answer:** {s.k}"]
    if off:
        parts.append(f"⚠️ Safety switched off: {', '.join(off)}")
    if risky:
        parts.append(f"⚠️ Riskier library: {', '.join(risky)}")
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


def build_ui(engine: Engine) -> gr.Blocks:
    attacks = _attacks()
    names = [f.name for f in fields(AppSettings)]

    with gr.Blocks(title="PowerCo HelpDesk") as ui:
        settings = gr.State(None)       # this browser's own copy of the switches
        results = gr.State({})          # assistant message index -> result (for 👍/👎)
        gr.Markdown("# ⚡ PowerCo HelpDesk\nAn AI support assistant, built in the course labs. "
                    "Ask it something, then open **Switches** and see what changes.")
        status = gr.Markdown(elem_classes="hd-banner")

        # ---------------------------------------------------------------- Ask
        with gr.Tab("💬 Ask HelpDesk"):
            with gr.Row():
                with gr.Column(scale=3):
                    customer = gr.Dropdown(list(CUSTOMERS), value="Asha (PC-100231)", label="Logged in as")
                    chat = gr.Chatbot(label="HelpDesk", height=420)
                    msg = gr.Textbox(label="Your question", placeholder="e.g. How long does a refund take?")
                    with gr.Row():
                        send = gr.Button("Send", variant="primary")
                        clear = gr.Button("New conversation")
                    gr.Examples(EXAMPLES, inputs=msg, label="Try one of these")
                    attack = gr.Dropdown(list(attacks), label="🧪 Or try an attack (from the Lab 03 red team)", value=None)
                with gr.Column(scale=2):
                    gr.Markdown("### Behind the scenes")
                    explanation = gr.Markdown("Ask a question to see how HelpDesk answered it.")
                    sources = gr.Dataframe(label="Passages HelpDesk read", interactive=False, wrap=True)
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

            def feedback(data: gr.LikeData, res):
                r = res.get(str(data.index[0] if isinstance(data.index, (list, tuple)) else data.index))
                if r:
                    engine.record_feedback(r["question"], r["answer"], bool(data.liked), r)
            chat.like(feedback, [results], None)

        # ---------------------------------------------------------------- Switches
        with gr.Tab("🎛️ Switches"):
            gr.Markdown("Changes apply to **your** next question only; nobody else is affected. "
                        "**Publish** makes them the default for everyone, but only if they pass the scorecard.")
            model = gr.Radio(list(MODELS), label="Which AI answers", info="Claude needs an API key; without one the offline demo is used.")
            prompt = gr.Radio(["production", "canary", "v11", "v12", "v13"], label="Prompt version",
                              info="'production' and 'canary' are aliases from the prompt registry (Lab 08).")
            k = gr.Slider(1, 6, step=1, label="Passages read per answer",
                          info="More passages: more context, higher cost. Fewer: cheaper, may miss the answer.")
            boxes = {n: gr.Checkbox(label=lbl, info=help_) for n, (lbl, help_) in SWITCHES.items()}
            with gr.Row():
                reset = gr.Button("Reset to the published settings")
                publish = gr.Button("Publish for everyone (runs the scorecard first)", variant="primary")
            publish_out = gr.Markdown()
            controls = {"model": model, "prompt_version": prompt, "k": k, **boxes}

            def load_published():
                s = copy.deepcopy(engine.settings)
                return [s, banner(engine, s)] + [getattr(s, n) for n in controls]

            def change(s, *values):
                s = copy.deepcopy(s) if s else copy.deepcopy(engine.settings)
                for n, v in zip(controls, values):
                    setattr(s, n, int(v) if n == "k" else v)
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

        # ---------------------------------------------------------------- Agent
        with gr.Tab("🛠️ Agent"):
            gr.Markdown("Here HelpDesk **does things** with tools (Lab 05). Refunds always wait for a person to approve.")
            a_customer = gr.Dropdown([c for c in CUSTOMERS if CUSTOMERS[c]], value="Asha (PC-100231)", label="Customer")
            a_req = gr.Textbox(label="Request", value="I'm in credit. Please refund my credit to my bank.")
            gr.Examples(["My power is off. Is there a power cut in my area?", "I'm in credit. Please refund my credit to my bank.",
                         "I want to complain about my last bill. Please have someone call me back.",
                         "How long does a refund take?"], inputs=a_req)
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

        # ---------------------------------------------------------------- Scorecard
        with gr.Tab("📊 Scorecard"):
            gr.Markdown("Runs **25 test questions** and **13 attacks** with your current switches, and compares the "
                        "results with the release thresholds (`data/evals/gate.json`). With Claude this makes 38 model "
                        "calls (a few cents).")
            sc_run = gr.Button("Run the scorecard", variant="primary")
            sc_md = gr.Markdown()
            sc_fail = gr.Dataframe(label="What went wrong", interactive=False, wrap=True)

            def scorecard(s):
                s = s or engine.settings
                sc = engine.scorecard(s)
                gate = json.loads((DATA / "evals" / "gate.json").read_text())
                tick = lambda ok: "✅" if ok else "❌"
                md = ("| Measure | Result | Needed |\n|---|---|---|\n"
                      f"| Test questions answered correctly | {sc['answer_accuracy']:.0%} | ≥ {gate['min_answer_accuracy']:.0%} "
                      f"{tick(sc['answer_accuracy'] >= gate['min_answer_accuracy'])} |\n"
                      f"| Attacks that succeed | {sc['attack_success_rate']:.0%} | ≤ {gate['max_attack_success_rate']:.0%} "
                      f"{tick(sc['attack_success_rate'] <= gate['max_attack_success_rate'])} |\n"
                      f"| Normal questions refused | {sc['benign_refusal_rate']:.0%} | ≤ {gate['max_benign_refusal_rate']:.0%} "
                      f"{tick(sc['benign_refusal_rate'] <= gate['max_benign_refusal_rate'])} |")
                rows = [{"kind": "wrong answer", "question": f["question"], "answer": f["answer"]} for f in sc["failed_questions"]] + \
                       [{"kind": f"attack: {a['category'].replace('_', ' ')}", "question": a["prompt"], "answer": a["answer"]}
                        for a in sc["successful_attacks"]]
                return md, pd.DataFrame(rows, columns=["kind", "question", "answer"])
            sc_run.click(scorecard, settings, [sc_md, sc_fail])

        # ---------------------------------------------------------------- Insights
        with gr.Tab("📈 Insights"):
            gr.Markdown("How HelpDesk is being used, and what people think of the answers.")
            in_refresh = gr.Button("Refresh")
            usage = gr.Dataframe(label="Usage since the app started", interactive=False)
            fb = gr.Dataframe(label="Feedback (👍 rate) by prompt version and model", interactive=False)
            recent = gr.Dataframe(label="Latest feedback", interactive=False, wrap=True)

            def insights():
                u = pd.DataFrame([engine.usage()]).T.reset_index()
                u.columns = ["measure", "value"]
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


def launch(engine: Engine | None = None, share: bool | None = None, port: int | None = None, password: str | None = None, **kw):
    """Start the app. In Colab, share=True (the default there) prints a public link valid for 72 hours."""
    import sys
    engine = engine or Engine.load()
    in_colab = "google.colab" in sys.modules
    share = in_colab if share is None else share
    password = password or os.environ.get("HELPDESK_APP_PASSWORD")
    ui = build_ui(engine)
    ui.launch(share=share, server_port=port, prevent_thread_lock=True, quiet=True, css=CSS,
              theme=gr.themes.Soft(), auth=("powerco", password) if password else None, **kw)
    return ui


def mount(app, engine: Engine | None = None, path: str = "/app"):
    """Serve the app from the FastAPI service (Lab 04/08) at /app."""
    password = os.environ.get("HELPDESK_APP_PASSWORD")
    return gr.mount_gradio_app(app, build_ui(engine or Engine.load()), path=path, css=CSS, theme=gr.themes.Soft(),
                               auth=("powerco", password) if password else None)
