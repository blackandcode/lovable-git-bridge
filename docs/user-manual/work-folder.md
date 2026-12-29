# The work folder

What is in `~/.lovable-git-bridge`, why a copy of your production repository is there, and what you can delete.

## In short

- The bridge never works in the folders that you have open. For each task it checks out a **separate folder** of the same repository, and removes it afterwards.
- That is the "copy of production". It is a [Git worktree](https://git-scm.com/docs/git-worktree), not a second clone.
- `scratch` holds small helper files. Nothing in it is your code, and nothing in it has to be kept.
- Nothing runs in the background. The bridge works only while one of its commands runs.

## What is there

```text
~/.lovable-git-bridge/
├── projects.json           your connections and their settings
└── work/
    └── my-app/             one folder for each connected project
        ├── production/     a worktree of the production repository, only during a delivery
        ├── lovable/        a worktree of the Lovable repository, only during an import
        ├── logs/           output of the checks, and patches
        ├── scratch/        helper files for Git
        └── lock            so that two commands do not work at the same time
```

`LOVABLE_GIT_BRIDGE_HOME` puts all of this in another place.

It is normal that `production/` or `lovable/` is missing. Between two deliveries, both are.

## Why there is a copy of production

A delivery needs a branch in the production repository, with files checked out, so that Claude can settle conflicts, commit and run the checks. In your own clone, that would mean switching your branch while you work there. So the bridge does the equivalent of this:

```sh
git -C ~/projects/my-app-production worktree add --no-track \
    -b feature/customer-filters ~/.lovable-git-bridge/work/my-app/production origin/main
```

A worktree is a second set of checked out files for **one** repository:

| | Your clone | The worktree of the bridge |
| --- | --- | --- |
| Files | Its own | Its own |
| Branch | The one you work on | The branch of the delivery |
| Commits, branches, remotes | In its `.git` folder | The same ones: `.git` is only a small file that points to your clone |

Three things follow from this:

- A commit in the worktree is at once in your clone too. `git branch` there lists the branch of the delivery.
- Git checks out a branch in only one place. While the delivery is open, you cannot switch your clone to its branch.
- If you move or delete your clone, the worktree stops working.

**Why is it so large?** Mostly because of the checks. If they install dependencies and build, then `node_modules`, `dist` and test reports are written there. The history of the repository is not copied.

## What happens in a delivery

| Step | `lovable/` | `production/` | On the servers |
| --- | --- | --- | --- |
| `import` | Appears, on the newest Lovable main without a branch. The changes of production are merged into it. Removed after the push | – | New commit on Lovable main, if there was something new |
| `accepting`, `accepted` | – | – | Lovable accepts the draft. The bridge records which commits it brought |
| `branch` | – | Appears, on a new branch from the newest production main. The feature is put into it, not committed yet | – |
| Claude commits | – | One or more commits | – |
| `check` | – | Your checks run here. Their output goes to `logs/` | – |
| `submit` | – | Stays, for corrections and reviews | The branch is pushed, the request is opened |
| `finish`, after the merge | Appears and is removed again, as in `import` | Removed, and the local branch as well once the server has all of it | New commit on Lovable main, if production changed something |

When a step needs a decision, for example because both sides changed the same line, the folder stays until this is settled. `lovable-git-bridge status` names it.

After each step, the progress is also written into the delivery record. The record is **not** in the work folder. It is in the Lovable repository, see [the record](../development/how-it-works.md#the-record). That is why the work folder can be replaced, and why another computer can go on.

## What scratch is

Small helper files for Git, none of them your code:

- `rules-…` is an empty Git repository that holds one list of rules, for example what never travels or what is a secret. The bridge asks Git which files match, so your rules work exactly as in a `.gitignore`. There is one folder for each different list, with about 100 KB each. When you change a rule, a new one appears and the old one is no longer used.
- `index-…` and `tmp…` exist for less than a second.

## What logs holds

- `DELIVERY-DATE.log`: the output of the checks of a delivery. `import-DATE.log`: the same for an import.
- `production-DATE.patch` or `lovable-DATE.patch`: what was not committed when a worktree was removed. Get it back with `git apply FILE`. Files that Git ignores are not in it.

The bridge does not delete old logs.

## What you can delete

First look at `lovable-git-bridge status`, and let no command of the bridge run.

| What | Can it go? |
| --- | --- |
| `scratch/` | Always. It is made again when it is needed |
| `logs/` | Yes, if you do not need the output or a patch any more |
| `node_modules`, `dist` and reports in `production/` | Yes. The next check may have to install and build again |
| `production/` during a delivery | Better not. What was committed is safe in your clone, and the bridge makes the folder again. What was **not** committed is lost |
| `lovable/` during an import | Better not. Decisions that you made there are lost. Give the import up instead: `lovable-git-bridge import --abort` |
| `projects.json` | No. The bridge would no longer know your projects |

To end a delivery and have its folder removed, tell Claude: "Give up this delivery." To disconnect a whole project: "Remove the project my-app." Both repositories stay as they are.

## Working in these folders yourself

You can open `production/` in your editor, look at the feature, run the app and commit on the branch. Then say "resume", and Claude checks it again. Please do not switch the branch there, and do not keep anything of your own in it: the folder is removed at the end of the delivery.

## More

[All commands](commands.md) · [How files travel between the repositories](../development/how-it-works.md#carrying-files-without-history), for developers of the plugin
