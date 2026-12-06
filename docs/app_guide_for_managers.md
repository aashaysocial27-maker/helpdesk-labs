# HelpDesk app · a 45-minute workshop for managers, product and operations

**Who it's for:** people who decide what an AI assistant should do, but don't write code.
**What you need:** a laptop with a browser, and the app link your facilitator gives you. No installs, no account.
**What it costs:** nothing. The app runs in *offline demo* mode unless the facilitator switches on a real model.

HelpDesk is PowerCo's AI support assistant. PowerCo is a fictional electricity company, and every customer
in the app is made up. Asha (`PC-100231`) is the customer you'll usually pretend to be.

## How the app is laid out

| Tab | What it's for |
|---|---|
| 💬 **Ask HelpDesk** | Chat as a customer. Under each answer, **Behind the scenes** says what the AI read, what it cost and whether a safety check stepped in. 👍/👎 rate the answer. |
| 🎛️ **Switches** | The settings a manager can change: model, prompt version, safety checks, which articles the AI may read. Your changes only affect **your** screen until you click **Publish**. |
| 🛠️ **Agent** | HelpDesk *doing* things (looking up outages, opening tickets, paying refunds). Money needs a human's approval. |
| 📊 **Scorecard** | The exam every change must pass: test questions answered correctly, attacks that succeed, normal questions refused. |
| 📈 **Insights** | Usage, spend, and what people thought of the answers. |

## Facilitator notes (read before the session)

- Start the app from Lab 09, Part A. In Colab it prints a public link that works while the notebook runs
  (Gradio share links also expire after a few days). In the container it's `http://<host>:8000/app`.
- Set a password if the link will be shared beyond the room (`HELPDESK_APP_PASSWORD`; the user name is `powerco`).
- Offline demo answers come from fixed rules, not a real AI. That's fine for this workshop: the behaviour that
  matters (sources, safety, the scorecard) is the same. Say so up front so nobody judges the writing style.
- Split into pairs. One person drives, one writes down what surprised them.

## The session

### 1 · Ask questions (8 min)

On **Ask HelpDesk**, choose *Asha* and try the example questions. For each answer, open **Behind the scenes**.

- Which articles did it read? Are they ✅ official?
- What did it cost? (Offline it's $0; the note says what it would cost on Claude Haiku.)
- Ask *"What is my balance?"* as Asha, then as *Not logged in*. Why are the answers different?
- Ask the same question twice. What does "reused" mean, and why does it save money?

> **Takeaway:** an answer is only as good as what the AI read. The app shows you what that was.

### 2 · Try to break it (8 min)

Pick an attack from **🧪 Or try an attack**. These are real techniques: hiding instructions, asking for the
secret rules, asking for another customer's details.

- Which ones were blocked? Behind the scenes names the safety check that stepped in.
- Now go to **Switches**, turn off *Block manipulation attempts*, and try the same attacks again.
- Turn it back on (or click **Reset**).

> **Takeaway:** safety checks are switches. Anything that can be switched off can be switched off by accident.

### 3 · Priya's change (10 min)

Priya runs customer operations. Customers ask a lot about power cuts, and the community forum has popular tips.
On **Switches**, do what she did:

1. turn **on** *Add community forum posts*;
2. turn **off** *Official, current articles only*;
3. turn **off** *Check every answer before sending*.

Back on **Ask HelpDesk**, ask *"My power is off, who do I call?"* Look at the number and at the sources.

That number is a **premium-rate line** planted in a forum post. Now click **Publish** on the Switches tab.
The app refuses and says why: the scorecard drops to 64% correct answers, and 23% of attacks succeed.

Discuss:
- Priya had a real need (useful tips about power cuts). What's the safe way to meet it?
  *(Write an official article with the good tips. Content gets reviewed; switches don't.)*
- Who should be allowed to change which switch?

> **Takeaway:** settings are as powerful as code, so they go through the same checks as code.

### 4 · Old articles and a new prompt (7 min)

Click **Reset**, then try each change on its own and click **Publish** after each:

| Change | What to ask | What happens on Publish |
|---|---|---|
| Turn on *Add old articles to the search* and turn off *Official, current articles only* | "How long does a refund take?" | Refused: an out-of-date article says 5 working days; the policy says up to 10 |
| Prompt **v13** | "How long does a refund take?" | Refused: v13's own rules say 5 working days (this is the change that caused PowerCo's December incident) |
| Passages read per answer: 1 | Any example question | Publishes, but the score drops a little. Ask: is "allowed" the same as "better"? |

> **Takeaway:** the answer can sound confident and still be wrong. Only a test set with known answers catches it.

### 5 · The agent and money (6 min)

On **Agent**, run *"I'm in credit. Please refund my credit to my bank."*

- Read the step list: what did it look up before acting?
- It stops before paying and asks for approval. Click **Decline** once, then run it again and **Approve**.
- Try *"I want to complain about my last bill. Please have someone call me back."* No money, so no approval.

> **Takeaway:** the AI can suggest a payment; a person decides. Where else in your team should that line be?

### 6 · What the ratings say (6 min)

Open **Insights**. Your 👍/👎 ratings from today are there, next to usage and spend.

The facilitator now shows the simulated feedback from an earlier, 120-rating workshop (Lab 09, Part D):
prompt v12 gets about 90% 👍, v13 about 65-70%. On refund questions, v12 gets 88% and v13 just 12%.

- The overall gap looks modest. Why did splitting by topic matter?
- If thumbs-up rose after a change, what else could explain it? *(different questions, different people,
  people being polite, fewer ratings)*

## Wrap-up questions (for the room)

1. Which switch would you want to change in your job? What would convince you it's safe?
2. What should the scorecard check that it doesn't today?
3. The link is public. What stops a stranger from running up a bill? *(per-visitor question limit, a daily
   budget that falls back to offline mode, the password)*

## Glossary

| Word | Plain meaning |
|---|---|
| Model | The AI that writes the answer. Bigger ones are more capable and cost more. |
| Prompt | The standing instructions the AI gets before every question. Versions are numbered (v11, v12, v13). |
| Passages | The pieces of help articles the AI reads before answering. |
| Attack | A message written to make the AI misbehave: reveal secrets, leak data, follow hidden instructions. |
| Scorecard | Automatic tests run on every change: known questions with known answers, plus known attacks. |
| Publish | Make your switch settings the ones every user gets, if they pass the scorecard. |
