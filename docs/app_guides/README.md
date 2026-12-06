# HelpDesk app guides for managers, product and operations

Each lab ends with **See it in the app**: the engineer running the notebook gets a link to the HelpDesk
app with that lab's work plugged in. These guides are 15-20 minute sessions for people who don't code.
They only need the link.

| Lab | Guide | What's new in the app |
|---|---|---|
| 01 | [lab01.md](lab01.md) | Asking questions, prompt versions, cost, triage, the test set |
| 02 | [lab02.md](lab02.md) | The articles HelpDesk read, and out-of-date articles |
| 03 | [lab03.md](lab03.md) | Logging in, attacks, safety switches |
| 04 | [lab04.md](lab04.md) | Reused answers and "slow down" limits |
| 05 | [lab05.md](lab05.md) | The agent, and approving refunds |
| 06 | [lab06.md](lab06.md) | Comparing two set-ups: ship or hold? |
| 07 | [lab07.md](lab07.md) | Choosing the model per question, reusing similar answers |
| 08 | [lab08.md](lab08.md) | Prompt releases, canaries, and Publish |
| 09 | [../app_guide_for_managers.md](../app_guide_for_managers.md) | The full app: a 45-minute workshop |

## For the facilitator

- Run the lab notebook up to **See it in the app** (Colab: *Runtime → Run all*). The cell prints a public
  link; it works while the notebook runs. Set `HELPDESK_APP_PASSWORD` first to require a password
  (user `powerco`).
- The app uses the **offline demo** unless someone picks Claude in **Switches** (that needs an API key).
  Offline answers come from fixed rules, not a real AI: judge *what HelpDesk read and did*, not the writing.
- Changes in **Switches** affect only the person making them. Nothing anyone does in the app changes
  PowerCo's settings until Lab 08 adds **Publish**, and even then only if the tests pass.
- Every customer in the app is made up. Asha (`PC-100231`) and Ben (`PC-100268`) are the usual ones.
