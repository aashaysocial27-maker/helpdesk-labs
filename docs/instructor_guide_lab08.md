# Instructor guide · Lab 08 · Ship It

**Level:** advanced · **Length:** 2.5 h · **Deck:** Deployment (containers, CI/CD, eval gates, canaries, SLOs, rollback)

## Learning outcomes
By the end, learners can:
1. write a production Dockerfile (pinned base, cached dependency layer, non-root, no secrets, exec-form CMD);
2. explain and run a release pipeline where an eval gate blocks bad prompt changes;
3. release prompts through a registry with aliases, and bucket canary users stably;
4. analyse a canary on quality as well as latency and errors;
5. alert on SLO burn rate with two windows, and roll back in one step.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | Draw the release path; show the registry | Read v13's rules carefully |
| 0:10 | B | Go through the five Dockerfile problems | Exercise 1; smoke test |
| 0:35 | C | Open `release.yml` and `gate.json` | Run the gate for both aliases |
| 0:55 | D | Show `hash()` changing between two Python sessions | Exercise 2 |
| 1:10 | Break | | |
| 1:20 | E | "The dashboard says promote. Does it?" | Exercise 3 |
| 1:40 | F | Tell the 3 December story as an incident review | Exercises 4 and 5 |
| 2:20 | G | | Reflection; the course wrap-up |

## Answer key
- **Exercise 1:** the repo `Dockerfile` is a model answer (it adds a `HEALTHCHECK`).
- **Part C:** production (v12) ships; canary (v13) is held: accuracy 0.80 < 0.85 and must-pass R07/R10 fail,
  because v13's rule says refunds take 5 working days (the policy says up to 10).
- **Exercise 3:** v13 → rollback: quality 76% vs 93%, refunds down 53 points; errors and latency look *better*.
- **Exercise 4:** the alert first pages at **14:04** (v13 hit production at 13:50). A 4-minute blip doesn't page.
- **Exercise 5:** rollback moves `production` back to v12 (the timeline shows it at 14:12); a second rollback
  goes to v11.
- Talking points for the post-mortem: the gate was optional for prompt changes; the canary dashboard had no
  quality signal; R07/R10 were not yet `must_pass`.

## Docker
- Colab has no Docker: the notebook falls back to running the server in-process and runs the same smoke test.
- For the real container, use **GitHub Codespaces** (`.devcontainer/` includes Docker-in-Docker) or a laptop:
  `docker compose up --build`, then `python tools/smoke_test.py http://localhost:8000`.
- The image is about 680 MB (gradio for the Lab 09 app is ~220 MB of that; no sentence-transformers, it uses the keyword embedder). It runs as uid 10001.
- `release.yml` needs the repo to be public (or Actions minutes on a private repo) and, for real quality
  gating, an `ANTHROPIC_API_KEY` repository secret. Without the secret the gate uses the mock.

## Common problems

| Symptom | Fix |
|---|---|
| `docker build` fails with SSL errors behind a corporate proxy | The build can't verify pypi.org; add the company CA to the image or build elsewhere |
| Smoke test times out | The container takes ~5 s to build the index; check `docker logs` |
| Port 8766 in use on re-run | Restart the runtime, or `docker rm -f hd-lab08` |
| `first_page` off by one minute | Use `min_periods=1` on both rolling windows, and `>=` not `>` |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=8)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab08.md` is a 15-minute guide for them.
- Expected offline results: Publishing v13 is refused (80% < 85%). With the canary at 50%, about half the visitors get v13 ("5 working days").
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
