# Lovable Git Bridge

A Claude Code plugin for teams that build features in [Lovable](https://lovable.dev) and keep their production code in a repository of its own, with its own history, rules and reviews.

You review a draft in Lovable and say to Claude Code:

> I reviewed and approve "Customer filters" for ACME-142. Accept it and deliver it.

Claude brings the newest production code into Lovable, has Lovable accept exactly this draft, and opens one ordinary pull or merge request that holds only this feature. After the merge, everything that production accepted goes back into Lovable, with the changes of the reviewers. Your next draft builds on it.

- **Several drafts in parallel, one delivery at a time.** Other drafts, and work of others on Lovable main, never slip into a request.
- **Production sees nothing special.** No files, no commits and no branches of Lovable or of this plugin. The two histories stay unrelated.
- **Nothing is overwritten.** The bridge remembers what both sides had in common and lets Git merge the differences. When both changed the same place, it stops and asks.
- **It can be interrupted at any time.** Every step is recorded. "Resume" goes on from the last one that is certain, also on another machine.
- **Any number of projects**, each with its own rules and checks.

## Install

```sh
claude plugin marketplace add blackandcode/lovable-git-bridge
claude plugin install lovable-git-bridge@lovable-git-bridge
claude plugin install lovable@claude-plugins-official      # Lovable's own tools, for drafts
```

You need Git 2.38 and Python 3.9 on Linux, macOS or WSL, and for requests `gh` (GitHub) or `glab` (GitLab), signed in. Without them the bridge pushes the branch and you open the request yourself.

## Set up a project

Open Claude Code in your clone of the repository that Lovable syncs:

```
/lovable-git-bridge:setup acme
```

Claude finds out what it can, asks for the rest, compares both repositories with you, and records the common starting point. No branch is changed. Repeat it for every further project.

By hand it is:

```sh
lovable-git-bridge project add acme --lovable ~/code/acme-lovable --production ~/code/acme
lovable-git-bridge compare
lovable-git-bridge adopt
```

Your projects are saved in `~/.lovable-git-bridge/projects.json`, outside the plugin, so updates do not touch them. The rules and checks of a project are also kept in its record, so a second machine or developer gets the same ones. [All settings](skills/setup/references/settings.md).

## Use it

| You say | What happens |
| --- | --- |
| "Prepare Customer filters for review" | Lovable gets the newest production code, and you see the draft on it. Nothing is accepted |
| "I reviewed Customer filters. Accept and deliver it" | The whole way, up to the open request |
| "… and merge it as soon as you can" | The same, and it merges when everything required is there |
| "Where did we stop?" | The last certain step, and what it waits for |
| "Resume the delivery" | Goes on from there |
| "Sync the latest production changes into Lovable" | Only that direction |
| "Deliver everything on Lovable main" | Without a draft, for work that was made on main |

The skills are `/lovable-git-bridge:setup`, `:deliver`, `:sync` and `:status`. They use the command `lovable-git-bridge`, which Claude has while the plugin is enabled. Setup offers to allow this command and its working folder, so that Claude Code does not ask you for each step. For your own terminal, clone this repository and add its `bin` folder to your path.

## How it works

```mermaid
flowchart LR
  P[Production main] -->|import: complete shared state| L[Lovable main]
  L -->|starting point is recorded| A[Draft is accepted once]
  A -->|only the difference since then| B[Branch from the newest production]
  B --> R[One pull or merge request]
  R -->|review and merge by your team| P
```

More in [how it works](docs/how-it-works.md). The [functional specification](docs/functional-specification.md) has the scenarios that it was built for, and [known problems](docs/known-problems.md) has everything that went wrong on the way and what prevents it now.

## Safety

- Never pushes to production's main branch, never forces a push, never rewrites a published commit.
- Accepts a draft only after your explicit approval of exactly this one, and never twice. Without your words in the record, the bridge does not begin.
- Works in folders of its own. Your clones are never switched, reset or cleaned. Only when the Lovable clone is clean and on its main branch does it follow a push, as with `git pull`.
- What you leave out of a request on purpose stays in Lovable. What a reviewer takes out leaves Lovable too.
- Does nothing when a main branch no longer contains the commit where both sides were in step: that is the wrong repository, or a rewritten history.
- Secrets, CI files, `.lovable/` and personal settings of editors and agents never travel, even if they are committed.
- Asks before the live backend changes: Lovable applies a draft's database changes when the draft is accepted.

Two repositories do not make sharing legal: check that your production code may be used with Lovable before you connect it.

## Limits

- The bridge does not watch a request in the background. Say "resume" or "status".
- Lovable does not run migrations or deploy functions that arrive by Git. The bridge tells you when an import brings some.
- Submodules do not travel. Git LFS files travel as pointers only.
- `lovable-git-bridge engine`, for repositories without a known starting point, needs Bash 4.4 and rsync.

## Development

```sh
python3 tests/practice.py ~/practice  # a practice project, to try the whole way without any risk
python3 tests/run.py                  # the scenarios, with real repositories
python3 tests/simulate.py             # random work on both sides, every value is tracked
python3 tests/fuzz.py                 # the same with files and folders that move
python3 tests/interrupt.py            # stops a delivery at any moment, and goes on
bash tests/engine/run-cases.sh        # the history-based engine
python3 tests/engine/simulate.py
claude --plugin-dir .                 # try the plugin without installing it
claude plugin validate --strict .
```

A mistake is first written down as a failing test, then corrected, then added to [known problems](docs/known-problems.md). For a release, raise `version` in `.claude-plugin/plugin.json` and `lib/bridge/__init__.py`, and describe it in the [changelog](CHANGELOG.md): Claude Code updates installed plugins only when the version changes.
