# Known problems

What went wrong, or would have gone wrong, while two repositories with separate histories were kept together, and what holds now. The first two tables come from the engine, the first generation of the bridge. They were found with dummy repositories, with a simulation of random work on both sides, by reviewers who followed the procedure without knowing it, and by one who attacked the scripts. The last table is about the normal way of the bridge, which records its starting points and so avoids most of them.

The column “Case” names a case in `tests/engine/run-cases.sh`; “simulation” is `tests/engine/simulate.py`. For the last table it names a test in `tests/test_scenarios.py`.

## In the workflow

| Situation | What went wrong | What holds now | Case |
| --- | --- | --- | --- |
| A conflict was merged by hand in Lovable | The same file was in conflict again on the way to production, and only `--force` got past it, for all files at once | `--decided` records that production's version was seen | `round with a conflict and a review` |
| A conflict was decided for Lovable, also by leaving a deleted file deleted | Nothing showed that production's version was seen. A later round silently decided the other way | `--decided` for every answer, also when Lovable's side simply wins | `a rejected change stays rejected in the next round` |
| The work stopped after production's version was committed and before the decision was | Lovable's own text was only in the commit before, and no dry run showed it. The next session finished the round without it | `--decided` makes one commit with both parents. The branch never stands at production's version | `merge writes and decided records` |
| A reviewer committed on the branch, then `main` moved | Only the new `main` was brought in, and everything still listed got Lovable's state. The reviewer's commit was gone without a word | The branch first, then `main`. Only decided files get Lovable's state | `round with a reviewer and then main moves`, simulation |
| A reviewer committed while a correction was on its way | The push was refused, and the next command showed "0 to copy" as if there were no review | Pull with a merge, bring it into Lovable, send again | `round with a reviewer during the push` |
| `main` deleted a file that a reviewer restored, or that Lovable keeps | The deletion was treated as an order | The dry run shows it as `delete`, and `--decided` before the run keeps the file | `restored by a reviewer and deleted on main`, `a deletion can be refused` |
| Lovable made a file, production took it over and deleted it later | The engine only listed the deletion and ended with 0. The file stayed in Lovable, and every round left it to a person to delete it by hand | A deletion travels like a change: it is carried out and staged when nobody changed the file on the other side | `a deletion travels like a change`, `a file that production deleted does not come back`, simulation |
| `main` moved while the branch was open | After a rebase, the check and the sync back both reported conflicts. With a commit for the merge alone, an interrupted round could be pushed half done | `main` is merged without a commit, Lovable's state goes on top, one commit | `round while gitlab is down and main moves` |
| The merge request was squashed | Production's main never saw the versions on the branch. A page that the reviewer deleted looked like a new page of Lovable and was sent again in the next round | Merge commit, squash off. If it happened anyway, `--request feature/<NAME>` notices and compares correctly | `round with a squashed request`, simulation |
| The Lovable branch was never merged into Lovable `main` | Every merged file conflicted on the way back | Lovable `main` takes the branch before the last sync | `round with a conflict and a review` |
| A branch was pushed that was not finished | A clean folder and "main did not move" looked like enough | `--ready` before every push | `ready says what is missing` |
| `git add -A` on the production branch, or `git commit -am` | The first takes along `.env` and test reports, which production does not ignore and the dry run cannot show. The second leaves new files out | The scripts stage exactly what they copied; commit without `-a` | `only copied files are staged` |
| The search for names of the scripts | It ran before `git add` and skipped new files; it missed `scripts\/sync` in a pattern; nothing stopped the commit after a hit | The script to production searches every file it would copy and stops | `names of the tooling are stopped` |
| The round continued on production's `main` | `switch -c` had failed, and the next command wrote on `main` | The script to production refuses `main` and a detached HEAD | `to never writes on main` |
| "No merge commit" was read as "squashed" | It can also mean that the request is not merged at all | `--request` stops when nothing of the branch is in `main` | `request finds out how it was merged` |
| Main was merged into the branch, and `.gitignore` or a CI file was in conflict | The side of the branch was kept, as for files that travel. Lovable does not have these files, so a colleague's lines were gone | They are merged by hand, and `--ready` stops when the branch removes lines from them | `ready protects the files of gitlab alone` |
| Production changed between reading a conflict and recording it | The old merge was recorded as if it had seen the new version | `--decided` accepts only the version that was listed or merged | `decided only for the version that was looked at` |
| One side took something back, the other changed the same file | The merge carried the removal over, and nothing looked wrong | `--merge` says how many lines each side loses; the procedure asks | `merge tells what gets lost` |
| Work was committed on the production branch and never pushed, and the older state was merged | It looked like a deletion by a reviewer | `--request` compares with what was sent, and names commits that were not | `request finds out how it was merged` |
| Only `keep` lines, so no Lovable branch was made | Later work on Lovable `main` slipped into the open request | Every round has its Lovable branch | cold run |
| A step was interrupted while Git was merging | `git status --short` shows nothing, and the next commands fail | Step 1 reads the long `git status`; `git merge --abort`, then the step again | cold run |
| Commands of the procedure did not work as written | Placeholders, order, or a command that fails while merging | Three complete rounds run the blocks of `PROCEDURE.md` literally | the `skill commands ...` cases |
| The date of `.git/FETCH_HEAD` was taken for the last successful fetch | A failed fetch changes it too | Name the newest commit of `origin/main` | cold run |

## In the scripts

| Situation | What an earlier version did | What holds now | Case |
| --- | --- | --- | --- |
| Two runs at the same time, also a dry run beside a real one | They shared their working files: committed work was overwritten, `.env` was copied, or "0 to copy" was reported | Every run has its own working folder | `two runs at once do not mix` |
| A file went back to an older version on one side | Took the old text for an outdated copy and overwrote the revert, in both directions | Conflict: "one side went back" | `revert is never overwritten` |
| Deleted on one side, changed on the other | Brought the file back as `add`, or hid it under `keep ... only in` | Conflict | `deleted here changed there is a question` |
| Two commits with equal or wrong dates | An older version could look newer, because `git log` sorts by date | Order by ancestry. Cases run with a clock that goes backwards, the simulation with random dates | simulation |
| Git settings of the user, such as `log.showSignature` or `log.diffMerges` | They changed what `git log` prints, and with it the plan | The scripts set them for their own calls | `settings of git do not change the plan` |
| Production deleted a file and later made another one with that name | Offered the text before the deletion as common version; a merge would have mixed two files | "last common: not certain", and `--merge` refuses | `new file under a deleted name has no common version` |
| A file became a folder, or a folder a file | Replaced the file without a word, or stopped in the middle | The old one is deleted, the new one is a conflict until the engine runs again | `file becomes a folder`, `folder becomes a file` |
| The file to delete is changed, only staged, untracked, hidden from Git, or saved in this very moment | Would be gone, because a deletion has no other copy | Conflict, or the text is kept in a folder that the engine names | `a deletion never takes what git does not have`, `text saved while its file is deleted is kept` |
| Production deleted `AGENTS.md` | `git rm` in Lovable took the block of Lovable along | Only the text is deleted. A file with nothing but the block counts as gone | `agents deleted in production leaves the block`, `agents text deleted in lovable` |
| A file that Git ignores, or changes that Git was told to hide, lie where a file belongs | Overwrote them | Conflict | `ignored file in the way is not overwritten`, `changes that git hides are safe` |
| Somebody saves the file while the script runs, or a new file with the same name | The text was gone | The script stops and names the folder with the saved text | `text saved while the sync runs is kept`, `new file saved while the sync runs is kept` |
| A text is staged, and another one is on disk | The staged one was overwritten | Conflict | `text that is only staged is safe` |
| `--decided` while an editor holds the Git index | The branch moved, the index did not, and the next commit undid the merge | First the index, then the branch, with some patience; if it fails, nothing has happened | `decided fails without a trace` |
| `--decided` for a private file: ignored by Git, behind a link, hidden, or on the ignore list | The commit would have published it with the next push | Refused | `decided never publishes private text` |
| `--decided` for a folder, or with half of the conflict markers left | Said "decided" and decided nothing, or committed the markers | Refused | `decided refuses folders and left over markers` |
| `--merge` on a link | Wrote through the link into another file | Refused | `merge refuses links` |
| A file was staged in the destination before the copy | The next commit took it along without a word | A note names it; `--ready` lists what is only in production | `tells what was staged before`, `ready looks into the branch` |
| A name with č, ć, đ, Cyrillic letters, quotes or a leading `#` or `;` | Crashed, or reported a copy that did not happen | All names work, and every copied file is compared afterwards | `unusual names` |
| A symbolic link, or only the executable bit changed | Crashed, or did not see it | Both travel. Without `core.fileMode` (a clone under `/mnt/c`) the scripts stop | `links binaries empty files and the executable bit` |
| `AGENTS.md` is a link, holds a damaged block, or production's holds a Lovable block | Wrote through the link, or could have sent the block or an empty file | Stops before anything is copied | the `agents ...` cases |
| A tool such as `sort` fails, or the ignore list is empty | "0 to copy", exit 0, or `.env` travels | Stops with an error | `a broken tool is not a clean result` |
| Started from a Git hook or alias | `GIT_DIR` points `git -C` at another repository | The scripts clear these variables | `started from a git hook` |

## Limits

- "One side went back" cannot be decided by the scripts: both histories contain both versions. It takes a person, or a clear commit message.
- Text merged without markers can still be wrong in meaning. That is what the reviewer in step 3 and the checks in step 4 are for.
- After a squash without `--request`, production's history does not show what was on the branch, and nothing can warn about it.
- If somebody switches the production clone to `main` in the very moment of a copy, the files are staged there. Nothing is committed, and `--ready` refuses.
- Names of the scripts in a UTF-16 file are not found.
- Empty folders and submodules do not travel. A file that already names the scripts in production stays there until it is changed.

## In the normal way

| Situation | What went wrong | What holds now | Test |
| --- | --- | --- | --- |
| Production deleted a file that Lovable had made, and Lovable is delivered again | A plain copy between two checkouts leaves the file in Lovable, and a later copy can bring it back to production | The starting point knows the file, so `import` and `finish` delete it in Lovable, and it is not sent again. If Lovable changed it meanwhile, the bridge asks | `test_UC_11_production_removes_a_file_that_lovable_created`, `test_files_that_were_deleted_before_the_project_was_connected`, `test_a_file_that_one_side_deleted_needs_a_word` |
| Everything on Lovable main is delivered, and production is brought in before the branch is made | The starting point moved along, so production's newest files looked deleted by the feature | The starting point of a delivery is fixed when it begins | `test_everything_on_lovable_main_without_a_draft` |
| The rules change, and a file no longer travels | It would look deleted on the other side | Old and new state are both seen through the rules of today | simulation in `tests/simulate.py`, rules in `Files.refilter` |
| The request is merged between two looks at production | The merge was known, its commit was not | The host is asked first, then git is read again | `test_UC_10_an_approval_is_still_required` |
| A reviewer commits on the branch, and nothing new comes from Lovable | The push was refused, although there was nothing to push | A branch that already holds everything is not pushed | `test_UC_07_review_changes_the_feature_and_squashes_it` |
| A second delivery used the name of a branch that was merged and deleted | The older request was taken for the new one, "merged" already. `finish` would have removed the new feature from Lovable | A request counts only if it contains the first commit of the branch | `test_an_older_request_with_the_same_name_of_a_branch` |
| "Sync production into Lovable" after the request was merged, instead of finishing the delivery | Questions about every place that a reviewer changed, and a decision there could be undone by `finish` | An import asks the host first, and points to `finish` | `test_import_instead_of_finish` |
| A teammate merged main into work of their own and pushed | Main became the side line, and the commits of the draft could not be found any more | Every commit since the start is listed, and compared with the one before it on its own line | `test_a_teammate_merges_main_into_work_of_their_own` |
| A correction for an open request, with work of others in between | Everything since the feature went onto the branch | `more` lists the commits, and takes those that are named | `test_a_correction_with_work_of_others_in_between` |
| Files with conflict marks were staged with `git add` | Git no longer calls them unmerged, and the marks would have gone to Lovable main | Every file that was in conflict is searched for marks | `test_marks_of_a_conflict_that_were_staged` |
| One side deleted a file or both changed a picture, and nobody decided | Git has no marks in such files, so `--continue` took what lay there | They need a `git add` or `git rm` | `test_a_file_that_one_side_deleted_needs_a_word`, `test_a_picture_that_both_changed_needs_a_word` |
| Git settings of the developer, such as `merge.renames` or `push.followTags` | A renamed file became a conflict, and personal tags would have been pushed along | The bridge sets them for its own calls | `test_settings_of_git_do_not_change_the_result` |
| `--offline` said that nothing is pushed | The delivery record was | It is sent with the next command that is not offline | `test_offline_sends_nothing` |
| The server does not take names like `refs/lovable-git-bridge/…` | Reported as "another machine changed the record", again and again | The record stays on the machine, and the bridge says how to stop asking | `test_a_server_that_does_not_take_the_record` |
| A delivery was closed as rejected while the acceptance had no known outcome | The feature could be on Lovable main without a record | Closing needs a clear outcome | `test_closing_needs_a_clear_outcome` |
| The project was connected on a second machine | Without its rules, private text could have reached production | The rules are part of the record. Different settings are named | `test_the_rules_come_with_the_record` |
| The settings point at another production repository, or a main branch was rewritten | An import would have brought in another application, or removed files | Both main branches must contain the commit where they were in step | `test_the_wrong_production_repository` |
| A clone that knows only its main branch | Commits of reviewers were not seen | Branches are fetched by name | `test_a_reviewer_commits_and_the_clone_knows_only_main` |
| A request merged by itself while a correction was on its way | The correction stayed on this machine without a word. If it came from Lovable, `finish` would have removed it there, because "production does not have it" | Every push is recorded with what it contained. What came too late is named and stays on Lovable main | `test_a_correction_on_the_branch_that_was_not_sent`, `test_a_correction_from_lovable_that_came_too_late`, `--broken late-correction` in `tests/simulate.py` |
| "Deliver everything" after a rejection | The rejected feature came along | It is left out and named. If later work builds on it, the bridge asks | `test_everything_leaves_out_what_was_rejected`, `--broken rejected-too` |
| A private word or a key was taken out again in a later commit | The end of the branch was clean, its history was not | Every commit that is not sent yet is searched | `test_what_an_earlier_commit_on_the_branch_holds` |
| A delivery was closed, and its request stayed open | Somebody could still merge it, and the feature came back as "rejected" | `close` says so, `--request` closes both, and a request that is merged after all counts as delivered | `test_closing_a_delivery_whose_request_is_open`, `test_a_request_that_is_merged_after_it_was_closed_here` |
| "Prepare" and later "resume" | Nothing in the record said that the approval was missing | `accepting` refuses to begin without the words of the developer | `test_accepting_needs_an_approval` |
| The draft was on Lovable main already | The next step was "accepting" | `start` names the commits that belong to no delivery | `test_a_draft_that_is_on_main_already` |
| A rejected feature was corrected and delivered again | The next step did not name the correction, and the old version went out again | `branch`, `check` and `status` name newer commits in the same files | `test_a_correction_is_not_forgotten` |
| Lovable's own commits, such as "Update plan" | They were reported as work without a delivery | Commits of which nothing travels are left out | `test_plans_of_lovable_are_no_loose_ends` |
| Lovable named the commit of an accepted draft before GitHub had it | "Lovable's repository does not know it", an error | `--wait` waits for exactly this commit | `test_waiting_for_a_commit_that_lovable_named` |
| A worktree was cleared with work that nobody had committed | An hour of merging was gone | It is kept as a patch | `test_what_was_not_committed_is_kept` |
| A draft moved a file that also held work nobody had delivered | Lovable's own work in it was removed by `finish` | Git merges with renames, also for the starting point | `test_a_draft_moves_a_file_with_undelivered_work_in_it`, `tests/fuzz.py` |
| Something was left out of the request on purpose | `finish` took it for removed by production, and deleted it in Lovable | Only what was really sent counts as delivered | `test_what_was_left_out_on_purpose_stays_in_lovable` |
| A branch by hand was `main` or another shared branch | It was pushed without a review | Main branches and branches with other work are refused | `test_the_main_branch_is_not_taken_over` |
| Somebody restored an older version in Lovable | "Lovable has everything", and the next delivery of everything would have undone production's fix | The files are named, `import --again FILE` brings them back | `test_somebody_restores_an_older_version_in_lovable` |
| A merge driver of the repository always keeps ours, or the folder of an import was emptied | Production's change was dropped, and the record said it was there | Such drivers merge as git does, and an import is compared with what it should bring | `test_a_merge_driver_that_keeps_ours`, `test_a_waiting_import_that_somebody_emptied` |
| Lovable main moved in the same place while a person settled an import | The decision was gone | It is one side of the new question | `test_a_decision_when_lovable_main_moves` |
| A rejected feature was taken back after production had changed the same line | Production's older text came back | It is taken out against what production has now, or the bridge asks | `test_take_back_after_an_import_in_which_the_feature_won` |
| Production reverted the merge before `finish` | "Is delivered", and the feature was gone on both sides | The bridge asks | `test_production_takes_the_feature_back_before_finish` |
| The developer said "merged", the host said "open" | The bridge believed it, and removed the rest from Lovable | The host is asked first | `test_the_host_knows_better_than_the_developer` |
| Lovable's block under another file name, or copied by hand | It reached production | Its marks are private in every file | `test_the_block_of_lovable_under_another_name`, `test_the_block_of_lovable_copied_by_hand` |
| A folder was split on one side, and the other added a file to it | Nothing could go on | A new file stays where it was put | `test_a_folder_that_was_split` |
| A private file that git ignores, or a worktree on a drive that was not there | Overwritten by a pull, or forgotten by git | Neither is touched | `test_a_private_file_of_the_developer_that_git_ignores`, `test_a_worktree_of_the_developer_that_is_not_there_now` |
| Two machines changed the record while offline | The advice did not help | `record mine` or `record theirs` | `test_two_records` |
| The machine was switched off in the middle of a command | Folders or helper names could stay behind | The next command goes on from the record, and clears them away | `tests/interrupt.py` |
| A project was connected again with a settings file that names its checks | `project add` stopped with a Python error, after it had saved the project without the settings from its record | What is given goes first, setting by setting, and the rest comes from the record | `test_a_project_is_connected_again_with_a_settings_file` |
| A project needed another name | It had to be removed and added again, which was not possible during a delivery | `project rename` moves open work along | `test_another_name_in_the_middle_of_a_delivery` |
| What was delivered comes back from production | With the older starting point git asks again about every place that a reviewer changed | The starting point first takes over the delivered feature | `--broken no-delivered-base` in `tests/simulate.py` |
