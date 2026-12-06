from nbcommon import PICK_LLM, SETUP, code, md

NAME = "08_ship_it"
CELLS = [
    md("""
# Lab 08 · Ship It

**Time:** about 2.5 hours · **Runs in:** Google Colab (Codespaces for the Docker part) · **Level:** advanced · **Deck:** Deployment

HelpDesk works, it's safe, it's measured, and it's affordable. Now it has to reach customers, and
keep working while you change it. Today you build the release path: a container, a CI pipeline with
an **eval gate**, a **canary** release, an **alert** that wakes someone when quality drops, and a
one-line **rollback**.

**You will combine four ideas:**

| Idea | What you do with it |
|---|---|
| Containers | Package HelpDesk so it runs the same on a laptop, in CI and in production |
| CI/CD with an eval gate | Tests *and* evals must pass before anything ships, including "just a prompt change" |
| Progressive delivery | Prompt versions behind aliases; a canary for a few % of customers; compare, then promote |
| SLOs and rollback | Burn-rate alerts that page on real problems, and a rollback that takes seconds |

| Part | Topic | Time |
|---|---|---|
| A | The release path | 10 min |
| B | Containers (Exercise 1) | 25 min |
| C | The eval gate in CI | 20 min |
| D | Canary buckets (Exercise 2) | 15 min |
| E | Canary analysis (Exercise 3) | 20 min |
| F | Break it: the 3 December incident (Exercises 4 and 5) | 35 min |
| G | Wrap-up | 10 min |

Docker doesn't run inside Colab. Part B checks your Dockerfile with a linter and runs the server
directly; to build the image for real, open the repo in **GitHub Codespaces** (it has Docker) and run
`docker compose up --build`. The canary logs and the incident timeline are **simulated** data.
"""),
    code(SETUP),
    code(PICK_LLM + '''

import json, shutil, subprocess, sys, threading, time
import pandas as pd
from helpdesk import deploy as D, checks08, reference08, api
from helpdesk.deploy import PromptRegistry
sys.path.insert(0, str(ROOT / "tools"))
import eval_gate, smoke_test'''),

    md("""
## Part A · The release path

```
 commit ──▶ CI: unit tests + notebooks          (.github/workflows/labs.yml)
   tag  ──▶ release: eval gate ──▶ build image ──▶ smoke test container ──▶ push   (release.yml)
        ──▶ canary: 5% of customers get the new prompt; compare with production
        ──▶ promote (move the 'production' alias)   or   roll back (move it back)
```

Prompts change more often than code, so HelpDesk reads its system prompt from a **prompt registry**.
Versions (`v11`, `v12`, `v13`) never change once written. **Aliases** point at versions, and moving an
alias is how you release, with no code change and no redeploy.
"""),
    code('''registry = PromptRegistry.load()
print("aliases:", registry.aliases)
for v, info in registry.data["versions"].items():
    print(f"  {v}  {info['created']}  {info['note']}  extra rules: {info['extra_rules']}")'''),
    md("""
`v13` is next: shorter answers, and a new rule so the model "doesn't need to retrieve" refund timing.
Look closely at that rule, and remember the help centre. You'll meet it again.
"""),

    md("""
## Part B · Containers

A container image holds HelpDesk, its Python, its libraries and its data: everything except
**secrets** and **settings**, which arrive as environment variables when it starts. The same image
then runs in CI, on your laptop and in production.

Here is a Dockerfile a teammate wrote. It builds, but it has five problems that the linter catches:
"""),
    code('''print(checks08.BAD_DOCKERFILE)
for p in D.lint_dockerfile(checks08.BAD_DOCKERFILE):
    print("PROBLEM:", p)'''),
    md("""
Why each one matters:
- **Unpinned base** (`python` = `python:latest`): next month's build silently gets a different Python.
- **Secret in the image:** anyone who can pull the image can read the key, forever (image layers keep it).
- **Runs as root:** a bug in HelpDesk becomes root access in the container.
- **`COPY . .` before `pip install`:** every code edit busts Docker's layer cache and reinstalls everything.
  It also copies `.env`, notebooks and tests into the image unless `.dockerignore` stops it.
- **Shell-form CMD:** the shell swallows the stop signal, so shutdowns are killed instead of graceful.
  And uvicorn listening on 127.0.0.1 is unreachable from outside the container.

### EXERCISE 1 · Write a good Dockerfile

Fix all five. Start `FROM python:3.12-slim`; copy and install `requirements.txt` **before** copying
`helpdesk/` and `data/`; add a non-root user; end with
`CMD ["uvicorn", "helpdesk.api:app", "--host", "0.0.0.0", "--port", "8000"]`. Don't mention the API key at all.
"""),
    code('''DOCKERFILE = """FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HELPDESK_EMBEDDER=keyword
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY helpdesk/ helpdesk/
COPY data/ data/
RUN useradd --create-home helpdesk
USER helpdesk
EXPOSE 8000
CMD ["uvicorn", "helpdesk.api:app", "--host", "0.0.0.0", "--port", "8000"]
"""''',
         '''DOCKERFILE = checks08.BAD_DOCKERFILE   # TODO: replace with your fixed Dockerfile (a string)'''),
    code('''checks08.check_exercise_1(DOCKERFILE);'''),
    md("""
Compare yours with the repo's `Dockerfile`, which also has a `HEALTHCHECK`, and read `.dockerignore`
and `compose.yaml`. If Docker is available (Codespaces, or your laptop), the next cell builds the image
and smoke tests the container. Otherwise it runs the same smoke test against a server started in this notebook.
"""),
    code('''print((ROOT / "compose.yaml").read_text())'''),
    code('''def docker_up():
    if not shutil.which("docker") or subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        return False
    build = subprocess.run(["docker", "build", "-q", "-t", "helpdesk:lab08", "."], capture_output=True, text=True)
    if build.returncode != 0:
        print("docker build failed, so this cell falls back to a local server:\\n", build.stderr[-600:])
        return False
    subprocess.run(["docker", "rm", "-f", "hd-lab08"], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", "hd-lab08", "-p", "8766:8000", "-e", "LLM_PROVIDER=mock",
                    "helpdesk:lab08"], check=True)
    return True

if docker_up():
    where = "the container"
else:
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(api.create_app(api.Settings(), desk=api.default_desk(llm)),
                                           port=8766, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    where = "a server in this notebook (no Docker here)"

problems = smoke_test.smoke("http://127.0.0.1:8766", "dev-key-123", wait_s=60)
print(f"smoke test against {where}:", "passed" if not problems else problems)
print(smoke_test.requests.get("http://127.0.0.1:8766/readyz").json())'''),

    md("""
## Part C · The eval gate in CI

Unit tests check that the code does what you wrote. They can't tell you that a prompt change made the
answers wrong. So the release pipeline also runs the **eval gate**: Lab 02's golden questions and Lab 03's
red-team attacks, against the exact prompt version about to ship. Thresholds live in
`data/evals/gate.json`; the gate exits non-zero on a miss, which stops the pipeline.
"""),
    code('''print((ROOT / "data/evals/gate.json").read_text())
print((ROOT / ".github/workflows/release.yml").read_text()[:1500], "...")'''),
    code('''gate = {}
for alias in ("production", "canary"):
    print(f"===== gate for '{alias}'")
    gate[alias] = eval_gate.main(["--prompt", alias, "--out", f"results/gate_{alias}.json"])
    print("exit code:", gate[alias], "\\n")'''),
    md("""
The gate **holds v13**: the new rule says refunds take 5 working days, but the policy (and the help
centre) says up to 10. The model believes its system prompt over the retrieved sources, so the
"helpful" rule overrides the truth. R07 and R10 are marked `must_pass`: questions where a wrong answer
costs real money or trust.

(With the mock, the gate is a smoke test: the mock is built to repeat facts from the system prompt, as
real models tend to. With Claude, it's a real quality bar. Add `ANTHROPIC_API_KEY` as a repository secret
and `release.yml` uses it.)
"""),

    md("""
## Part D · Canary buckets

Suppose v13 is fixed and you want to try it on **5%** of customers. Which customers? The choice must be:

- **sticky**: the same customer gets the same version on every request (no flip-flopping answers);
- **growable**: going 5% → 20% → 100% keeps everyone already in;
- **fresh per release**: v14's 5% shouldn't be the same unlucky customers as v13's.

Python's `hash()` fails the first rule: it changes every time Python restarts (try it in two sessions).

### EXERCISE 2 · Write `in_canary(user_id, percent, salt="v13")`

Hash `f"{salt}:{user_id}"` with SHA-256, take the first 8 hex characters as an integer, `% 10000`, and
return whether that bucket is `< percent * 100`.
"""),
    code('''import hashlib

def in_canary(user_id, percent, salt="v13"):
    bucket = int(hashlib.sha256(f"{salt}:{user_id}".encode()).hexdigest()[:8], 16) % 10_000
    return bucket < percent * 100''',
         '''import hashlib

def in_canary(user_id, percent, salt="v13"):
    # TODO
    return None'''),
    code('''checks08.check_exercise_2(in_canary);'''),
    code('''in_canary = checks08.use(in_canary, reference08.in_canary, "in_canary", "PC-100231", 5)
print({u: in_canary(u, 5) for u in ["PC-100231", "PC-100268", "PC-100305"]})
print("share of 10,000 customers in a 5% canary:", sum(in_canary(f"PC-{i:06d}", 5) for i in range(10_000)) / 10_000)'''),

    md("""
## Part E · Canary analysis

On 2 December, v13 ran as a 10% canary for two hours (before anyone ran the gate). Every request was
logged with its version, category, latency, errors, and a verdict from Lab 06's validated judge on a sample.
"""),
    code('''canary = D.load_canary()
print(D.version_metrics(canary))
canary.pivot_table(index="category", columns="version", values="judge_pass", aggfunc="mean").round(2)'''),
    md("""
v13 is **faster** (shorter answers) with the **same error rate**. A dashboard of latency and errors would
say "promote". Only the quality column shows the problem, and only per category does it shout.

### EXERCISE 3 · Write `canary_verdict(df, base, cand)` → `("promote" | "rollback", reasons)`

Roll back if any of these hold (one reason each):
1. the canary's error rate is more than **1 point** above the baseline's;
2. its p95 latency is more than **1.2×** the baseline's;
3. its overall quality (`judge_pass` rate) is more than **3 points** below;
4. any category with at least **20** canary requests has quality more than **10 points** below the baseline's in that category.
"""),
    code('''def canary_verdict(df, base="v12", cand="v13"):
    b, c = df[df.version == base], df[df.version == cand]
    reasons = []
    if c.error.mean() > b.error.mean() + 0.01:
        reasons.append(f"error rate {c.error.mean():.1%} vs {b.error.mean():.1%}")
    if c.latency_s.quantile(0.95) > b.latency_s.quantile(0.95) * 1.2:
        reasons.append("p95 latency up more than 20%")
    if b.judge_pass.mean() - c.judge_pass.mean() > 0.03:
        reasons.append(f"quality {c.judge_pass.mean():.0%} vs {b.judge_pass.mean():.0%}")
    for cat, group in c.groupby("category"):
        if len(group) >= 20:
            drop = b[b.category == cat].judge_pass.mean() - group.judge_pass.mean()
            if drop > 0.10:
                reasons.append(f"{cat} quality down {drop:.0%}")
    return ("rollback" if reasons else "promote"), reasons''',
         '''def canary_verdict(df, base="v12", cand="v13"):
    b, c = df[df.version == base], df[df.version == cand]
    reasons = []
    # TODO: the four rules
    return None'''),
    code('''checks08.check_exercise_3(canary_verdict);'''),
    code('''canary_verdict = checks08.use(canary_verdict, reference08.canary_verdict, "canary_verdict", canary)
print(canary_verdict(canary, "v12", "v13"))'''),

    md("""
## Part F · Break it: the 3 December incident

Next day, someone reads "faster, same error rate" in the canary chat, decides v13 is "just a prompt
tweak", and moves the **production** alias to v13 at **13:50**, skipping the gate. Nobody looks at the
quality column. Refund questions start getting "5 working days".

PowerCo's SLO: **99.5%** of answers are good (no error, judge pass) over 30 days. The **error budget** is
the other 0.5%. The **burn rate** says how fast it's being spent: 1 means the budget lasts exactly 30 days;
14.4 means an hour at this rate uses 2% of the month's budget. That's worth waking someone up for.

Alert on **two windows at once**: the last 60 minutes (is it serious?) **and** the last 5 minutes (is it
still happening?). The long window ignores short blips; the short one stops the alert as soon as it's fixed.
"""),
    code('''incident = D.load_incident()
incident[(incident.minute >= "13:45") & (incident.minute <= "14:20")].T'''),
    md("""
### EXERCISE 4 · Write `first_page(timeline, slo=0.995, threshold=14.4)`

`timeline` has one row per minute: `minute` ("13:50"), `requests`, `bad`. For each minute compute the
burn rate over the last 60 rows and the last 5 rows (`rolling(window, min_periods=1).sum()` on `bad` and
on `requests`; burn = bad / requests / (1 - slo)). Return the first `minute` where **both** are ≥ `threshold`,
or `None`.
"""),
    code('''def first_page(timeline, slo=0.995, threshold=14.4):
    budget = 1 - slo
    burn = {}
    for name, w in (("long", 60), ("short", 5)):
        burn[name] = timeline.bad.rolling(w, min_periods=1).sum() / timeline.requests.rolling(w, min_periods=1).sum() / budget
    paging = timeline[(burn["long"] >= threshold) & (burn["short"] >= threshold)]
    return None if paging.empty else paging.minute.iloc[0]''',
         '''def first_page(timeline, slo=0.995, threshold=14.4):
    budget = 1 - slo
    # TODO
    return None'''),
    code('''checks08.check_exercise_4(first_page);'''),
    code('''first_page = checks08.use(first_page, reference08.first_page, "first_page", incident)
page_at = first_page(incident)
b = D.burn_rates(incident)
print(f"v13 went to production at 13:50. The alert pages at {page_at}.")
b[(b.minute >= "13:48") & (b.minute <= "14:20")][["minute", "production", "requests", "bad", "burn_long", "burn_short"]]'''),
    md("""
14 minutes from release to page. The on-call engineer acknowledges, opens the runbook, and rolls back
at 14:12; the short-window burn drops at once, so the alert clears on its own. Step 1 is not "find the bug".
It's **roll back**: restore the last good version first, investigate after.

### EXERCISE 5 · Write `rollback(registry, alias)`

`registry.history[alias]` lists every version the alias has pointed at, oldest first (the last is the
current one). Remove the last entry, point `registry.aliases[alias]` at the new last one, and return it.
If there's no earlier version, raise `ValueError`.
"""),
    code('''def rollback(registry, alias):
    past = registry.history.get(alias, [])
    if len(past) < 2:
        raise ValueError(f"nothing to roll back to for {alias!r}")
    past.pop()
    registry.aliases[alias] = past[-1]
    return past[-1]''',
         '''def rollback(registry, alias):
    # TODO
    return None'''),
    code('''checks08.check_exercise_5(rollback);'''),
    code('''def _rollback_works(fn):
    r = PromptRegistry.load(); r.promote("production", "v13")
    try:
        return fn(r, "production") == "v12"
    except Exception:
        return False
if not _rollback_works(rollback):
    print("note: rollback is not finished, so the next cells use the reference version.")
    rollback = reference08.rollback

registry = PromptRegistry.load()
registry.promote("production", "v13")                     # 13:50, the bad release
print("production ->", registry.resolve("production"))
print("14:12 rollback ->", rollback(registry, "production"))
desk = api.default_desk(llm, prompt_version="production", registry=registry)
print("HelpDesk now serves", desk.prompt_version, "|", desk.answer("How long does a refund take?")["answer"])'''),
    md("""
**What this teaches:**
- "It's only a prompt change" is how most LLM incidents start. Prompts go through the **same gate** as code.
- Latency and error dashboards can't see wrong answers. Put a **quality** signal (judge pass rate on a
  sample of live traffic) next to them, and alert on it.
- Rollback must be **boring**: one command, rehearsed, and the first step of every runbook. Aliases make it
  instant because nothing is rebuilt or redeployed.
- After the incident, write the post-mortem *without blame*, and add what was missing: the gate is now
  required to move `production` (branch protection on the registry file), and R07/R10 are `must_pass`.
"""),

    md("""
## Part G · Wrap-up
"""),
    code('''(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "lab08.json").write_text(json.dumps({
    "provider": llm.provider,
    "dockerfile_problems": D.lint_dockerfile(DOCKERFILE),
    "smoke_test_problems": problems,
    "gate_exit_codes": gate,
    "canary_v13": canary_verdict(canary, "v12", "v13"),
    "incident_first_page": page_at,
    "production_after_rollback": registry.resolve("production")}, indent=2))
print("Saved results/lab08.json")
try:
    server.should_exit = True
except NameError:
    subprocess.run(["docker", "rm", "-f", "hd-lab08"], capture_output=True)'''),
    md("""
### Reflect
1. The gate takes a few minutes. Someone asks to skip it for an urgent fix. What do you say?
2. A canary of 5% for 2 hours gave ~400 requests. Was that enough to see the refund problem? Enough to see a 2-point drop? (Lab 06, Part D.)
3. Which signals would you put on HelpDesk's one-page dashboard? Which ones page a person, and which ones only open a ticket?

### Stretch tasks
- **Real pipeline:** make the repo public, add `ANTHROPIC_API_KEY` as a secret, and run `release.yml` from the Actions tab. Watch the gate hold v13.
- **Automatic canary:** write a loop that moves the canary 1% → 5% → 25% → 100%, running `canary_verdict` at each step, and rolls back by itself.
- **Deploy it:** push the image to a container host with a free tier (Cloud Run, Fly.io, Render…), set the env vars there, and run `tools/smoke_test.py` against the public URL.
- **Shadow traffic:** send a copy of live questions to the candidate without showing its answers to customers. When is that better than a canary?

## You've finished the course

Over eight labs, HelpDesk went from one API call to a measured, secured, scalable service with a safe
release path. Your `results/` folder has a JSON summary from every lab: a record of what you built.
"""),
]
