# HelpDesk labs

Hands-on labs for the AI engineering course. Across the labs you build **HelpDesk**,
an AI support assistant for **PowerCo**, a fictional electricity company, one layer at a time:
prompts → RAG → security → API → agents → evals in CI → cloud deployment → scale.

Ready so far: Lab 00 (setup), Lab 01 (Ask PowerCo) and Lab 02 (Policy Q&A with RAG).

| Notebook | What learners do | Time |
|---|---|---|
| `notebooks/00_setup.ipynb` | Get the code, choose a model provider, smoke test, tour the data pack | 20 min |
| `notebooks/01_ask_powerco.ipynb` | Prompts and grounding, tokens and cost, structured output, a golden test set, catch a bad prompt change | 2.5 h |
| `notebooks/02_policy_qa_rag.ipynb` | Chunking, embeddings, vector search, answers with citations, metadata filters against stale documents | 2.5 h |
| `notebooks/solutions/` | Every lab with all exercises solved | |

## Open in Colab

| Lab | Open |
|---|---|
| 00 · Setup | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/00_setup.ipynb) |
| 01 · Ask PowerCo | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/01_ask_powerco.ipynb) |
| 01 · Solution | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/01_ask_powerco_solution.ipynb) |
| 02 · Policy Q&A (RAG) | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/02_policy_qa_rag.ipynb) |
| 02 · Solution | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aashaysocial27-maker/helpdesk-labs/blob/main/notebooks/solutions/02_policy_qa_rag_solution.ipynb) |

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

## Embeddings (Lab 02)

`rag.get_embedder("auto")` uses `sentence-transformers/all-MiniLM-L6-v2`, which is preinstalled
in Colab and downloads in seconds (no key, CPU is fine). Where it isn't available it falls back to a
keyword (TF-IDF) embedder; set `HELPDESK_EMBEDDER=keyword` to force that (CI does).
On your own computer, `pip install sentence-transformers` for the real model.

## Layout

```
helpdesk/            course package, grows lab by lab
  llm.py             one interface over Claude, Ollama and the mock
  evals.py           run a golden set, summarise, compare runs
  rag.py             documents, embedders, a vector index, RAG evaluation (Lab 02)
  checks*.py         automatic checks for each lab's exercises
  reference*.py      reference answers (used when an exercise is skipped)
  data.py            loaders for the data pack
data/
  powerco/           policies.md, tickets.jsonl, customers.csv, tariffs.csv,
                     helpcentre/ (12 articles) and archive/ (2 stale ones); all fictional
  golden/            one golden set per lab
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
LLM_PROVIDER=mock HELPDESK_EMBEDDER=keyword python tools/run_notebooks.py   # every notebook, top to bottom
```

Before each cohort, also run Lab 01 once with a real key and note the numbers in the
instructor guide: real models vary, and your learners will ask what "good" looks like.
CI (`.github/workflows/labs.yml`) runs the tests and every notebook weekly with the mock.

Each lab has an instructor guide in `docs/` with timings, the answer key and common problems.
