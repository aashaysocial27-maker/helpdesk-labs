# Lab 04 in the app · Limits and caching (15 min)

**What's new:** HelpDesk **reuses** answers to repeated questions, and **slows down** anyone asking too fast.

## 1 · Reused answers (4 min)

Ask *"How do I report a power cut?"* twice. The second time, Behind the scenes says **Reused an earlier
answer**: no AI call, no cost, almost no wait. **📈 Insights** counts reused answers.

Turn off **Reuse answers to repeated questions** in **Switches** and ask again: a fresh (paid) answer each time.

## 2 · Too many questions (3 min)

Click an example question and **Send**, then another, as fast as you can. After about five quick questions,
HelpDesk asks you to wait a few seconds.
Each visitor has their own allowance, so one person (or one broken script) can't run up the bill or
slow everyone else down. **Insights** counts how often this happened.

## 3 · Reuse gone wrong (6 min)

*Facilitator: the engineer runs the "cache key" cell in the notebook's See it in the app part.*

As **Asha**, ask *"What is my balance?"*. Switch to **Ben** and ask the same. With the engineer's
"simpler" change, **Ben is shown Asha's balance**. The same question isn't the same answer when it
depends on who is asking. The engineer puts the safe version back; Ben now sees his own.

> **Takeaway:** reusing answers saves real money, and is also the easiest way to show one customer
> another's data. Personal answers need to be kept per customer, or not reused at all.

## Discuss

1. Which of your team's questions have the same answer for everyone? Which never do?
2. What's a fair limit per person for a public demo? For customers?

**Next lab:** HelpDesk stops only answering and starts *doing* things.
