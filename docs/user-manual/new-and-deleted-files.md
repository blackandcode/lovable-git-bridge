# New and deleted files

What happens to a file that was added, moved or deleted on one side, how you keep a file, and how you get one back.

## In short

- New, changed, renamed and **deleted** files all travel, in both directions.
- A file that production deleted is deleted in Lovable with the next import. No later delivery brings it back.
- If one side deleted a file and the other side changed it, Claude asks you. Nothing is decided silently.
- Nothing is lost: every deletion is an ordinary commit, so the file is still in the history of Git.

## An example

1. Lovable proposes a new endpoint and creates `calls/proposed-api.yaml`.
2. You deliver the draft. Production has the file too.
3. The backend team publishes the endpoint and deletes the proposal in production.
4. You say "Bring the newest production code into Lovable", or you deliver the next draft, which does the same first.
5. The file is deleted in Lovable as well.
6. You deliver more work. The file stays deleted on both sides.

If files are only copied from one repository to the other, step 5 does not happen, and a later copy can bring the file back. The bridge remembers what both sides had in common the last time. So it can tell "production deleted this file" from "Lovable made a new file".

## What happens when

| Situation | What the bridge does |
| --- | --- |
| Production added a file | The next import adds it in Lovable |
| Production deleted a file | The next import deletes it in Lovable |
| Production moved or renamed a file | It moves in Lovable too, and Lovable's own changes in it move along |
| Your draft adds or deletes a file | The request does the same in production, and your team sees it there |
| A reviewer deletes a file of your request | It is deleted in Lovable after the merge, when you say "Resume the delivery" |
| Somebody deleted a file on Lovable main, and it was never delivered | An import does not bring it back, and production keeps it. Deliver it with "Deliver everything on Lovable main" |
| One side deleted it, the other side changed it | **Claude asks you** which one is right |

The import tells you how many files are new, changed and deleted, and names the first 20. To see it before, say "How do Lovable and production differ?".

## Get a file back that production deleted

> "Restore calls/proposed-api.yaml in Lovable, I still need it"

Do it in a draft, and deliver the draft as usual. The file then arrives in production as a new one, and your team decides about it in the request.

If you restore it directly on Lovable main, "Deliver everything on Lovable main" asks first whether you really want to undo what production did.

## Keep a file only in Lovable

Some files belong only into Lovable. Tell Claude before the import:

> "Never share the folder calls for my-app"

The bridge then leaves the folder alone, in both directions: production does not get it, and an import does not delete it. The setting is called `never`, see [all settings](../../skills/setup/references/settings.md).

## With the older copy scripts

The [engine](commands.md#engine) works without a recorded starting point and decides from the history of both repositories. Up to version 0.2.0 it only listed deleted files, and you had to delete them by hand. Since version 0.3.0 it deletes them too:

- The deletion is staged and not committed, so you can look at it first.
- A file that is not committed, or that both sides touched, is never deleted. It is a question.
- To keep a file, Claude records your decision before it runs the scripts.

Still on an older version? See "How do I get a new version?" in the [README](../../README.md#questions).
