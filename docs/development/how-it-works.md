# How it works

## The idea

Two repositories hold the same application and share no commit. To bring them together safely, one question has to be answered for every file: what did both sides have in common when they were last in step? With that answer, Git's own three-way merge does the rest.

The bridge records the answer instead of guessing it. For each project it keeps a **base**: the state of production's shared files that Lovable main is known to contain.

| Step | What is merged | Afterwards |
| --- | --- | --- |
| `import` | The difference from the base to production's main, onto Lovable main | The base is production's main |
| `accepting`, `accepted` | Nothing. The commits on Lovable main before and after the draft are recorded | The feature is the difference between them |
| `branch` | This difference, onto a new branch from production's main | The branch holds the feature and nothing else |
| `finish` | First that part of the feature that was really in the request is added to the base, because Lovable has it already. Then the difference from the base to production's main, onto Lovable main | Lovable has what was accepted, with the changes of the reviewers |

Work on Lovable main that production does not have is a difference between the base and Lovable main. An import leaves it alone, and a delivery does not contain it, unless it is the one that is delivered. That is why a rejected feature, or a draft that somebody else accepted, cannot leak into the next request.

## Carrying files without history

The files of one side go to the other in commits that have no parent in either repository and belong to no branch. `git cherry-pick --no-commit` applies the difference between two of them, with rename detection and conflict markers as usual. The commit that is made afterwards has one parent: the main branch of the side it is made on. No commit of Lovable becomes an ancestor in production, and the other way round.

Rules decide what travels. They are applied to both states before they are compared, so a file that stays on one side never looks deleted on the other. A block in a shared file that belongs to Lovable, such as the one in `AGENTS.md`, is cut out in the same way.

In the code, this is `Files.carry` and `Files.put_on`:

1. List the files of a commit and take out those that never travel, such as `.env`, CI files and `.lovable/`.
2. Make two commits: the files before the change and the files after it.
3. Fetch them from the one clone on this computer into the other. The temporary name `refs/lovable-git-bridge/carry/…` is deleted right afterwards. What an interrupted command left behind, the next one removes.
4. Apply the difference between the two in the worktree.

### Scratch files

Helper files are in `~/.lovable-git-bridge/work/NAME/scratch`:

| Name | What it is | How long it stays |
| --- | --- | --- |
| `rules-…` | An empty Git repository that holds one list of rules | Until you delete it |
| `index-…` | A temporary Git index, to put a set of files together without touching a real one | Less than a second |
| `tmp…` | A folder to merge the text of one file, or a `rules-…` folder that is being made | Less than a second |

The rules for what never travels are written like a `.gitignore`. The bridge does not imitate them, it asks Git, with `git check-ignore`. In a real repository, its own `.gitignore` would have a say as well, so the bridge asks in an empty one that knows only this list, in `.git/info/exclude`. There is one for each different list: what never travels, what is a secret, what counts as backend, `ask_first`, and each path in `notes`. The name is a hash of the list.

## New and deleted files

Without a common state, a file that is only on one side has two possible meanings: this side made it, or the other side deleted it. A copy that cannot tell them apart either leaves deleted files behind or brings them back. The base answers it:

| In the base | Production | Lovable main | Meaning | `import` and `finish` |
| --- | --- | --- | --- | --- |
| No | Yes | No | New in production | Add it |
| No | No | Yes | New in Lovable | Leave it alone |
| Yes | No | Yes, unchanged | Deleted in production | Delete it |
| Yes | No | Yes, changed | Deleted there, changed here | Ask |
| Yes | Yes | No | Deleted in Lovable, not delivered yet | Leave it alone, and ask if production changed it |

Nothing in the code treats a deletion as a special case. It is a part of the difference that `Files.put_on` applies, and Git reports the fourth row, and a change in the fifth, as a conflict between deleted and modified. Three places look at it once more:

- `Bridge._settled`: such a conflict has no marks in the file, so silence is no answer. It needs a `git add` or a `git rm`.
- `Bridge._dropped`: after an import, every file that production changed or deleted must have arrived.
- `Bridge.undone`: a file that was restored in Lovable after an import deleted it is named before "everything" is delivered.

The [engine](../../engine/PROCEDURE.md) has no base and reads the same from the histories. The file on one side has to be a version that the other side once had and then deleted, and the side that has it must not have changed it since. A deletion has no second copy to fall back on, so the engine also refuses files that Git has not committed, moves the file away before it compares it with the plan, and stages without a commit. `AGENTS.md` with nothing but the block of Lovable counts as gone: the text can be deleted, and the block stays.

For the user: [new and deleted files](../user-manual/new-and-deleted-files.md).

## The record

`refs/lovable-git-bridge/state` in the Lovable repository holds the base, the rules of the project and every delivery: the draft, the approval, the commits before and after it, the branch, the checks, the request and its outcome. Every change is a commit on the one before, so nothing is lost, and `git log refs/lovable-git-bridge/state` shows what happened.

It is no branch: Lovable does not see it, and production never gets it. By default it is pushed to Lovable's remote. A second machine reads it from there, and when two write at the same time, Git refuses the second push. So only one delivery is in progress, whoever started it.

Offline, or when the server does not take such a name, the record stays on the machine and says so.

`accepting` is written **before** Lovable is asked to accept. If the answer is lost, the next session knows that it may have happened, looks at the draft, and does not accept again.

## Which commits, and which request

Lovable puts an accepted draft on the newest main as a straight line of commits and names both ends, so in the normal case nobody has to recognise them. In general a feature is a list of commits on Lovable main, each compared with the commit before it on its own line. So it does not matter whether Lovable adds a draft as single commits or with a merge, or whether somebody merged main into work of their own in the meantime. Imports in between are the bridge's own commits and never count.

A request belongs to a delivery when it contains the first commit of its branch. The name of a branch proves nothing: it is free again after a merge, and an older request still has it.

A request that merges by itself can be faster than a correction. So every push is recorded with the steps that it contained, and after the merge the newest push that is really in it counts. Later steps are not delivered. They stay on Lovable main as work that production does not have.

A person can leave something out of a request on purpose, such as a preview plugin that only Lovable needs. Production never had it, so production cannot have removed it. `finish` compares the feature with the branch as it was first sent, place by place: what is missing there stays in Lovable, what was rewritten there comes back in production's words. What a reviewer removed later leaves Lovable too. When production changed the same place as the feature, the older base stays there, and Git asks if the two sides differ.

"Everything on Lovable main" is the difference between Lovable main and the base, with every rejected feature added to that base first. So a rejection holds until somebody delivers the feature again on purpose.

## Without a base

At the first setup nothing is recorded. `compare` then reads both histories: a file is out of date only when the other side once had this very version and moved on, to versions that were never here. A file that deliberately went back to an older version does not look out of date; it is a question. `adopt` turns the answers into the first base.

This rule comes from the first generation of the bridge, which worked from histories alone. It is still here as the [engine](../../engine/PROCEDURE.md).

## Folders

| Path | What it holds |
| --- | --- |
| `bin/lovable-git-bridge` | The command; Claude Code puts it on the path |
| `lib/bridge` | `flow` the steps up to the checked branch, `requests` those after it, `files` what travels and how it is merged, `state` the record, `history` the rule for the first base, `host` GitHub and GitLab, `projects` the connections, `cli` the command line |
| `skills` | What Claude does with it |
| `engine` | The history-based copy script and its procedure |
| `tests` | Scenarios, what attackers found, simulations, a practice project and the cases of the engine |
| `~/.lovable-git-bridge` | Your projects, the folders the bridge works in, and logs of checks. [The work folder](../user-manual/work-folder.md) explains each of them |
