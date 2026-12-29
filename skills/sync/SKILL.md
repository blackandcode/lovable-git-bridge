---
name: sync
description: Brings the newest production code into Lovable, or delivers everything on Lovable main without a draft. Use when the developer wants to sync, refresh or update Lovable from production ("sync the latest production changes into Lovable"), asks how both repositories differ, or wants to deliver work that was made directly on Lovable main instead of in a draft. For the delivery of one Lovable draft use the deliver skill.
argument-hint: "[in | everything NAME]"
---

# Sync both repositories

`lovable-git-bridge status` first. If a delivery is in progress, an import is still fine, a second delivery is not. If its request is merged already, `finish` brings production in, without questions about what was delivered.

## Production into Lovable

```sh
lovable-git-bridge import
```

It brings the complete state of production's shared files onto Lovable main: new, changed, renamed and deleted ones. Work on Lovable main that production does not have yet stays. Nothing else happens: no draft is accepted, no request is opened.

- It asks for decisions: [conflicts](${CLAUDE_PLUGIN_ROOT}/skills/deliver/references/conflicts.md), then `import --continue`. To give it up: `import --abort`; nothing was pushed.
- It says that everything is there: done, no commit is made.
- It says that files went back to what they were before an import: somebody restored an older version in Lovable, or deleted them. Ask whether that was meant. If not, `import --again FILE FILE` brings production's version in once more.
- It says that nothing of production's change is in a file: the folder was emptied, then `import --abort` and `import`. Only if the developer wants it left out: `import --continue --without FILE`.
- It deleted files: name them to the developer. If one is still needed, restore it in Lovable in a draft and deliver that. `never` is for files that belong only into Lovable, and has to be set before the import.
- It names migrations or functions: Lovable does not run them when they arrive by git. Tell the developer.

Then see whether [Lovable has received the push](${CLAUDE_PLUGIN_ROOT}/skills/deliver/references/lovable.md#has-lovable-received-a-push), and report: up to which production commit, how many files, what was decided.

## Everything on Lovable main, without a draft

For teams or phases in which work happens directly on Lovable main. The developer has to want all of it: `status` names the files, and the commits since the project was connected; `compare` shows older differences. If all of it is one draft, use the deliver skill instead.

```sh
lovable-git-bridge import                                  # first, so that every decision is made once
lovable-git-bridge start "Work of this week" --everything  # fixes what belongs to it
```

What was rejected before is left out, and `start` names it. If it names files that went back to an older version, ask as above; if that is meant, repeat it with `--meant FILE FILE`.

If part of it is not ready, do not use `--everything`: `start NAME`, then `accepted --only COMMIT COMMIT` with the commits that are ready.

Go on with step 5 of the [deliver skill](${CLAUDE_PLUGIN_ROOT}/skills/deliver/SKILL.md): `branch`, commit, `check`, `submit`, `finish`. All its rules hold here too.

## How both sides differ

`lovable-git-bridge compare` changes nothing. It tells apart: newer in production, newer in Lovable, only on one side, changed on both, and what stays on each side by the rules of the project.
