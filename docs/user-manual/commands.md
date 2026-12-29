# All commands

What you can say to Claude, which command runs then, and what it changes.

**You do not have to remember any command.** Open Claude Code in your Lovable repository and say what you want. Claude picks the commands, runs them in the right order and asks when something has to be decided. In the examples, `my-app` is the name of your project and "Customer filters" the name of a draft.

- [Find it quickly](#find-it-quickly)
- [Four commands for Claude Code](#four-commands-for-claude-code)
- [How a delivery runs](#how-a-delivery-runs)
- Every command: [look](#look) · [production into Lovable](#production-into-lovable) · [deliver a draft](#deliver-a-draft) · [when it goes differently](#when-it-goes-differently) · [projects](#projects) · [repair](#repair)
- [Run a command yourself](#run-a-command-yourself)

## Find it quickly

| You want to | Say to Claude | Command behind it |
| --- | --- | --- |
| Know where things stand | "Where did we stop?" | `status` |
| See all your projects | "How are all my projects doing?" | `status --all` |
| Get production's newest code into Lovable | "Bring the newest production code into Lovable" | `import` |
| See how both sides differ | "How do Lovable and production differ?" | `compare` |
| Get a file back that production deleted | "Restore src/app.ts in Lovable, I still need it", then deliver it. [How](new-and-deleted-files.md#get-a-file-back-that-production-deleted) | `start` to `submit` |
| Look at a draft before you approve it | "Prepare Customer filters for review" | `start`, `import` |
| Deliver a draft | "I reviewed Customer filters. Accept and deliver it" | `start` to `submit` |
| Deliver and merge | "I reviewed Customer filters. Accept and deliver it, and merge it as soon as you can" | The same, with `submit --merge when-ready` |
| Deliver work that was made without a draft | "Deliver everything on Lovable main as Work of this week" | `start "Work of this week" --everything` |
| Go on after the merge | "Resume the delivery" | `finish` |
| Add a correction to an open request | "Add the correction from Lovable to the open request" | `more` |
| End a delivery | "Production rejected Customer filters, because …" | `close` |
| Take a rejected feature out of Lovable | "Take Customer filters out of Lovable again" | `take-back` |
| Change a setting | "Run npm test before every request of my-app" | `project set` |

## Four commands for Claude Code

Plain words are enough. If you want to be sure that Claude uses the plugin, type one of these:

| Type | For | Example |
| --- | --- | --- |
| `/lovable-git-bridge:setup` | Connect a project, change or remove it | `/lovable-git-bridge:setup my-app` |
| `/lovable-git-bridge:deliver` | Deliver one draft, resume or end a delivery | `/lovable-git-bridge:deliver Customer filters ACME-142` |
| `/lovable-git-bridge:sync` | Production into Lovable, or everything on Lovable main | `/lovable-git-bridge:sync in` |
| `/lovable-git-bridge:status` | Look, change nothing | `/lovable-git-bridge:status all` |

Naming a draft after `deliver` is not yet an approval. Claude accepts a draft only after you said that you reviewed and approve it.

## How a delivery runs

```text
start → import → accepting → (Lovable accepts the draft) → accepted
      → branch → (Claude commits) → check → submit → (your team merges) → finish
```

One sentence from you starts this chain. It stops by itself when a decision is needed, and always at the open request, because your team reviews it. After the merge you say "Resume the delivery".

Only one delivery is in progress at a time for each project. The bridge records every step, so you can close Claude Code at any point.

## Look

These change no code and no branch.

### status

Shows the newest commits of both sides, the delivery in progress, what its request waits for, what comes next, and what is on Lovable main but not in production.

> "Where did we stop?" · "Is my request merged?" · "What is on Lovable main that production does not have?"

- `status --all`: all connected projects
- `status --json`: the same for scripts

### compare

Compares both repositories file by file: newer in production, newer in Lovable, only on one side, changed on both, and what never travels. It is part of the setup, and useful whenever you want to see all differences.

> "How do Lovable and production differ?"

### doctor

Checks Git, Python, `gh`, `glab` and every connected project.

> "Check whether Lovable Git Bridge is set up correctly"

## Production into Lovable

### import

Merges what changed in production since the last time into Lovable main, and **pushes it there directly**, without a request. Work that only Lovable has stays. Nothing changes in production.

New, changed, renamed and deleted files all arrive. A file that production deleted is deleted in Lovable too, and no later delivery brings it back. If Lovable changed that file in the meantime, Claude asks you. [New and deleted files](new-and-deleted-files.md)

> "Bring the newest production code into Lovable" · "Sync Lovable with production"

You can do this at any time, also during a delivery. If the request of that delivery is already merged, say "Resume the delivery" instead: `finish` brings production in as well.

| Option | When | Say |
| --- | --- | --- |
| `import --continue` | Conflicts are settled | "The conflicts are settled, go on with the import" |
| `import --abort` | You do not want this import. Nothing was pushed | "Give the import up" |
| `import --again FILE` | Somebody restored an older version in Lovable, and you want production's again | "Bring production's version of src/app.ts in again" |
| `import --continue --without FILE` | Production's change in this file is left out on purpose | "Leave out what production changed in src/app.ts" |
| `import --no-checks` | Without the checks in `checks.lovable` | "Import without running the checks" |

Lovable does not run database migrations that arrive this way. The command names them.

## Deliver a draft

Claude runs these one after the other. You rarely need to name one of them.

### start

Begins a delivery and records the name, the draft, the issue and your approval. Nothing is accepted yet.

> "I reviewed Customer filters. Accept and deliver it for ACME-142" · "Prepare Customer filters for review"

- `--draft`, `--issue` and `--approval` hold the id of the draft, the issue and your own words of approval. Claude fills them in
- `start "Work of this week" --everything`: no draft, but all work on Lovable main that production does not have. Say: "Deliver everything on Lovable main as Work of this week"
- `start "Customer filters" --again ID`: a rejected feature once more. Say: "Deliver Customer filters again"
- `start "Work of this week" --everything --meant FILE`: a file went back to an older version on purpose

### accepting

Records where Lovable main is right before the draft is accepted. It refuses when no approval is recorded, or when Lovable does not have production's newest code yet. After it, Claude accepts the draft in Lovable, once.

**At that moment, database changes, storage settings and backend functions of the draft become live.** Claude tells you about them before.

> "I approve Customer filters, accept it"

`--approval` and `--issue` add what `start` did not have.

### accepted

Records which commits on Lovable main are your feature, so that work of others is not delivered with it.

> "I accepted Customer filters in Lovable myself, deliver it"

- `accepted --wait 120`: waits up to 120 seconds for the push of Lovable
- `accepted --only COMMIT`: exactly these commits
- `accepted --since COMMIT --to COMMIT`: everything between two commits
- `--by developer`: you said that the draft is accepted, not a Lovable tool

### branch

Makes a new branch from production's newest main and puts only this feature on it, in the [work folder](work-folder.md). Your own clone is not touched. Claude reads the result and commits it. Nothing is pushed yet.

> "Make the production branch for this delivery, and call it feature/customer-filters"

- `branch --continue`: after conflicts are settled
- `branch feature/customer-filters --existing`: takes over a branch that you made by hand

### check

First looks whether something is on the branch that must not reach production, such as secrets, private words or files that never travel. Then runs the commands of your setting `checks.production`, one after the other, and stops at the first that fails.

> "Run the checks for this delivery again"

It runs only the commands in that setting. If you want browser tests before every request, add them there: see [project set](#project-set).

### submit

Pushes the branch and opens **one** pull or merge request. It refuses when the last commit did not pass `check`. When you run it again, new commits go to the same request.

> "Open the request" · "Merge the request as soon as everything is approved" · "The request can be merged now"

- `--title` and `--body-file` hold the title and the description. Claude writes them; tell it when you want other words
- `submit --merge when-ready`: merges by itself when all approvals and checks are there
- `submit --merge now`: merges at once, or says what is missing
- `submit --draft`: opens it as a draft request
- `submit --url ADDRESS`: records a request that you opened by hand

Without `--merge`, nothing is merged.

### review

Asks GitHub or GitLab how the request stands, and records the answer. `status` shows the same.

> "What is my request waiting for?"

- `review --merged`: for a request that was opened by hand. Say: "The request is merged"

### finish

Checks that the request is merged. Then brings to Lovable what production accepted, with every change of the reviewers, and removes the work folder and the local branch. After that, the next delivery can start.

> "Resume the delivery" · "The request is merged, finish it"

- `finish --no-checks`: without the checks in `checks.lovable`

## When it goes differently

### more

Adds a later correction from Lovable to the branch of the open delivery. Claude then commits, checks and sends it to the same request.

> "The reviewer wanted another date format. I corrected and reviewed it in the draft Date format. Accept it and add it to the open request"

- `more --only COMMIT`: exactly these commits
- `more --since COMMIT --to COMMIT`: everything between two commits

### close

Ends a delivery that is not merged. The feature **stays on Lovable main**.

| Command | Meaning | Say |
| --- | --- | --- |
| `close rejected "reason"` | Production does not want it. No later request takes it along by itself | "Production rejected Customer filters, because it shows a private column" |
| `close abandoned "reason"` | You give up this delivery | "Give up this delivery" |
| `close unaccepted "reason"` | Lovable did not accept the draft | "The draft was not accepted, end the delivery" |

With `--request`, the open request on GitHub or GitLab is closed too. Say: "… and close the request as well".

### take-back

Takes a rejected or abandoned feature out of Lovable main, with a new commit that is pushed there. Later work stays. If later work builds on the feature, it stops, and Lovable has to remove it. Database changes are not undone.

> "Take Customer filters out of Lovable again"

`status` shows the ID that the command needs, for example `take-back 20261228-customer-filters`.

## Projects

### project add

Connects a Lovable repository with a production repository, both on this computer. Changes neither of them. Claude asks for what it cannot find out.

> "/lovable-git-bridge:setup my-app. The production repository is in ~/projects/my-app-production"

- `--lovable` and `--production`: the folders of both repositories
- `--set KEY=VALUE`: a setting, can be repeated
- `--profile FILE`: a prepared file with settings

### adopt

The last step of the setup: records what both sides have in common now. Changes no branch.

> "Record the starting point"

- `adopt --newer production FILE`: decides who has the newer version when `compare` could not tell
- `adopt --again`: replaces a starting point that is wrong. Needed only after a repository or target branch was exchanged

### project list and project show

All connected projects, and the settings of one.

> "Which projects are connected?" · "Show the settings of my-app"

### project set

Changes one setting. A list is written as JSON and **replaces** the old list. [All settings](../../skills/setup/references/settings.md)

> "Never share the folder docs/internal for my-app" · "Run npm run e2e before every request of my-app" · "Requests of my-app go to develop"

```sh
lovable-git-bridge project set my-app checks.production '["npm ci", "npm test", "npm run e2e"]'
```

### project rename

Gives a project another name on this computer. Settings and open work stay.

> "Rename the project my-app to shop"

### project remove

Forgets a project and deletes its work folder with the logs. Both repositories and the record of the deliveries stay. Refuses while a delivery is in progress.

> "Remove the project my-app"

## Repair

You need these rarely. Let Claude look at the situation first.

### record

Two computers changed the record of the deliveries without knowing of each other. `record mine` keeps the one of this computer, `record theirs` the shared one.

> "The bridge says that two machines changed the record. Compare both and tell me which one to keep"

### engine

Older copy scripts that work without a recorded starting point, file by file. They write into your own clones, so only use them with the [procedure](../../engine/PROCEDURE.md). New, changed and deleted files travel. Everything is staged for you to look at, and a file that both sides touched is a question. [More about deleted files](new-and-deleted-files.md#with-the-older-copy-scripts)

> "The record is lost, and compare is not enough. Bring both repositories together with the engine procedure"

## Run a command yourself

Claude Code puts `lovable-git-bridge` on its own path, so in a normal terminal the command is usually not found. In Claude Code, simply ask: "Run lovable-git-bridge status". For a normal terminal, use the full path of the file `bin/lovable-git-bridge` in a clone of this plugin.

- The folder you are in decides which project is meant. `--project my-app` names it.
- `--offline` works with what is known on this computer and pushes nothing. `submit`, `review`, `finish` and `take-back` need the network.
- `lovable-git-bridge import --help` explains one command.

| Exit code | Meaning |
| --- | --- |
| 0 | Done |
| 1 | Something has to be decided or done first. The output says what |
| 2 | Stopped by an error |
