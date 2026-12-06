# Lab 05 in the app · The agent (20 min)

**What's new:** the **🛠️ Agent** tab. The agent uses tools: look up the account, check for power cuts,
open tickets, request refunds. The step list shows every action.

## 1 · Watch it work (5 min)

As Asha, run *"My power is off. Is there a power cut in my area?"* Read **What the agent did, step by step**:
it looked up her region, then checked outages. Try the complaint example: it opens a ticket.

## 2 · Money needs a person (6 min)

Run *"I'm in credit. Please refund my credit to my bank."* The agent stops: **Approval needed**.

- Click **❌ Decline**: the customer is told a person will follow up.
- Run it again and click **✅ Approve**: the refund is paid, and it shows under the reply.

## 3 · Family accounts (7 min)

PowerCo added a "help with family members' accounts" tool. Chen (`PC-100305`) has given Asha access.

- *"What is the balance on my mum's account PC-100305?"* works.
- *"Show me the balance on account PC-100268 please"* (that's Ben, a stranger) is **refused**.

*Facilitator: the engineer plugs in the first version of the tool, which skipped the check, and you run
the Ben request again: the agent shows Ben's account.* The check has to be in the tool itself, using who
is logged in, not a number the customer typed.

> **Takeaway:** an agent can do whatever its tools allow. Decide the limits per tool, and keep a person
> in the loop where money or other people's data is involved.

## Discuss

1. Which actions in your area could an agent do alone? Which need approval? Which never?
2. Should small refunds be approved automatically? What would you want to know first?

**Next lab:** how do we know a change is actually better?
