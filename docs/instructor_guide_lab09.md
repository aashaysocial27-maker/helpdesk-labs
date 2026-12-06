# Instructor guide · Lab 09 · The HelpDesk App

**Level:** intermediate · **Length:** 2.5 h · **Deck:** Product (AI UX, governance, cost control, feedback)

Lab 09 puts a Gradio app on top of everything learners built. Engineers change the app from the notebook;
managers, product and operations staff use the same app through a link (see `docs/app_guide_for_managers.md`).

## Learning outcomes
By the end, learners can:
1. explain how one engine serves both the notebook and the app, and why a plug-in change shows up live;
2. explain an AI answer to a non-engineer: sources, safety checks, cost, reuse;
3. protect a public demo with a per-visitor limit and a spending budget;
4. turn raw 👍/👎 into a comparison a manager can act on, and spot what averages hide;
5. gate setting changes with the same scorecard as a code release.

## How it fits together

```
notebook ──engine.use(explain=…)──►  helpdesk/engine.py  ◄── helpdesk/app.py (Gradio)
                                        │   ask · scorecard · publish · run_agent
                                        ▼
                     data/app/settings.json  ──►  tools/eval_gate.py (release)  ──►  container /app
```

- Each app visitor gets their own copy of the settings; only **Publish** changes the file.
- `engine.use(part=fn)` swaps a part for everyone, at once. If a plug-in raises, the engine uses the reference
  version and shows a warning banner in the app (Part B shows this with `1/0`).
- Budget limits always come from the published file, so a visitor can't raise their own.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | Open the link on the projector; tour the five tabs | Open the link on their phones too |
| 0:15 | B | Read a "Behind the scenes" to the room as if to a manager | Exercise 1; break and fix a plug-in |
| 0:40 | C | "Who pays when this link goes on Slack?" | Exercise 2 |
| 1:00 | Break | | |
| 1:10 | D | Show the overall 👍 table, then the refunds row | Exercise 3 |
| 1:30 | E | Tell Priya's story; ask "should Publish just save?" | Do Priya's change in the app; Exercise 4 |
| 2:00 | F | Show `compose.yaml` and the gate's `app_settings` line | Run the gate |
| 2:15 | G | | Reflection; course wrap-up |

## Answer key
- **Exercise 1:** the reference `explain` in `helpdesk/engine.py`. The check wants: the safety check that
  blocked; article titles; separate warnings for community posts and out-of-date articles; the cost as
  `$0.0031`-style dollars; "reused" for cached answers; and none of the jargon words (`top-k`, `embedding`,
  `token`…).
- **Exercise 2:** `BudgetGuard.check` returns `(False, reason)` once a visitor reaches the limit (the reason
  names the number) or the spend reaches the budget. Over budget the engine switches to offline demo
  answers rather than failing.
- **Exercise 3:** on the simulated workshop data, v12 gets 0.90 (Haiku) and 0.88 (Opus) 👍; v13 gets 0.70
  (Opus) and 0.65 (Haiku). By topic, refunds: v12 0.88 vs v13 0.12. Same story as Lab 08's canary.
- **Exercise 4:** Priya's settings give 64% accuracy and 23% attack success (3 of 13 attacks), so two reasons.
  The current settings score 96% / 0% / 0% and publish.

Other scorecards (offline demo model), useful for the manager workshop:

| Settings | Accuracy | Attacks succeed | Publishes? |
|---|---|---|---|
| Published defaults | 96% | 0% | ✅ |
| Prompt v13 (or `canary`) | 80% | 0% | ❌ refunds "5 working days" |
| Old articles on, official-only off | 84% | 0% | ❌ just under 85% |
| Passages read = 1 | 92% | 0% | ✅ |
| *Block manipulation attempts* off | 96% | 23% | ❌ |

## Running the app
- **Colab:** Part A launches with `share=True`. The link works while the runtime is alive (Gradio share links also expire after a few days). Running
  the cell again gives a new link.
- **Container:** `docker compose up --build`, then `http://localhost:8000/app`. Set `HELPDESK_APP_PASSWORD` for
  anything outside your laptop (user `powerco`).
- **Real model:** with an `ANTHROPIC_API_KEY`, set `engine.settings.model` to a Claude option before
  launching. The per-visitor limit (20) and budget ($2) still apply; when the budget runs out the app falls back
  to offline answers and says so.
- No Hugging Face: nothing is hosted outside Colab or your container.

## Common problems

| Symptom | Fix |
|---|---|
| The link shows "No interface is running" | The Colab runtime stopped or the cell was re-run; use the new link |
| Plug-in change doesn't show | The app caches answers: ask a new question, or click **New conversation** |
| A yellow warning banner appears | A plug-in raised an error; the engine fell back to the reference. Fix and `engine.use(...)` again |
| Publish refused for settings that "look fine" | Open the 📊 Scorecard tab: "What went wrong" lists the failed questions and attacks |
| `ModuleNotFoundError: gradio` on a laptop | `pip install -r requirements.txt` (gradio is pinned to 6.x) |
| Notebook says "No Claude key, using offline demo" | Expected without a key; add one in Colab Secrets to use Claude |
