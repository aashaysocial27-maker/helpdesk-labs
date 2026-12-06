# Lab 01 in the app · Prompts, cost and a test set (15 min)

**What's in the app now:** ask HelpDesk questions; see what each answer would cost; switch between three
prompt versions; sort customer messages into fixed fields; run the test set.

## 1 · Ask, and look behind the scenes (4 min)

On **💬 Ask HelpDesk**, try the examples. Open **Behind the scenes** for each answer.

- How many PowerCo facts did HelpDesk send with your question? It sends all of them, every time.
- What would one answer cost on Claude Haiku? And 1,000 answers?
- Ask *"Do you sell solar panels?"* The facts don't say, so HelpDesk says it doesn't know rather than guessing.

> **Takeaway:** the AI only knows what we send it. Sending everything works, but you pay for it on every question.

## 2 · A colleague's "improved" prompt (5 min)

In **🎛️ Switches**, choose **v2 · a colleague's 'improved' prompt**. Its changelog promised *"cheaper and
more consistent"*. Ask *"How long does a refund take?"* and *"How do I report a power cut?"*.

- Behind the scenes: fewer facts sent, so it **is** cheaper.
- The refund answer now says **5 working days**. PowerCo's policy says **up to 10**.
- The power cut answer: *"I don't have that information."* The facts about power cuts were cut off.

## 3 · The test set catches it (4 min)

Still on v2, open **📊 Scorecard** and click **Run the scorecard**: 25 questions with known right answers.

- v2 answers about **40%** correctly. Look at **by topic**: billing and payments are fine; refunds, power
  cuts, moving and tariffs are at 0%.
- Switch to **v3 · the fixed prompt** and run it again: back to 100%.

> **Takeaway:** a change that looks fine on three questions can break whole topics. Only a test set with
> known answers shows it, and the by-topic view points straight at the problem.

## 4 · Triage (2 min)

On **📨 Triage**, pick an example or paste a message. HelpDesk fills in four fixed fields: what it's
about, how urgent, whether a person must step in, and the account. Try a vulnerable customer with no power.

## Discuss

1. v2 was cheaper. What would you have needed to see before approving it?
2. Which topics would you add to the test set for your team?
3. Who should be allowed to change the prompt?

**Next lab:** instead of sending every fact, HelpDesk will *search* the help centre and show what it read.
