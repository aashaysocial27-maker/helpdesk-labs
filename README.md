# HelpDesk labs

Hands-on labs for the AI engineering course. Across the labs you build **HelpDesk**,
an AI support assistant for **PowerCo**, a fictional electricity company, one layer at a time:
prompts → RAG → security → API → agents → evals in CI → cloud deployment → scale.

This repo is the **pilot**: Lab 00 (setup) and Lab 01 (Ask PowerCo).

| Notebook | What learners do | Time |
|---|---|---|
| `notebooks/00_setup.ipynb` | Get the code, choose a model provider, smoke test, tour the data pack | 20 min |
| `notebooks/01_ask_powerco.ipynb` | Prompts and grounding, tokens and cost, structured output, a golden test set, catch a bad prompt change | 2.5 h |
| `notebooks/solutions/01_ask_powerco_solution.ipynb` | The same notebook with every exercise solved | |

## Open in Colab

| Lab | Open |
|---|---|
| 00 · Setup | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/00_setup.ipynb) |
| 01 · Ask PowerCo | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/01_ask_powerco.ipynb) |
| 01 · Solution | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/01_ask_powerco_solution.ipynb) |

The first cell of every notebook clones this repo into the Colab session and installs
`requirements.txt`, so learners need nothing but the link. If you fork the repo, change
`REPO_URL` in `tools/build_notebooks.py` and run `python tools/build_notebooks.py`.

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

## Layout

```
helpdesk/            course package, grows lab by lab
  llm.py             one interface over Claude, Ollama and the mock
  evals.py           run a golden set, summarise, compare runs
  checks.py          automatic checks for the exercises
  reference.py       reference answers (used when an exercise is skipped)
  data.py            loaders for the data pack
data/
  powerco/           policies.md, tickets.jsonl, customers.csv, tariffs.csv (all fictional)
  golden/            lab01_golden.jsonl: 25 questions with required phrases
  prompts/           system_prompt_v2.json: the "bad change" used in Lab 01 Part G
notebooks/           generated from tools/build_notebooks.py - edit there, not in the .ipynb
docs/                instructor guide
tests/               pytest, including a fake Claude server test of the API code path
```

## For instructors

```bash
pip install -r requirements-dev.txt
python tools/build_notebooks.py          # regenerate notebooks after editing the source
pytest -q                                # unit tests (no key needed)
LLM_PROVIDER=mock python tools/run_notebooks.py   # run every notebook top to bottom
```

Before each cohort, also run Lab 01 once with a real key and note the numbers in the
instructor guide: real models vary, and your learners will ask what "good" looks like.
CI (`.github/workflows/labs.yml`) runs the tests and every notebook weekly with the mock.

See `docs/instructor_guide_lab01.md` for timings, the answer key and common problems.
