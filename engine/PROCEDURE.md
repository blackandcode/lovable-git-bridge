# A round without a recorded starting point

The normal way of the bridge records what production and Lovable have in common, and needs nothing of this page. The engine is for the other cases: the delivery record is lost, both sides were changed for a long time without the bridge, or somebody wants to bring two repositories together file by file. It decides from the two histories alone, so it asks more often.

Use it when `lovable-git-bridge compare` and `adopt` are not enough, and go back to them at the end: when both sides are equal, `adopt` records a clean starting point.

| Name here | Folder |
| --- | --- |
| **Lovable** | The clone of the repository that Lovable is connected to. Run everything from its top folder |
| **Production** | The clone of the production repository, `$G` below |

`<NAME>` is a name for the work, for example `customer-filters`. Begin every command that uses `$G` with `G=<folder of production>;`, because variables may not survive from one command to the next. Exit codes of the engine: 0 done, 1 something is left to decide, 2 stopped by an error.

## Always

- Never force-push, rebase, reset, stash or amend in either repository. Never commit to production's main branch, never merge the request yourself without being asked.
- Branches other than `feature/<NAME>` can be the developer's own work. Do not switch to them, commit on them or delete them.
- Never use `--force` of the engine, and never copy a file between the repositories yourself: a plain copy of `AGENTS.md` destroys the block that Lovable manages. `--take FILE` copies one file safely.
- Nothing private goes into production. The engine stops files that hold one of the project's private patterns; branch names, commit messages and the text of the request are up to you.
- A deleted file travels like a changed one: the engine deletes and stages it on the other side, if nobody changed it there. Name every deleted file in your reports. Ask the developer when somebody may still want one of them, when history does not tell what both sides wanted, and when a check fails for a reason that this work did not cause. Say what you found and what you recommend. Collect the questions and ask them together.
- Stop, and decide nothing alone, for a conflict in a file that the project lists under `ask_first`.

## 1. Look, change nothing

```sh
G=../main
git fetch; git -C "$G" fetch                            # without --prune: origin/feature/<NAME> records what was sent
git status; git -C "$G" status
git branch -vv; git -C "$G" branch -avv
```

- The fetch of production fails: see "Production does not answer".
- "You are still merging" or "unmerged paths": an earlier step was interrupted. Ask whether somebody settled places by hand. If not, `git merge --abort` in that repository, and do the step again; what was decided is committed in Lovable.
- Another changed or untracked file in either repository: stop and ask. It can be work of the developer, or a merge in Lovable that is not recorded yet; such a merge is read and recorded with `--decided` before you pull anything.
- A branch `feature/<NAME>` is an unfinished round. Continue it, do not start again:

| `feature/<NAME>` exists | Continue |
| --- | --- |
| Only in Lovable | The round stopped in step 2, 3 or 4. `git switch feature/<NAME>`, a dry run from production, and go on there |
| In the production clone, and there is no `origin/feature/<NAME>` | It was never sent: second half of "Production does not answer" |
| As `origin/feature/<NAME>` too | Ask how the request stands. Merged: step 7. Conflicts, or a reviewer committed: "The branch or main moved". Still open: wait. Production deletes the branch with the merge; `git -C "$G" ls-remote --heads origin feature/<NAME>` then prints nothing. Never push it again |
| Only as `origin/feature/<NAME>` | Somebody made it elsewhere: ask before you start |

## 2. Bring production into Lovable

```sh
G=../main
git switch main && git pull --ff-only && git -C "$G" switch main && git -C "$G" pull --ff-only
git switch -c feature/<NAME> && lovable-git-bridge engine from --dry-run
```

A pull that is refused: stop and ask. The Lovable branch stays on this machine; without it, later work on Lovable `main` would slip into the request. Read every line of the dry run, and tell the developer in a few lines what is new on each side and what you will do.

| Line | Meaning | What to do |
| --- | --- | --- |
| `add`, `update` | Only production changed it | Nothing; it is copied |
| `keep ... (newer in Lovable)`, `(only in Lovable)`, `(made again in Lovable)` | Only Lovable changed it | Nothing; step 5 sends it |
| `keep ... (deleted in Lovable)` | Only Lovable deleted it | Nothing; step 5 deletes it on production. If it is to stay: `--take FILE`, and commit |
| `delete ... (deleted in production)` | Only production deleted it | Nothing; it is deleted here too. If somebody still wants it: `--decided FILE` now, before the next command, and Lovable keeps it |
| `CONFLICT` | Both have something to lose | Step 3 |

```sh
lovable-git-bridge engine from               # copies, deletes and stages what only production changed
git commit -m "Bring in ..."                            # only if something was staged
```

A deleted file that turns out to be wanted: before the commit `git restore --staged --worktree -- FILE`, then `--decided FILE`.

## 3. Conflicts

Every answer ends with `--decided FILE`. It commits the file as it is in Lovable now, and the history then shows that production's version was seen. Without that, the same conflict comes back in step 5, or a later round silently decides it the other way. Until then the branch still holds Lovable's own version, so you can stop at any moment.

1. **Understand.** With the commit that the script prints as `last common`: `git diff <last common> HEAD -- FILE` shows what Lovable did, `git log --oneline -5 -- FILE` says why, and `git -C "$G" log -p -3 -- FILE` shows production's side. Without such a commit: `git log -p -3 -- FILE`. If one side took something back (messages like "go back", "revert", "remove"), ask, also when the files merge by themselves.
2. **Put the answer in place:**

   | Answer | Command |
   | --- | --- |
   | Both changes | `lovable-git-bridge engine from --merge FILE`, then read the whole file and `git diff --no-index "$G/FILE" FILE`: every `-` line is text that production loses. Places marked `<<<<<<<` are lines that both changed: keep the meaning of both, or ask |
   | Production's version, also if production deleted it | `lovable-git-bridge engine from --take FILE` |
   | Lovable's version, or it stays deleted | Nothing to do |
   | Something else | Edit the file |

3. **Record it,** several files together if they belong together:
   ```sh
   lovable-git-bridge engine from --decided FILE --decided FILE2 -m "Merge ..."
   ```
   It accepts only the version of production that you looked at. If production changed the file meanwhile, it says what to do again.
4. **Review.** For every file that you merged, start a fresh reviewer agent. Give it both versions, the last common one and the result, not your reasoning, and ask what was lost, doubled or changed in meaning. Correct what it finds.
5. **Dry run again.** Left are `keep` lines, and perhaps a file that "went back" and is decided by now; note it for step 5.

Special cases:

- `last common` is not certain, or "one side went back to an older version, or deleted or restored the file": find out from both histories what was meant last. Usually this is a question for the developer.
- "is not a folder", "is a folder", "that git ignores", "git does not show that", "is not committed": something else is in the way. If the engine says "Run it again", do that first. Otherwise move, commit or delete it, after asking.
- `bun.lock` is never merged: settle `package.json`, `--take bun.lock`, run the install command of the project, then `--decided bun.lock`.
- Generated files are never merged either: `--take`, then the project's own command that generates them, then `--decided`.

## 4. Check Lovable

Install what changed in the lockfile, then run the checks of the project. Afterwards `git status --short` must be empty; look at anything that a check generated. Correct what this work broke, and commit it here.

## 5. Send Lovable to a production branch

```sh
G=../main
git -C "$G" fetch && git -C "$G" status -sb | head -1    # "behind": main moved
```

"behind": do item 2 of "The branch or main moved", then come back. Otherwise:

```sh
G=../main
git -C "$G" switch -c feature/<NAME> && lovable-git-bridge engine to --dry-run
```

Expected are only `add`, `update` and `delete`, and conflicts that you decided in step 3. A `keep` or another conflict is work that Lovable has not seen: back to step 2.

Production keeps its own `.gitignore`, CI files and `Dockerfile`; they never travel. Compare `diff .gitignore "$G/.gitignore"`. If something that travels relies on a line that production lacks, ask, add it there, and commit it alone before the rest: `git -C "$G" commit -m "..." -- .gitignore`.

```sh
G=../main
lovable-git-bridge engine to                 # with --take FILE for each conflict that you decided
```

It copies and deletes. A file under `delete` that is to stay on production goes back to Lovable before this command: `lovable-git-bridge engine from --take FILE`, and commit there.

In `$G`: install from the lockfile without changing it, then run the checks of the project. If something has to be corrected, correct it in Lovable on `feature/<NAME>`, commit, and run the script again. Then commit what the scripts staged, without `-a`, with a message that describes the feature to a developer of production:

```sh
G=../main
git -C "$G" commit -m "..."
git -C "$G" fetch; lovable-git-bridge engine to --ready
```

| `--ready` says | What to do |
| --- | --- |
| "Ready" | What the project asks for before a request, then `git -C "$G" push -u origin feature/<NAME>` |
| "only in production: ..." | Fine for what you added on purpose, such as `.gitignore`. Anything private does not belong there: ask |
| "main moved" | "The branch or main moved", from item 2 |
| "still differ" | This step is not finished |
| "not committed" | With "0 to copy" in the dry run: `git -C "$G" add -- FILE` for each of your files, never `-A`, and commit |
| "removes ... line(s) from" a file of production alone | A colleague's lines are gone. Bring them back by hand, and commit |
| "a commit message names the sync tooling" | The one exception from "never amend", because nobody has this commit yet: `git -C "$G" commit --amend -m "..."` |

The push is refused: a reviewer committed on the branch. "The branch or main moved", from item 1.

## 6. Hand over and stop

Put Lovable back on its main branch with `git switch main`, so that the developer's next work does not land on `feature/<NAME>`; that branch waits for step 7.

Report: the branches and commits, what travels, each conflict with its decision, deleted files, the checks with their counts, and what is open. Ask the developer to open the merge request from `feature/<NAME>` to `main`, **with a merge commit and squash off**. End the turn. Continue when the developer says how it went.

## 7. After the merge

```sh
G=../main
git -C "$G" fetch && git -C "$G" switch main && git -C "$G" pull --ff-only
git switch main && git pull --no-rebase --no-edit && git merge --no-edit feature/<NAME>
lovable-git-bridge engine from --request feature/<NAME> --dry-run
```

`--request` finds out how the request was merged. After a squash or a rebase production's main never saw the versions on the branch, and files that a reviewer deleted or took back would look like new work of Lovable; the option corrects that. Add it to every `engine from` of this step, except with `--decided`. "probably not merged": stop and tell the developer.

- `git merge` stops: Lovable kept working on the same file. Keep the work of both, or ask, then `git add` and `git commit --no-edit`. Read every file that Git lists as "Auto-merging".
- The dry run is handled as in steps 2 and 3, here on `main`. A conflict here means that a reviewer and Lovable both changed the file: `--merge`, not `--take`. A file that is kept against a reviewer's deletion can stay listed as "one side went back"; it goes with the next round.
- Commit what was staged, the checks of the project, `git push`. If the push is refused, Lovable has new commits: `git pull --no-rebase --no-edit`, check again, push.
- Final dry runs, both reported: from production only `keep` lines for work that Lovable did since; to production only that work.
- Then delete the local branches, `git branch -d feature/<NAME>` and `git -C "$G" branch -d feature/<NAME>`, and `git -C "$G" fetch --prune`. After a squash Git refuses `-d`; `-D` is right once the final dry runs are and no commit "was never sent".

## The branch or main moved

When production says that the request has conflicts, when `--ready` says that main moved, or when a reviewer committed on the branch.

1. **The branch first,** if it was ever pushed, because a reviewer may have committed on it:
   ```sh
   G=../main
   git -C "$G" fetch && git -C "$G" switch feature/<NAME> && git -C "$G" pull --no-rebase --no-edit
   git switch feature/<NAME> && lovable-git-bridge engine from --dry-run
   ```
   If the pull stops with a conflict, merge it by hand, keep the work of both, commit, and go on. Everything in the dry run except `keep` is the work of a reviewer, deleted files too: bring it in as in steps 2 and 3. A `keep` line is work of Lovable that the request does not hold yet, and item 4 will send it. If only the branch moved, go on with item 4.
2. **Then main,** on the same Lovable branch, in the same way:
   ```sh
   G=../main
   git -C "$G" fetch && git -C "$G" switch main && git -C "$G" pull --ff-only
   git switch feature/<NAME> && lovable-git-bridge engine from --dry-run
   ```
   A file that item 1 brought in and that is under `delete` now: main deleted it, and a reviewer still wants it. Ask before you run it without `--dry-run`; `--decided FILE` keeps it. Then step 4.
3. **Merge main into the branch, without a commit:** `git -C "$G" switch feature/<NAME> && git -C "$G" merge --no-ff --no-commit main`. For a conflict:
   - A file that travels: do not merge it by hand, Lovable already holds the decided version. Keep the side of the branch for the moment, `git -C "$G" checkout HEAD -- FILE`, or `git -C "$G" rm FILE` if the branch has none.
   - A file of production alone (`.gitignore`, CI files, `Dockerfile`, whatever the rules of the project name): Lovable does not have it. Merge it by hand, keep the work of both, `git -C "$G" add FILE`.
   - Never `git merge --quit`, although Git may suggest it.
4. **Put Lovable's state on the branch** and commit once:
   ```sh
   G=../main
   lovable-git-bridge engine to
   git -C "$G" commit --no-edit                         # when only the branch moved: -m "...", and only if something was staged
   lovable-git-bridge engine to --ready
   ```
   Still listed and decided by you in items 1 and 2: `--take FILE`, also if Lovable has none, and commit. Listed and not decided: work that Lovable has not seen, back to item 1. If that brings nothing new, read the history of the file on both sides and ask.
5. Checks and push as at the end of step 5, then step 6 again.

## Production does not answer

Tell the developer the newest production commit that this clone knows: `git -C "$G" log -1 --format='%h %ci %s' origin/main`. Unless they already said so, ask whether to prepare everything with that state. Then do steps 2 to 5 without fetch, pull and push of production; instead of its pull use `git -C "$G" merge --ff-only origin/main`. When `--ready` says "Ready", do step 6 without the merge request: Lovable back on `main`, the report, and that nothing is pushed.

When production is back:

```sh
G=../main
git -C "$G" switch feature/<NAME> && git switch feature/<NAME> && git -C "$G" fetch && lovable-git-bridge engine to --ready
```

"Ready": push as in step 5, then step 6. Every other answer: the table in step 5.

## When something goes wrong

Do not improvise with `--force`, `reset` or `stash`. Nothing is lost while both repositories are committed.

1. Read [known problems](../docs/development/known-problems.md); the situation may be there.
2. If it is new, rebuild it as a case in `tests/engine/run-cases.sh` until the case fails, then correct the engine or this procedure.
3. Run both: `bash tests/engine/run-cases.sh` and `python3 tests/engine/simulate.py`.
4. Add a row to known problems.
