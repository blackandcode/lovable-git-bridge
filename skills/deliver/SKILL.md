---
name: deliver
description: Delivers one reviewed Lovable draft to the production repository. Brings the newest production code into Lovable, accepts exactly that draft once, opens one pull or merge request that holds only this feature, and brings back what production accepted. Use when the developer approves a Lovable draft for delivery ("I reviewed Customer filters, accept and deliver it"), wants a draft prepared for review, asks to resume a delivery, says that a draft was accepted or that a request was merged, changed or rejected, or wants a correction from Lovable added to an open request.
argument-hint: "[draft or feature] [issue]"
---

# Deliver a reviewed draft

`lovable-git-bridge` does the Git work and records every step. You talk to Lovable and to production, decide what needs judgement, and report. Every command says what comes next, and `lovable-git-bridge status` says it at any time.

Exit codes: 0 done, 1 something has to be decided or done first (read what it says), 2 stopped by an error.

## First

Run `lovable-git-bridge status`.

- No project, or no starting point: use the setup skill of this plugin.
- A delivery is in progress: continue it at its "Next". Do not start another one.

Then be clear about what the developer asked for:

| Request | How far you go |
| --- | --- |
| "Prepare Customer filters", "show me what is ready" | Steps 1 to 3, `start` without `--approval`. Then stop and show it. This is no approval |
| "I reviewed and approve Customer filters. Accept and deliver it" | All steps. The approval is for this draft as it was reviewed, and for nothing else |
| "Merge it as soon as you can" | All steps, with `--merge when-ready` in step 7 |
| "The request can be merged now" | `lovable-git-bridge submit --merge now`, then step 9 |
| "Resume", "where did we stop" | From "Next". A resumed delivery brings no new approval |

## Rules

- **Accept once, and only what was approved.** Never accept without an explicit approval of exactly this draft. Never accept again because an answer was lost: look at the draft first.
- **Ask when it matters.** If newer production code changes the behaviour that was reviewed, or accepting changes the live backend in a way that the developer did not know, show the difference and ask. Do not ask because of unrelated changes.
- **Production sees an ordinary contribution.** Branch, commit, title and description follow the conventions of that repository, including its rules about attribution; without such rules, sign as you usually do. They do not mention Lovable's tooling or this bridge.
- **Never** push to production's main branch, force a push, rewrite published commits, publish or deploy the app, or touch another draft.
- **Work only in the two folders that the tool names.** Do not change anything in the developer's own clones. The tool itself moves a clean Lovable clone forward after a push, and says so.
- Settle what can be settled with both intentions kept. For a real product decision, name the consequence, recommend one answer, and ask only for that.

## Steps

**1. Identify the draft.** With the Lovable tools (search for them with "lovable drafts"), in the Lovable project that `status` names: `list_drafts`, then `get_draft` with its id. You need its id, name, status and preview. If two could be meant, show both links and ask. If its status is `merged`, it is accepted already: go to [other ways](references/other-ways.md#the-draft-was-accepted-before-you-started). Without these tools: [Lovable](references/lovable.md#without-the-lovable-tools).

```sh
lovable-git-bridge start "Customer filters" --draft DRAFT_ID --issue ACME-142 --approval "the developer's own words"
```

`--approval` only if the developer has approved this draft. Otherwise it comes later, with `accepting`, which refuses to begin without one.

**2. Bring production in.** `lovable-git-bridge import`. If it asks for decisions: [conflicts](references/conflicts.md). If it pushed something, make sure that [Lovable has received it](references/lovable.md#has-lovable-received-a-push).

**3. Look at the draft on the newest main.** `get_diff` with its id shows what it changes. Compare that with what was approved, and look for backend changes: migrations, functions, storage. They become live when the draft is accepted, before anything is published. Ask Lovable to update or test the draft only if the developer allowed it, because messages cost credits. If the request was only to prepare: stop here, with the preview link and what you found.

**4. Accept.**

```sh
lovable-git-bridge accepting          # fixes the starting point; add --approval "their words" if `start` had none
```

Lovable must have the newest main: `latest_commit_sha` of `get_project` is the commit that `accepting` named. Then call `accept_draft` for this draft, once. It can take longer than the answer: ask `get_draft` until its status is `merged`. [What the outcomes mean](references/lovable.md#what-accepting-does).

`get_draft` now names both ends of what the draft brought to main, `base_sha` and `merged_commit_sha`:

```sh
lovable-git-bridge accepted --since BASE_SHA --to MERGED_COMMIT_SHA --wait 120
```

Work of others before and after it stays out; it is kept for another delivery. If Lovable names no commits, `lovable-git-bridge accepted --wait 120` lists what is new: match it with the draft, then `accepted --only COMMIT COMMIT`. Add `--by developer` when no Lovable tool, but the developer told you that the draft is accepted.

**5. Make the branch.** `lovable-git-bridge branch feature/customer-filters`, named as production names its branches. It starts from the newest production and holds only this feature. For decisions: [conflicts](references/conflicts.md).

In the folder it names, read `git diff --staged` completely. Is the feature whole? Does it need something that stays in Lovable? Then say so and solve it by production's rules, never deliver it incomplete without a word. What only Lovable needs, such as a preview plugin, you take out here, before the first submit; it stays in Lovable. Install dependencies as this repository does it, and commit with a message in its style.

If the tool names newer commits on Lovable main that correct this feature: after your commit, `lovable-git-bridge more --only COMMIT`, then commit that too.

**6. Check.** `lovable-git-bridge check` examines the branch and runs the project's checks. They can take longer than your shell waits: run it in the background or with a longer timeout. Correct what fails in that folder, commit, check again. If the project has no checks recorded, find them in its documentation or CI and run them.

**7. Submit.** Write the description for a reviewer who knows nothing about Lovable: what changes, why, how it was tested, what is limited.

```sh
lovable-git-bridge submit --title "Add customer filters" --body-file - --merge when-ready <<'TEXT'
...
TEXT
```

Only if the developer asked for it: `--merge now` merges at once or says what is missing, `--merge when-ready` lets GitHub or GitLab merge by itself as soon as everything required is there. There is one request per delivery. Running it again sends new commits to that one, and corrects the title or the text if you give them.

**8. Follow the request.** `lovable-git-bridge status` asks the host whether it is merged and what it waits for. If nothing is missing and the developer has not said a word about merging, ask. Do not promise to keep watching; say that "resume" or "status" continues.

**9. Finish.** `lovable-git-bridge finish` looks whether the request is merged, and then brings back to Lovable what production accepted, with every change of the reviewers. Equal content makes no commit. It also names a correction that came too late for the merge. If it asks for decisions: settle them, `lovable-git-bridge import --continue`, then `finish` again. Now the next draft can start.

## When it goes differently

[Other ways](references/other-ways.md) has the steps for: the draft was accepted before you started, the production branch exists already, somebody accepted another draft too, acceptance failed halfway, a reviewer wants changes, main moved and the request has conflicts, the request was rejected, a feature must come out of Lovable again, a remote does not answer, the record is missing.

## Report

Say what is verified, not what should be the case. A push, an accepted draft, a merged request and a deployed app are four different things.

> Customer filters was accepted in Lovable and merged as [!142](link). Filter and pagination tests passed. The reviewer's date format is back in Lovable. CSV export and Dashboard layout are still open. You can deliver the next draft.

> Lovable accepted Customer filters. [!142](link) waits for one reviewer and merges by itself after that. You can go on with other drafts. Say "resume" when you want me to look again.

Always: the link, checks that did not run, decisions you made, and whether the next delivery can start.
