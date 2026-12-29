# When it goes differently

Always start from `lovable-git-bridge status`: it shows the last step that is certain, and what is on Lovable main without a delivery.

## The draft was accepted before you started

Do not accept anything, and leave out `accepting`.

```sh
lovable-git-bridge start "Customer filters" --draft DRAFT_ID     # names the commits that belong to no delivery
lovable-git-bridge accepted --since BASE_SHA --to MERGED_COMMIT_SHA
lovable-git-bridge import
```

Both ends are in `get_draft`, also for a draft that was accepted long ago; find its id with `list_drafts` and `include_closed`. Without the Lovable tools: `accepted --only COMMIT COMMIT` with those that `start` named, and if it is not clear which belong together, ask. Then go on with step 5.

## The production branch exists already

Somebody made it by hand, or with an older way of working. Begin the delivery as usual (`start`, then `accepted`, or `start NAME --everything`), and take the branch over instead of making one:

```sh
lovable-git-bridge branch feature/customer-filters --existing
lovable-git-bridge check
```

`check` names the files that are different from the feature in Lovable. Every one of them needs an explanation, because after the merge production's version comes back to Lovable.

## Somebody accepted another draft too

`base_sha` and `merged_commit_sha` hold only your draft, whoever was faster. Without them, `accepted` lists all new commits: take only those of your draft, with `--only`. The others stay on Lovable main and are safe from an import. If the changes of both cannot be told apart, open no request: explain it and ask.

## Acceptance has no clear outcome

The record says `accepting`. Look at `get_draft` and at the project in Lovable.

- `merged`: it is accepted. Go on with `accepted` as in step 4.
- `merging`, or `ready` with `queued_at`: it is still running or waits in the queue. Say so, and stop.
- Not accepted: tell the developer. With their word, accept now; the starting point is still right as long as `status` shows no new commit. To give it up: `lovable-git-bridge close unaccepted "reason"`.
- Partly done in the backend: say exactly what Lovable reports as done and as missing. Do not go on before the developer knows.

## A reviewer wants changes

A small correction goes directly onto the branch: in the production folder that `status` names, `git pull`, change, commit, then `check` and `submit`. It comes back to Lovable with `finish`.

A bigger one is made in Lovable, as a draft of its own for the same delivery. It needs its own approval, and is accepted once like every draft. Then this puts the correction onto the same branch, with both ends from `get_draft`:

```sh
lovable-git-bridge more --since BASE_SHA --to MERGED_COMMIT_SHA --wait 120
```

Without them, `more` lists what is new on Lovable main, and `more --only COMMIT COMMIT` takes what belongs to it. Commit, `check`, `submit`. The request stays the same one.

If the request merges by itself when it is ready, it can be merged before the correction is there. Nothing is lost then: `finish` says so, and the correction gets a delivery of its own.

## The request has conflicts, or must be brought up to date

In the production folder: `git fetch`, `git merge` with the remote's version of the request branch if a reviewer committed, then `git merge` with production's main branch. Settle conflicts as in any project, commit, then `check` and `submit`. No rebase, no force.

## The request was rejected

```sh
lovable-git-bridge close rejected "exposes a private column"
```

It says whether the request is still open on the host. Somebody could still merge it then: ask the developer whether to close it there. `--request` with `close` does both.

The feature stays on Lovable main, is kept out of every later request, and `status` keeps showing it with its ID. The developer decides:

- **Correct it and deliver it again.** The correction is made and accepted in Lovable. Then:

  ```sh
  lovable-git-bridge start "CSV export" --again ID    # the feature as it was
  lovable-git-bridge branch feature/csv-export-2      # commit it in the folder that it names
  lovable-git-bridge more --only COMMIT               # the correction; commit it too
  ```

  Everything after that is as usual, from `check` on.
- **Take it out of Lovable main:** `lovable-git-bridge take-back ID`. Later work stays.

A rejection in production does not undo backend changes that acceptance made; say so if there were any.

## A feature must come out of Lovable again

- Not merged yet: `lovable-git-bridge close abandoned "reason"`, with `--request` if its request is to be closed too, then `lovable-git-bridge take-back ID`. It makes a new commit on Lovable main; work that came later stays. If later work builds on the feature, the tool stops, and Lovable has to remove it.
- Merged: it is a change like every other. A new draft in Lovable removes it, and is delivered; or production reverts its request, and `import` brings that to Lovable.

Database changes of the draft are not undone by either.

## Production took the feature back after the merge

`finish` stops, because it would remove the feature from Lovable too. Ask what the developer wants. `lovable-git-bridge close rejected "reason"` keeps it on Lovable main, for `start NAME --again ID` or `take-back ID`.

## A remote does not answer

The error names the newest commit that is known here. Ask whether to prepare the work with that state, then add `--offline`. Nothing is pushed. When the remote is back, run the same command without `--offline`, or continue at "Next". If production moved meanwhile, that is no problem before `submit`; the host then says whether the branch has conflicts.

## The record is missing or wrong

The record is kept in the Lovable repository, under `refs/lovable-git-bridge/state`, and by default on its remote as well. On a new machine, connect the project with `project add`: the record is there, with the rules and checks of the project.

If there is none, `lovable-git-bridge compare` reads from both histories who has the newer version of each file, and `adopt` records a starting point. It asks about files that the histories do not explain. If two machines changed it without knowing of each other, look at both with the developer, then `lovable-git-bridge record mine` or `record theirs`. When that is not enough, there is a [round without a recorded starting point](../../../engine/PROCEDURE.md).

## The bridge itself does something wrong

Stop there. Do not repair it with `reset`, a forced push or files copied by hand: everything that is committed or recorded is safe, and `lovable-git-bridge status` still shows it. Look into [known problems](../../../docs/development/known-problems.md).

If it is new, tell the developer the command, its output and what should have happened, and offer to correct it in a clone of the plugin's repository: first a test in `tests/test_scenarios.py` that fails for this reason, then the correction, then a row in known problems. So nobody gets into the same position again.
