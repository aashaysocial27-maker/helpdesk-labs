# Lab 08 in the app · Releases and canaries (15 min)

**What's new:** prompt **versions** from a registry (production, canary, v11-v13); a **canary** slider; and
**Publish**, which makes your switches everyone's settings only if they pass the release tests.

## 1 · Versions and aliases (3 min)

In **Switches**, **production** and **canary** are names that point at versions (today: v12 and v13).
Releasing or rolling back means moving a name: no new software.

## 2 · A canary (5 min)

Set **Canary** to 50%. Ask *"How long does a refund take?"* from two or three browsers (a private
window counts as a new visitor). Some visitors are told **5 working days**: Behind the scenes says they
were in the **canary group** and got v13. Each visitor always lands in the same group.

## 3 · Publish (5 min)

Set the canary back to 0, choose **v13**, and click **Publish for everyone**. **Refused**: 80% of
test questions right, target 85%. That's PowerCo's 3 December incident, stopped before it reached anyone.

Click **Reset to the published settings**, then **Publish**: the published settings pass and stay.

> **Takeaway:** new versions go to a few visitors first, and nothing ships, from code or from a switch,
> without passing the same tests.

## Discuss

1. What percentage would you start a canary at? What would make you stop it?
2. Who should be able to click Publish?

**Next lab (09):** the full app, with feedback ratings and spending limits. See the
[45-minute workshop](../app_guide_for_managers.md).
