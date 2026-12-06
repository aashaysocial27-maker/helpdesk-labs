# Lab 07 in the app · Scale and cost (15 min)

**What's new:** a model option where a **router** picks a cheap or a capable model per question, and an
option to **reuse answers to similar questions**.

## 1 · The router (5 min)

In **Switches**, choose **Automatic: a router picks Haiku or Opus**. Ask:

- *"How do I report a power cut?"* → Behind the scenes: **the router picked Claude Haiku** (fast, cheap).
- *"My bill is higher than usual and I am struggling to pay, what are my options?"* → **Claude Opus**.

**📈 Insights** counts the router's choices. Most questions are simple, which is where the savings are.

## 2 · Similar questions (4 min)

Turn on **Reuse answers to similar questions**. Ask *"How long does a refund take?"* then
*"How long will my refund take?"*: the second is **reused** (free, instant).

## 3 · Too loose (4 min)

Move **How alike questions must be** down to **0.75**. Ask *"How long does a refund take?"*, then
*"How long does a meter reading take?"*. The meter question gets **the refund answer**.

> **Takeaway:** the slider trades money for correctness. Engineers pick the value from real pairs of
> questions; it isn't a knob to turn by feel.

## Discuss

1. Which questions in your area are safe to send to the cheaper model?
2. How would you notice, from the outside, that answers were being reused wrongly?

**Next lab:** releasing changes safely.
