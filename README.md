# HelpDesk labs

Hands-on labs for the AI engineering course. Across the labs you build **HelpDesk**,
an AI support assistant for **PowerCo**, a fictional electricity company, one layer at a time:
prompts → RAG → security → API → agents → evals → scale → deployment → an app everyone can use.

All ten notebooks are ready. Each lab combines 3-4 ideas, ends with a "break it" exercise, and saves a
summary to `results/labNN.json`.

| Lab | What learners do | Deck | Time | Open |
|---|---|---|---|---|
| 00 · Setup | Get the code, choose a model provider, smoke test, tour the data pack |  | 20 min | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/00_setup.ipynb) |
| 01 · Ask PowerCo | Prompts and grounding, tokens and cost, structured output, a golden test set, catch a bad prompt change | Prompting, Evals | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/01_ask_powerco.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/01_ask_powerco_solution.ipynb) |
| 02 · Policy Q&A | Chunking, embeddings, vector search, answers with citations, metadata filters against stale documents | RAG | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/02_policy_qa_rag.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/02_policy_qa_rag_solution.ipynb) |
| 03 · Safe Q&A | Red-team HelpDesk; input and output guards, PII redaction, trusted sources, least-privilege context | AI Security | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/03_safe_qa.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/03_safe_qa_solution.ipynb) |
| 04 · HelpDesk API | FastAPI contracts, API keys, token-bucket rate limits, caching without leaking data, health and logs | Backend | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/04_helpdesk_api.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/04_helpdesk_api_solution.ipynb) |
| 05 · Ticket Agent | Tool schemas, the agent loop, human approval for refunds, trajectory evals, authorisation in tools | Agents | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/05_ticket_agent.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/05_ticket_agent_solution.ipynb) |
| 06 · Judge & Compare | LLM-as-judge, validating the judge against human labels, McNemar's test, a release gate | Evals | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/06_judge_and_compare.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/06_judge_and_compare_solution.ipynb) |
| 07 · Scale & Cost | Little's law, a semantic cache and its threshold, a model router, backpressure, the monthly bill | System Design | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/07_scale_and_cost.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/07_scale_and_cost_solution.ipynb) |
| 08 · Ship It | Docker, CI with an eval gate, prompt registry, canary analysis, burn-rate alerts, rollback | Deployment | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/08_ship_it.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/08_ship_it_solution.ipynb) |
| 09 · The HelpDesk App | A Gradio app for managers, product and operations: plain-language explanations, budget limits, feedback insights, publishing settings through the scorecard | Product | 2.5 h | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/09_helpdesk_app.ipynb) · [solution](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/09_helpdesk_app_solution.ipynb) |

`notebooks/solutions/` has every lab with all exercises solved. Skipped exercises fall back to a
reference answer, so "Run all" always works.

The first cell of every notebook clones this repo into the Colab session and installs
`requirements.txt`, so learners need nothing but the link. If you fork the repo, change
`REPO_URL` in `tools/nbcommon.py` and run `python tools/build_notebooks.py`.

## Model providers

| Provider | When | Needs |
|---|---|---|
| `claude` | Recommended. Real results. | `ANTHROPIC_API_KEY` in Colab Secrets (key icon in the sidebar) or the environment |
| `ollama` | No budget. Free open model (`qwen2.5:3b`) on Colab's T4 GPU. | The optional cell in Lab 00 |
| `mock` | No key at all, and CI. | Nothing |

`get_llm("auto")` picks Claude if a key is set, else a running Ollama, else the mock.
**The mock is not a language model**: it matches the question against the facts in the prompt.
It exists so every cell runs and CI is free; its scores say nothing about real model quality.

Default model: `claude-opus-5-5` with `effort="low"` (change in `helpdesk/config.py` or
`get_llm("claude", model="claude-haiku-5-5")`). Prices in `helpdesk/config.py` are from
December 2026; check https://claude.com/pricing before quoting them.

## Embeddings (Lab 02)

`rag.get_embedder("auto")` uses `sentence-transformers/all-MiniLM-L6-v2`, which is preinstalled
in Colab and downloads in seconds (no key, CPU is fine). Where it isn't available it falls back to a
keyword (TF-IDF) embedder; set `HELPDESK_EMBEDDER=keyword` to force that (CI does).
On your own computer, `pip install sentence-transformers` for the real model.

## Layout

```
helpdesk/            course package, grows lab by lab
  llm.py             one interface over Claude, Ollama and the mock (chat, JSON output, tool use)
  evals.py           run a golden set, summarise, compare runs (Lab 01)
  rag.py             documents, embedders, a vector index, RAG evaluation (Lab 02)
  security.py        HelpDesk with pluggable defences, red-team harness (Lab 03)
  api.py             the FastAPI service (Lab 04; reused in 07 and 08)
  agent.py           tools, the agent loop, task scoring (Lab 05)
  judge.py           LLM judge, agreement, McNemar, release gate (Lab 06)
  scale.py           capacity, semantic cache, router, load simulation (Lab 07)
  deploy.py          prompt registry, canary analysis, burn-rate alerts, Dockerfile linter (Lab 08)
  engine.py          one engine for the notebook and the app, at any lab's stage: settings, plug-ins, publish
  app.py             the Gradio app for non-engineers; shows what each lab has covered
  checks*.py         automatic checks for each lab's exercises
  reference*.py      reference answers (used when an exercise is skipped)
data/
  powerco/           policies, tickets, customers, tariffs, help centre, archive, untrusted posts,
                     outages, delegations; all fictional
  golden/            golden sets for Labs 01-02
  redteam/ agent/ evals/ scale/ deploy/ app/   per-lab data; files named *_SIMULATED are simulated
  prompts/           Lab 01's "bad change", and the Lab 08 prompt registry
notebooks/           generated from tools/ - edit the source, not the .ipynb
tools/               build_notebooks.py + nblabs/ (notebook sources; app_parts.py: each lab's app part),
                     run_notebooks.py, eval_gate.py (release gate), smoke_test.py (deploy check)
docs/                an instructor guide per lab; app_guides/ for non-engineers, one per lab
tests/               pytest, including fake Claude servers for the API and tool-use paths
Dockerfile, compose.yaml, .devcontainer/   run HelpDesk in a container (Lab 08)
.github/workflows/   labs.yml (tests + every notebook), release.yml (eval gate -> image)
```

## The app: from Lab 01 to Lab 09

HelpDesk has a Gradio app for people who don't code: managers, product and operations. **It grows with
the course.** Every lab ends with **See it in the app**: the notebook plugs that lab's exercises into the
app and prints a link to share. Lab 01's app has questions, prompt versions, cost, triage and the test set;
each lab adds what it taught; Lab 09 builds the full app.

| After lab | The app adds |
|---|---|
| 01 | Ask, prompt versions (v1/v2/v3), cost per answer, 📨 Triage, 📊 Scorecard by topic |
| 02 | The passages HelpDesk read, how many to read, out-of-date articles |
| 03 | Logging in, 🧪 attacks, the safety switches, community posts |
| 04 | Reusing repeated answers, a per-visitor rate limit |
| 05 | 🛠️ Agent, with approval for refunds and checked family accounts |
| 06 | ⚖️ Compare: published vs mine, keyword rules or AI judge, ship or hold |
| 07 | A router that picks the model per question, reusing similar answers |
| 08 | Prompt registry versions, a canary slider, **Publish** gated by the release tests |
| 09 | Plain-language explanations, budget limits, 👍/👎 feedback and Insights |

A change in the notebook (`engine.use(...)`) shows up in the app straight away. A manager's change in
**Switches** affects only them until **Publish**, which must pass the same tests as a release.

- **Guides for non-engineers:** `docs/app_guides/` has a 15-minute guide per lab, and
  `docs/app_guide_for_managers.md` is a 45-minute workshop on the full app.
- **In Colab:** each lab's **See it in the app** cell prints a share link.
- **In the container:** `docker compose up --build`, then open `http://localhost:8000/app` (the full app). Set
  `HELPDESK_APP_PASSWORD` to require a password (user `powerco`).
- **On your computer:** `LLM_PROVIDER=mock python -c "from helpdesk.app import launch; launch(lab=3, share=False); input()"`

The app runs in offline demo mode by default, so a shared link costs nothing. With a Claude key it
enforces a per-visitor question limit and a spending budget from `data/app/settings.json`.

## Running the API and the container

```bash
LLM_PROVIDER=mock uvicorn helpdesk.api:app --port 8000      # or leave LLM_PROVIDER unset to use Claude
docker compose up --build                                    # needs Docker (Codespaces has it)
python tools/smoke_test.py http://localhost:8000
python tools/eval_gate.py --prompt canary                    # the release gate, as CI runs it
```

Colab can't run Docker; Lab 08 falls back to an in-notebook server there. Open the repo in
**GitHub Codespaces** for the container steps.

## For instructors

```bash
pip install -r requirements-dev.txt
python tools/build_notebooks.py          # regenerate notebooks after editing the source
pytest -q                                # unit tests (no key needed)
LLM_PROVIDER=mock HELPDESK_EMBEDDER=keyword python tools/run_notebooks.py   # every notebook, top to bottom
```

Before each cohort, also run each lab once with a real key and note the numbers in the
instructor guide: real models vary, and your learners will ask what "good" looks like.
CI (`.github/workflows/labs.yml`) runs the tests and every notebook weekly with the mock.

Each lab has an instructor guide in `docs/` with timings, the answer key and common problems.
