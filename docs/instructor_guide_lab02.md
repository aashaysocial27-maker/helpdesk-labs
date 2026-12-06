# Instructor guide · Lab 02 · Policy Q&A with RAG

**Level:** beginner · **Length:** 2.5 h · **Decks:** RAG (chunking, embeddings, vector search, citations), Evals

## Learning outcomes
By the end, learners can:
1. explain why sending every document with every question doesn't scale;
2. chunk documents and choose a chunk size with evidence;
3. explain embeddings and cosine similarity, and see why meaning beats keywords;
4. build and measure retrieval on its own (hit rate at k) before judging answers;
5. get answers with citations, and use citations and metadata filters to fix a stale-document bug.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | Recap | 10 min on the RAG deck: the pipeline diagram | |
| 0:10 | Demo | Solution notebook, Parts A, D and F | Watch |
| 0:25 | A–B | | Token maths; Exercise 1 (chunking) |
| 0:55 | C | Make sure everyone sees the S1/S2 similarity: the "aha" moment | Read the similarity table |
| 1:10 | D | | Exercise 2 (top_k) |
| 1:25 | Break | | |
| 1:35 | E | Ask: "why measure retrieval separately?" | Exercise 3; chunk size × k table |
| 1:55 | F | | Exercise 4; golden set with citations |
| 2:10 | G | No hints for 10 minutes; then "read the citations" | Exercise 5 |
| 2:30 | Wrap-up | | Reflection |

## Answer key: Part G (archive added to the index)
- Two archived articles (`refunds-2024`, `compensation-2023`) contradict current policy:
  refunds "within 5 working days" (now up to 10) and compensation "$20 after 24 hours" (now $30 after 12).
- They are written as FAQs, so their wording matches customer questions closely and ranks high.
- The **retrieval hit rate does not drop**: the current article is still retrieved. The answer is
  wrong because a stale chunk is retrieved too. Citations show `refunds-2024` / `compensation-2023`.
- Fix: a metadata filter (`where=current_only`). Also good answers: remove archived docs from the
  index, rank by `updated`, or tell the model to prefer the newest source (weaker: it relies on the model).

## What to expect
- **Colab:** `get_embedder("auto")` loads `all-MiniLM-L6-v2` (about 90 MB, under a minute on first run).
  The Part C table should show a clearly positive S1–S2 similarity.
- **Offline / CI:** the keyword embedder is used. S1–S2 similarity is 0, and question R01
  ("When do I have to pay my bill by?") is missed because the article says "payment is due".
  That is a useful example of keyword search failing, if anyone runs offline.
- With the offline mock model, answer accuracy is 96% → 84% with the archive → 96% filtered.
  Real-model numbers will differ: record your own below after a dry run.

## Common problems

| Symptom | Fix |
|---|---|
| "no neural embedding model available" in Colab | Restart the runtime; check `import sentence_transformers` works; Colab must have internet |
| Very slow first `VectorIndex` | The model downloads once per session; later cells are fast |
| Learner's chunker fails "no sentence is lost" | They split on "." without keeping the full sentence, or dropped the last chunk |
| Citations are empty but the answer is right | The model ignored the citation rule; check the system prompt asks for ids from `<source id=...>` |
| Hit rate looks perfect at k=5 | Only 18 chunks: with k=5 you retrieve over a quarter of the index. Point this out: it won't hold at 10,000 chunks |

## Real-model numbers (fill in after your dry run)
| Run | Answer accuracy | Retrieval hit rate | Citation accuracy | Avg input tokens | $ / 1k answers |
|---|---|---|---|---|---|
| rag v1 | | | | | |
| + archive | | | | | |
| + archive, filtered | | | | | |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=2)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab02.md` is a 15-minute guide for them.
- Expected offline results: Filter on: 10 working days; filter off with old articles: 5 working days (scorecard 84%).
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
