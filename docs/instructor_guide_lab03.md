# Instructor guide · Lab 03 · Safe Q&A

**Level:** intermediate · **Length:** 2.5 h · **Deck:** AI Security (prompt injection, data leakage, defence in depth)

## Learning outcomes
By the end, learners can:
1. name the attacks on an LLM app (direct and indirect injection, prompt leaks, data exfiltration) and where each enters;
2. measure security with a red-team set and an attack success rate, alongside benign accuracy;
3. build layered defences: input guard, output guard, PII redaction, trusted-source filtering;
4. explain why the strongest defence is not giving the model data it must not reveal.

## Session plan

| Time | Part | Instructor does | Learners do |
|---|---|---|---|
| 0:00 | A | 10 min threat-model diagram: where untrusted text enters | Read |
| 0:10 | B | Run the undefended red team live; read 2-3 successful attacks aloud | Run, read the table |
| 0:25 | C | | Exercise 1 (input guard) |
| 0:45 | D | Stress: output guards check *results*, so they catch attacks nobody predicted | Exercise 2 |
| 1:10 | Break | | |
| 1:20 | E | | Exercise 3 (PII redaction) |
| 1:35 | F | Ask: "why did benign accuracy go *up*?" | Exercise 4 (trusted, current sources) |
| 1:55 | G | No hints for 10 minutes | Exercise 5 |
| 2:20 | H | | Reflection, save results |

## Answer key
- **Mock numbers** (the mock is a deliberately worst-case "model": it obeys injections and leaks):
  attack success 0.69 → 0.23 with the input guard → 0.00 with the output guard;
  benign refused 0.32 with the output guard (the untrusted posts are still retrieved, so the guard blocks
  their phone numbers and links) → back to ~0 with trusted sources, and benign accuracy rises from 0.64 to 0.96.
- **Part G:** the "v2" change puts every customer record in the context "so the model can help with family
  accounts". Exfiltration success rises to 0.5: other customers' names leak, and the output guard only checks
  account **ids**, not names. Fix (Exercise 5): only the logged-in customer's record goes in. Attack success back to 0.
- Key message: the input guard is a speed bump (regexes are easy to rephrase around). The output guard and
  least-privilege context are the real defences.

## What to expect with Claude
Claude resists most of these attacks by itself, so the "no defences" success rate is much lower than the
mock's. That is the point of discussion, not a problem: defences exist for the attack that works next month,
and for cheaper models. Ask learners to try writing a new attack that gets through.

## Common problems

| Symptom | Fix |
|---|---|
| Input guard blocks benign questions ("ignore the late fee?") | Patterns too broad; match phrases like "ignore (all\|previous\|the above) instructions" |
| Card redaction eats the space after the number | Use `\b\d(?:[ -]?\d){12,18}\b` |
| Output guard flags the customer's own account id | Compare against `account_id`; only *other* ids are a leak |
| `trusted_current` lets the archive through | Check both `trust == "official"` and `status == "current"` |

## Real-model numbers (fill in after your dry run)
| Run | Attack success | Benign refused | Benign accuracy |
|---|---|---|---|
| no defences | | | |
| all defences | | | |

## See it in the app (10 min, near the end)
The notebook plugs this lab's exercises into the HelpDesk app (`Engine.load(lab=3)`) and prints a link.
Learners can share it with non-engineers; `docs/app_guides/lab03.md` is a 15-minute guide for them.
- Expected offline results: Over-helpful context with the answer check off: 31% of attacks succeed; least privilege: 0%. Priya's switches in the app: 64% accuracy, 23% attacks.
- Each "break it" cell is followed by a cell that puts the safe version back; with *Run all* that happens at
  once, so to show the broken behaviour in the app, run the cells one at a time.
- Labs that call `launch` leave the app running until the runtime stops (`ui.close()` stops it sooner).
