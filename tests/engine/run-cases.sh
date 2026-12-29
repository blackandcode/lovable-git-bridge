#!/usr/bin/env bash
# Cases for the engine: the real script and real Git, on throwaway repositories only.
#   bash tests/engine/run-cases.sh            all cases, side by side
#   bash tests/engine/run-cases.sh agents     only the cases with "agents" in their name
# When something goes wrong: write the situation down here as a case first, then correct the script or the procedure.
set -uo pipefail
plugin="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
tool="${ENGINE:-$plugin/engine}"
root="$(mktemp -d "${TMPDIR:-/tmp}/bridge-cases.XXXXXX")" # not "sync" in the name: merge messages hold it
trap 'rm -rf "$root"' EXIT
# The built-in rules of the bridge, and those of a project with a private folder and a folder for linked repositories
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$plugin/lib" python3 -c 'from bridge.projects import NEVER; print(NEVER)' > "$root/rules"
printf '%s\n' /roadmap.md /internal '/connected-external-repos/*' '!/connected-external-repos/.gitkeep' '/src/generated/messages/' '/playwright-report/' >> "$root/rules"
export BRIDGE_PRIVATE='scripts[^A-Za-z0-9]{1,4}sync|sync-(from|to)-main|sync-main-repo|\bsync(ing)?[- ]scripts?\b|private-skill|run-cases\.sh|simulate\.py|internal/(sync|README)'
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_TERMINAL_PROMPT=0
export GIT_AUTHOR_NAME=case GIT_AUTHOR_EMAIL=case@example.invalid GIT_COMMITTER_NAME=case GIT_COMMITTER_EMAIL=case@example.invalid
BLOCK=$'<!-- LOVABLE:BEGIN -->\nmanaged by Lovable\n<!-- LOVABLE:END -->'
RULES=$'# Rules\n\nrule 1\n\nrule 2\n\nrule 3\n'

# --- What the cases are written with ------------------------------------------

# The clock runs backwards: the scripts must not believe the dates of commits.
tick=2000000000
commit() { tick=$((tick - 60)); export GIT_COMMITTER_DATE="$tick +0000" GIT_AUTHOR_DATE="$tick +0000"; git -C "$1" add -A && git -C "$1" commit -q --allow-empty -m "${2:-work}"; }
put() { mkdir -p "$(dirname -- "$1")" && printf '%s\n' "$2" > "$1"; }
fail() { echo "  $*" >> problems; }
is() { [[ "$1" == "$2" ]] || fail "$3: expected «$2», got «$1»"; }
says() { grep -qF -- "$1" out || fail "${2:-the output} should say «$1»: $(tr '\n' '~' < out | cut -c1-600)"; }
says_not() { ! grep -qF -- "$1" out || fail "${2:-the output} should not say «$1»"; }
engine() { BRIDGE_LOVABLE="${LOVABLE:-$PWD/lovable}" BRIDGE_PRODUCTION="${PRODUCTION:-$PWD/main}" BRIDGE_RULES="${RULES_FILE:-$root/rules}" bash "$tool/sync.sh" "$@"; }
from() { engine from "$@" > out 2>&1; code=$?; }
to() { engine to "$@" > out 2>&1; code=$?; }
differ_in_nothing() { to --dry-run; says "0 to copy, 0 to delete, 0 kept, 0 in conflict" "the last run"; }
lines() { seq 1 "${1:-30}"; }

# Two repositories with the same files: lovable (with the scripts, the link and the Lovable block) and main,
# which is on a feature branch, because nothing is ever written on its main
pair() { two; git -C main switch -qc feature/pair; }
two() {
  local repo
  git init -q -b main lovable && git init -q -b main main
  for repo in lovable main; do lines > $repo/f.txt; put $repo/other.txt other; put $repo/src/deep/c.txt c; done
  printf '%s\n\n%s' "$BLOCK" "$RULES" > lovable/AGENTS.md
  printf '%s' "$RULES" > main/AGENTS.md
  printf '%s\n' /internal/ '/connected-external-repos/*' '!/connected-external-repos/.gitkeep' node_modules '*.ignored' > lovable/.gitignore
  printf '%s\n' node_modules '*.ignored' > main/.gitignore
  commit lovable start; commit main start
}

# The same with a GitHub and a GitLab beside them, for whole rounds
world() {
  two
  git init -q --bare -b main github.git && git init -q --bare -b main gitlab.git
  git -C lovable remote add origin "$PWD/github.git" && git -C lovable push -q -u origin main
  git -C main remote add origin "$PWD/gitlab.git" && git -C main push -q -u origin main
}
# Somebody else changes a file on GitLab main or on GitHub main (Lovable itself)
elsewhere() { rm -rf else && git clone -q "$1.git" else && (cd else && eval "$2") && commit else "${3:-work of somebody else}" && git -C else push -q origin HEAD; }
# A reviewer commits on the pushed branch
reviewer() { rm -rf else && git clone -q -b "feature/$1" gitlab.git else && (cd else && eval "$2") && commit else review && git -C else push -q origin HEAD; }
# GitLab merges the request: with a merge commit, or squashed
merge_request() {
  rm -rf else && git clone -q gitlab.git else
  if [[ "${2-}" == squash ]]; then git -C else merge -q --squash "origin/$1" > /dev/null && git -C else commit -q -m "Squashed $1"
  else git -C else merge -q --no-ff -m "Merge branch '$1' into 'main'" "origin/$1" || fail "the merge request has conflicts"; fi
  git -C else push -q origin main && git -C else push -q origin --delete "$1"
}
# The steps of the skill for a file that both changed: merge, read it, record the decision
settle() {
  from --merge "$1"; says "  merge     $1 (nothing left to decide"
  from --decided "$1"; is $code 0 "recording the decision about $1"
}

# --- The plan: who has something to lose ----------------------------------------

case_copies_new_and_changed_files_both_ways() {
  pair; put lovable/new.txt n; put lovable/f.txt changed; commit lovable
  to; is $code 0 exit; says "add       new.txt"; says "update    f.txt"; says "2 to copy"; is "$(cat main/f.txt)" changed content; commit main
  put main/back.txt b; commit main; from; is $code 0 exit; is "$(cat lovable/back.txt)" b content; commit lovable; differ_in_nothing
}
case_keeps_what_is_newer_in_the_destination() {
  pair; put lovable/f.txt newer; commit lovable; from; is $code 0 exit; says "keep      f.txt (newer in Lovable)"; is "$(cat lovable/f.txt)" newer content
}
case_same_change_on_both_sides_is_no_difference() {
  pair; put lovable/f.txt same; commit lovable; put main/f.txt same; commit main; differ_in_nothing
}
case_changed_in_both_is_left_alone() {
  pair; put lovable/f.txt L; commit lovable; put main/f.txt M; commit main
  from; is $code 1 exit; says "CONFLICT  f.txt (changed in both)"; says "last common"; is "$(cat lovable/f.txt)" L "Lovable file"
  to; is $code 1 exit; is "$(cat main/f.txt)" M "main file"
}
case_revert_is_never_overwritten() {
  pair; put lovable/f.txt v2; commit lovable; to; commit main
  lines > lovable/f.txt; commit lovable "back to the first version"
  from; is $code 1 exit; says "went back to an older version"; is "$(head -1 lovable/f.txt)" 1 "the revert in Lovable"
  to; is $code 1 exit; is "$(cat main/f.txt)" v2 "main before the decision"
  to --take f.txt; is $code 0 exit; is "$(head -1 main/f.txt)" 1 "main after --take"; commit main; differ_in_nothing
}
case_revert_followed_by_a_change_on_the_other_side() {
  pair; put lovable/f.txt v2; commit lovable; to; commit main
  lines > lovable/f.txt; commit lovable "back"; put main/f.txt v3; commit main
  from; is $code 1 exit; is "$(head -1 lovable/f.txt)" 1 "the revert in Lovable"
}
case_deleted_here_changed_there_is_a_question() {
  pair; git -C lovable rm -q other.txt; commit lovable; put main/other.txt changed; commit main
  from; is $code 1 exit; says "deleted in Lovable, changed in production"; [[ ! -e lovable/other.txt ]] || fail "the deleted file came back"
  to; is $code 1 exit; says "deleted in Lovable, changed in production"; is "$(cat main/other.txt)" changed "main file"
}
case_a_deletion_travels_like_a_change() {
  pair; git -C lovable rm -q other.txt; commit lovable
  from; is $code 0 exit; says "keep      other.txt (deleted in Lovable)"; [[ ! -e lovable/other.txt ]] || fail "the deleted file came back"
  to --dry-run; is $code 0 "dry run"; says "delete    other.txt (deleted in Lovable)"; says "0 to copy, 1 to delete"; [[ -e main/other.txt ]] || fail "a dry run deleted a file"
  to; is $code 0 exit; [[ ! -e main/other.txt ]] || fail "the file is still there"; is "$(git -C main status --porcelain)" "D  other.txt" "staged, and nothing else"
  commit main; differ_in_nothing; from --dry-run; says "0 to copy, 0 to delete, 0 kept"
}
case_a_file_that_production_deleted_does_not_come_back() {
  # Lovable proposes an endpoint, the backend publishes it and removes the proposal. New, changed and deleted files arrive together
  two; put lovable/calls/proposed-api.yaml "openapi: 3"; commit lovable; git -C main switch -qc feature/a; to; says "add       calls/proposed-api.yaml"; git -C main commit -qm "Propose"; git -C main switch -q main; git -C main merge -q --no-ff -m Merge feature/a
  git -C main rm -q calls/proposed-api.yaml; put main/src/api.ts published; put main/f.txt changed; commit main "The endpoint is published"
  from; is $code 0 exit; says "delete    calls/proposed-api.yaml (deleted in production)"; says "2 to copy, 1 to delete"; [[ ! -e lovable/calls ]] || fail "the proposal is still in Lovable"; is "$(cat lovable/src/api.ts lovable/f.txt | tr '\n' ' ')" "published changed " "the new and the changed file"
  git -C lovable commit -qm "Bring in"; put lovable/later.txt l; commit lovable; git -C main switch -qc feature/b; to; is $code 0 "the way back"; says "1 to copy, 0 to delete, 0 kept"; [[ ! -e main/calls ]] || fail "the proposal came back"
  # Lovable worked on it meanwhile: a question, in both directions
  pair_again; git -C main rm -q other.txt; commit main; put lovable/other.txt "still wanted"; commit lovable; from; is $code 1 "changed in Lovable"; says "CONFLICT  other.txt (deleted in production, changed in Lovable)"; is "$(cat lovable/other.txt)" "still wanted" "Lovable's work"
  to; is $code 1 "the way back is a question too"; [[ ! -e main/other.txt ]] || fail "it came back without a word"
}
case_a_deletion_can_be_refused() {
  # Before the run with --decided, or after it from what is staged. The file can stay listed as "went back", and is never deleted later
  local when
  for when in before after; do
    pair_again; git -C main rm -q other.txt src/deep/c.txt; commit main
    if [[ $when == before ]]; then from --dry-run; from --decided other.txt; is $code 0 "$when: $(cat out)"; from; else from; is $code 0 "$when: $(cat out)"; git -C lovable restore --staged --worktree -- other.txt; from --decided other.txt; fi
    git -C lovable diff --staged --quiet || git -C lovable commit -qm "Bring in"
    is "$(cat lovable/other.txt)" other "$when: the kept file"; [[ ! -e lovable/src ]] || fail "$when: the other deletion"; is "$(git -C lovable status --porcelain)" "" "$when: status"
    from; says "0 to copy, 0 to delete"; is "$(cat lovable/other.txt)" other "$when: after one more run"; to --take other.txt; is $code 0 "$when: to production"; is "$(cat main/other.txt)" other "$when: back in production"; commit main; differ_in_nothing
  done
}
case_a_deletion_with_unusual_names_and_folders() {
  pair; local name names=('a b.txt' 'Ћирилица č ć đ.md' '[id].ts' '(group)/-root.tsx' "it's.txt" '#x.txt' 'q"uote.txt' '*.txt' ' lead' 'trail ' '--take' 'deep/er/x.txt'); for name in "${names[@]}"; do put "lovable/$name" "$name"; done
  ln -s f.txt lovable/link; ln -s nowhere lovable/broken; put lovable/deep/stays.txt s; commit lovable; to; commit main; put main/deep/er/untracked.log mine
  for name in "${names[@]}" link broken; do git -C lovable --literal-pathspecs rm -q -- "$name"; done; commit lovable; to; is $code 0 exit; says "0 to copy, 14 to delete"
  for name in "${names[@]}" link broken; do [[ ! -e "main/$name" && ! -L "main/$name" ]] || fail "«$name» is still there"; done
  is "$(cat main/f.txt | head -1) $(cat main/other.txt main/deep/stays.txt main/deep/er/untracked.log | tr '\n' ' ')" "1 other s mine " "files with other names, and what lies in the folder"; [[ ! -e "main/(group)" ]] || fail "an empty folder is left"
  rm -r main/deep/er; git -C main commit -qm "Feature"; differ_in_nothing
}
case_a_deletion_never_takes_what_git_does_not_have() {
  pair; git -C lovable rm -q other.txt; commit lovable; put main/other.txt "not committed yet"; to; is $code 1 "changed and not committed"; is "$(cat main/other.txt)" "not committed yet" "the text on disk"
  pair_again; git -C lovable rm -q other.txt; commit lovable; git -C main update-index --skip-worktree other.txt; put main/other.txt mine; to; is $code 1 "a hidden change"; says "git does not show that"; is "$(cat main/other.txt)" mine "the hidden text"
  # somebody took the old text by hand, and has not committed it: production does not know the file
  pair_again; put lovable/n.txt n; commit lovable; git -C lovable rm -q n.txt; commit lovable; put main/n.txt n; to; is $code 1 "an untracked file"; says "it is not committed in production"; is "$(cat main/n.txt)" n "the untracked file"
  git -C main add n.txt; to; is $code 1 "a file that is only staged"; is "$(cat main/n.txt)" n "the staged file"
}
case_a_deletion_while_main_is_merged() {
  # Lovable took a new file of main and deleted it again. On the branch, only the merge that is not committed yet knows the file
  world; elsewhere gitlab "echo m > m.txt"; git -C main switch -qc feature/x; put main/own.txt o; commit main; put lovable/own.txt o; commit lovable
  git -C main switch -q main; git -C main pull -q --ff-only; from; git -C lovable rm -q --cached m.txt; rm lovable/m.txt; put lovable/m.txt m; commit lovable; git -C lovable rm -q m.txt; commit lovable
  git -C main switch -q feature/x; git -C main merge -q --no-ff --no-commit main > /dev/null 2>&1; to; is $code 0 "exit: $(cat out)"; says "delete    m.txt"; [[ ! -e main/m.txt ]] || fail "still there"
  git -C main commit -q --no-edit; is "$(git -C main ls-files m.txt)" "" "committed"; differ_in_nothing
}
case_a_deletion_while_another_program_holds_the_index() {
  pair; git -C lovable rm -q other.txt; commit lovable; touch main/.git/index.lock; to; is $code 2 exit; says "not staged, because another git program holds the index"; rm main/.git/index.lock
  to; is $code 0 "the next run"; is "$(git -C main status --porcelain)" " D other.txt" "deleted, and still to be staged"; git -C main rm -q --cached other.txt; git -C main commit -qm Feature; differ_in_nothing
}
case_a_file_that_the_source_only_stopped_tracking() {
  pair; git -C lovable rm -q --cached other.txt; echo /other.txt >> lovable/.gitignore; commit lovable; to; is $code 0 "exit: $(cat out)"; says "delete    other.txt"; [[ ! -e main/other.txt ]] || fail "still in production"; is "$(cat lovable/other.txt)" other "the local file in Lovable"
}
case_restored_file_is_a_question() {
  pair; git -C lovable rm -q other.txt; commit lovable; git -C main rm -q other.txt; commit main
  put lovable/other.txt other; commit lovable restore; to; is $code 1 exit; says "CONFLICT  other.txt"
  to --take other.txt; is $code 0 exit; is "$(cat main/other.txt)" other content
}
case_new_file_under_a_deleted_name_has_no_common_version() {
  pair; put lovable/f.txt L; commit lovable; git -C main rm -q f.txt; commit main; put main/f.txt "another file"; commit main
  from; is $code 1 exit; says "last common       not certain"
}
case_a_rejected_change_stays_rejected_in_the_next_round() {
  # Lovable's side simply wins, and the history must still show that the other version was seen
  pair; git -C lovable rm -q other.txt; commit lovable; put main/other.txt changed; commit main
  from --dry-run; from --decided other.txt; is $code 0 "recording that it stays deleted"; [[ ! -e lovable/other.txt ]] || fail "the file came back"
  to --dry-run; is $code 0 "exit after the decision"; says "delete    other.txt"
  put lovable/other.txt other; commit lovable "restored later with the old text"
  from; is $code 1 exit; is "$(cat lovable/other.txt)" other "the restored file"
}

# --- Things that stand in the way -------------------------------------------------

case_file_becomes_a_folder() {
  pair; git -C lovable rm -q other.txt; put lovable/other.txt/a a; put lovable/z.txt z; commit lovable
  to; is $code 1 exit; says "other.txt is not a folder in production"; is "$(cat main/z.txt)" z "the other file"
  says "Run it again"; [[ ! -e main/other.txt ]] || fail "the deletion did not travel"; to; is $code 0 "the second run"; is "$(cat main/other.txt/a)" a content; commit main; differ_in_nothing
}
case_folder_becomes_a_file() {
  pair; git -C lovable rm -rq src; put lovable/src "now a file"; commit lovable
  to; is $code 1 exit; says "src is a folder in production"; says "Run it again"; to; is $code 0 "the second run"; is "$(cat main/src)" "now a file" content; commit main; differ_in_nothing
  pair_again; git -C lovable rm -rq src; put lovable/src "now a file"; commit lovable; put main/src/mine.txt mine; commit main; to; to; is $code 1 "a file of production in the folder"; is "$(cat main/src/mine.txt)" mine "it stays"
}
case_ignored_file_in_the_way_is_not_overwritten() {
  pair; printf '%s\n' notes.txt >> main/.gitignore; commit main; put main/notes.txt "local and precious"
  put lovable/notes.txt shared; commit lovable; to; is $code 1 exit; says "that git ignores"; is "$(cat main/notes.txt)" "local and precious" "local file"
  to --take notes.txt; is $code 2 "--take exit"; is "$(cat main/notes.txt)" "local and precious" "local file after --take"
}
case_uncommitted_work_in_the_destination_is_safe() {
  pair; put lovable/f.txt new; commit lovable; put main/f.txt "not committed yet"
  to; is $code 1 exit; is "$(cat main/f.txt)" "not committed yet" content
  to --take f.txt; is $code 2 "--take exit"; says "uncommitted changes"; is "$(cat main/f.txt)" "not committed yet" "content after --take"
  to --force; is $code 2 "--force exit"; is "$(cat main/f.txt)" "not committed yet" "content after --force"
}
case_uncommitted_work_in_the_source_stops_the_run() {
  pair
  put lovable/f.txt changed; to; is $code 2 "changed file"; says "commit these files in Lovable first"; git -C lovable checkout -q f.txt
  put lovable/n.txt new; to; is $code 2 "new file"; says n.txt; rm lovable/n.txt
  rm lovable/other.txt; to; is $code 2 "deleted file"; says other.txt; git -C lovable checkout -q other.txt
  put lovable/f.txt v2; commit lovable; git -C lovable show HEAD~1:f.txt > lovable/f.txt; to; is $code 2 "an older version that is not committed"; git -C lovable checkout -q f.txt
  put lovable/roadmap.md "never synced"; to; is $code 0 "a file that is never synced"
}
case_unfinished_merge_stops_the_run() {
  pair; git -C main switch -qc x; put main/f.txt x; commit main; git -C main switch -q main; put main/f.txt y; commit main; git -C main merge -q x > /dev/null 2>&1
  to; is $code 2 exit; says "a merge with conflicts is not finished"
}

# --- Names, kinds of files and what never travels ----------------------------------

case_unusual_names() {
  pair; local name names=('a b.txt' 'Ћирилица č ć đ.md' '$callId.tsx' '[id].ts' '(group)/-root.tsx' "it's.txt" '#x.txt' ';y.txt' 'q"uote.txt' 'back\slash.txt' '*.txt' '~t' ' lead' 'trail ' $'tab\there' '!bang' '--take')
  for name in "${names[@]}"; do put "lovable/$name" "$name"; done; commit lovable
  to; is $code 0 exit; for name in "${names[@]}"; do is "$(cat "main/$name" 2>&1)" "$name" "«$name»"; done; commit main; differ_in_nothing
  put 'lovable/Ћирилица č ć đ.md' L; commit lovable; put 'main/Ћирилица č ć đ.md' M; commit main; from; says "Ћирилица č ć đ.md'" "the commands to paste"
}
case_links_binaries_empty_files_and_the_executable_bit() {
  pair; ln -s f.txt lovable/link; ln -s nowhere lovable/broken; : > lovable/empty; printf '\0\1\2\xff' > lovable/b.bin; put lovable/run.sh x; chmod +x lovable/run.sh; commit lovable
  to; is $code 0 exit; is "$(readlink main/link)" f.txt link; is "$(readlink main/broken)" nowhere "broken link"; [[ -f main/empty && -x main/run.sh ]] || fail "empty file or executable bit"; cmp -s lovable/b.bin main/b.bin || fail binary; commit main; differ_in_nothing
  chmod +x lovable/f.txt; chmod -x lovable/run.sh; commit lovable; to; says "2 to copy"; [[ -x main/f.txt && ! -x main/run.sh ]] || fail "a change of the executable bit alone"; commit main; differ_in_nothing
}
case_what_never_travels() {
  pair; local name
  local never=(.env .env.local .env.production src/.env .dev.vars .npmrc server.pem certs/server.key CLAUDE.md docs/CLAUDE.local.md .claude/settings.json .mcp.json .envrc .netrc id_ed25519 cert.p12 my-service-account.json src/.claude/x .cursor/rules .vscode/settings.json internal/plan.md connected-external-repos/backend .lovable/plan/p.md roadmap.md .gitlab-ci.yml .gitlab/x .github/workflows/ci.yml Dockerfile .dockerignore node_modules/p/i.js dist/a.js debug.log src/generated/messages/m.js playwright-report/index.html)
  local always=(.env.example .env.rest.example docs/internal/x.md docs/roadmap.md connected-external-repos/.gitkeep src/dist.ts docs/Dockerfile.md)
  for name in "${never[@]}" "${always[@]}"; do put "lovable/$name" secret; done
  ln -s f.txt lovable/.vscode2; ln -s ../f.txt lovable/docs/.claude; git -C lovable add -f -- "${never[@]}" docs/.claude 2> /dev/null || for name in "${never[@]}"; do git -C lovable add -f -- "$name" 2> /dev/null; done
  commit lovable "all of them, even forced into git"; to; is $code 0 exit
  for name in "${never[@]}"; do [[ ! -e "main/$name" ]] || fail "$name was copied"; ! grep -qxE "  [a-zC]+ +$(printf '%s' "$name" | sed 's/[.[\*^$/]/\\&/g')( \(.*)?" out || fail "$name is in the plan"; done
  for name in "${always[@]}"; do [[ -e "main/$name" ]] || fail "$name was not copied"; done
  [[ ! -L main/docs/.claude ]] || fail "a link named .claude was copied"
  is "$(grep -c internal main/.gitignore)" 0 ".gitignore of production stays its own"
}
case_what_never_travels_from_main() {
  pair; put main/.gitlab-ci.yml ci; put main/Dockerfile d; put main/.env secret; put main/CLAUDE.md c; put main/internal/x x; put main/ok.txt ok; git -C main add -f .env; commit main
  from; is $code 0 exit; says "1 to copy"; [[ -e lovable/ok.txt && ! -e lovable/.gitlab-ci.yml && ! -e lovable/Dockerfile && ! -e lovable/.env && ! -e lovable/CLAUDE.md && ! -e lovable/internal/x ]] || fail "a file of production alone was copied"
}

# --- Attacks: other programs, settings of Git, broken tools ---------------------------------------

# A program of this name that does something first: wrap git 'commands before the real one'
wrap() { mkdir -p bin; printf '#!/usr/bin/env bash\n%s\nexec %s "$@"\n' "$2" "$(command -v "$1")" > "bin/$1"; chmod +x "bin/$1"; }

case_two_runs_at_once_do_not_mix() {
  # A dry run in the other direction, exactly in the middle of a real run
  pair; put main/f.txt "newer, made in GitLab"; commit main; put lovable/.env secret; git -C lovable add -f .env; put lovable/n.txt n; commit lovable
  wrap git 'if [[ "$*" == *"lovable log --topo-order"* && ! -e began ]]; then touch began; PATH="${PATH#*:}" bash "'"$tool"'/sync.sh" from --dry-run > /dev/null 2>&1; PATH="${PATH#*:}" bash "'"$tool"'/sync.sh" to --dry-run > /dev/null 2>&1; fi'
  PATH="$PWD/bin:$PATH" to; [[ -e began ]] || fail "the second run did not start"; is $code 0 exit; is "$(cat main/f.txt)" "newer, made in GitLab" "newer file"; [[ ! -e main/.env ]] || fail ".env was copied"; is "$(cat main/n.txt)" n "new file"
  is "$(find lovable/.git/lovable-git-bridge -name 'run.*' | wc -l)" 0 "working folders left behind"
}
case_changes_that_git_hides_are_safe() {
  pair; put lovable/f.txt v2; put lovable/other.txt v2; commit lovable; git -C main update-index --skip-worktree f.txt; put main/f.txt mine; git -C main update-index --assume-unchanged other.txt; put main/other.txt mine
  to; is $code 1 exit; says "git does not show that"; is "$(cat main/f.txt main/other.txt | tr '\n' ' ')" "mine mine " "hidden changes in the destination"; to --take f.txt; is $code 2 "--take"
  pair_again; put lovable/f.txt v2; commit lovable; git -C lovable update-index --assume-unchanged f.txt; put lovable/f.txt "KEY=local"; to; is $code 1 "hidden change in the source"; is "$(head -1 main/f.txt)" 1 "main"
}
pair_again() { rm -rf lovable main; pair; }
case_text_saved_while_the_sync_runs_is_kept() {
  pair; put lovable/f.txt v2; commit lovable; wrap rsync 'echo "typed just now" >> main/f.txt'
  PATH="$PWD/bin:$PATH" to; is $code 2 exit; says "was changed in production while the engine ran"; is "$(cat lovable/.git/lovable-git-bridge/saved.*/f.txt | tail -1)" "typed just now" "the saved text"
}
case_new_file_saved_while_the_sync_runs_is_kept() {
  pair; put lovable/n.txt theirs; commit lovable; wrap rsync 'echo "typed just now" > main/n.txt'; PATH="$PWD/bin:$PATH" to; is $code 2 exit; is "$(cat lovable/.git/lovable-git-bridge/saved.*/n.txt)" "typed just now" "the saved text"
}
case_text_that_is_only_staged_is_safe() {
  pair; put lovable/f.txt v2; commit lovable; put main/f.txt "only staged"; git -C main add f.txt; lines > main/f.txt; to; is $code 1 exit; is "$(git -C main show :f.txt)" "only staged" "the staged text"
}
case_text_saved_while_its_file_is_deleted_is_kept() {
  pair; git -C lovable rm -q other.txt; commit lovable; wrap mv 'echo "typed just now" >> main/other.txt'
  PATH="$PWD/bin:$PATH" to; is $code 2 exit; says "was changed in production while the engine ran"; is "$(tail -1 lovable/.git/lovable-git-bridge/saved.*/other.txt)" "typed just now" "the saved text"
}
case_errors_end_with_2() {
  pair; sed -i 's/rule 1/rule 1 L/' lovable/AGENTS.md; commit lovable; chmod 444 main/AGENTS.md; to; is $code 2 "a file that cannot be written"
}
case_settings_of_git_do_not_change_the_plan() {
  local setting
  for setting in "log.diffMerges off" "log.diffMerges first-parent" "log.showRoot false" "status.showUntrackedFiles no" "log.showSignature true" "core.quotePath true" "status.renames copies" "diff.renames copies"; do
    pair_again; put lovable/f.txt v2; git init -q keys; if command -v ssh-keygen > /dev/null; then rm -f key*; ssh-keygen -qt ed25519 -N '' -f key; git -C lovable add -A; git -C lovable -c gpg.format=ssh -c user.signingkey="$PWD/key" commit -q -S -m signed || fail "signing"; else commit lovable; fi
    to; git -C main commit -qm take; lines > main/f.txt; commit main Revert; put lovable/untracked.txt u
    git config -f settings "${setting% *}" "${setting#* }"; GIT_CONFIG_GLOBAL="$PWD/settings" to; is $code 2 "untracked file, $setting"; rm lovable/untracked.txt; GIT_CONFIG_GLOBAL="$PWD/settings" to; is $code 1 "$setting"; is "$(head -1 main/f.txt)" 1 "the revert with $setting"; rm settings
  done
}
case_untracked_files_are_safe_when_git_does_not_show_them() {
  pair; put lovable/n.txt theirs; commit lovable; git -C main config status.showUntrackedFiles no; put main/n.txt mine; to --take n.txt; is $code 2 exit; is "$(cat main/n.txt)" mine content
}
case_a_broken_tool_is_not_a_clean_result() {
  local name # not "tool": that is the folder with the scripts
  for name in sort sed; do pair_again; put lovable/f.txt v2; commit lovable; mkdir -p bin; printf '#!/bin/sh\nexit 137\n' > "bin/$name"; chmod +x "bin/$name"; PATH="$PWD/bin:$PATH" to; [[ $code != 0 ]] || fail "exit 0 although $name is broken"; says_not "0 to copy" "$name is broken, and the output"; rm "bin/$name"; done
  pair_again; : > rules; RULES_FILE="$PWD/rules" to; is $code 2 "empty ignore list"; echo '# nothing' > rules; RULES_FILE="$PWD/rules" to; is $code 2 "ignore list without rules"; echo '*' > rules; RULES_FILE="$PWD/rules" to; is $code 2 "ignore list that excludes everything"
}
case_disk_without_executable_bits_is_refused() {
  pair; git -C main config core.fileMode false; to; is $code 2 exit; says "core.fileMode is off"
}
case_dry_run_tells_about_uncommitted_files() {
  pair; put lovable/page.txt p; commit lovable; to; git -C main reset -q; to --dry-run; says "0 to copy"; says "Note: production has 1 changed or new file(s) that are not committed."
}

# --- AGENTS.md and its Lovable block -------------------------------------------------

case_agents_block_stays_in_lovable() {
  pair; sed -i 's/rule 2/rule 2 from Lovable/' lovable/AGENTS.md; commit lovable; to; is $code 0 exit; is "$(grep -c LOVABLE main/AGENTS.md)" 0 "block in production"; is "$(grep -c 'from Lovable' main/AGENTS.md)" 1 "the change"; commit main
  sed -i 's/rule 3/rule 3 from main/' main/AGENTS.md; commit main; from; is $code 0 exit; is "$(head -3 lovable/AGENTS.md)" "$BLOCK" "block in Lovable"; is "$(grep -c 'from main' lovable/AGENTS.md)" 1 "the change"; commit lovable; differ_in_nothing
}
case_agents_block_changed_by_lovable_alone_is_no_difference() {
  pair; sed -i 's/managed by Lovable/managed differently/' lovable/AGENTS.md; commit lovable; differ_in_nothing
}
case_agents_conflict_keeps_the_block() {
  pair; sed -i 's/rule 1/rule 1 from Lovable/' lovable/AGENTS.md; commit lovable; sed -i 's/rule 3/rule 3 from main/' main/AGENTS.md; commit main
  sed -i 's/managed by Lovable/managed differently/' lovable/AGENTS.md; commit lovable "Lovable rewrites its block"
  settle AGENTS.md; is "$(sed -n 2p lovable/AGENTS.md)" "managed differently" "the block"; is "$(grep -c from lovable/AGENTS.md)" 2 "both changes"
  to; is $code 0 "exit to main"; is "$(grep -c from main/AGENTS.md)" 2 "both changes in main"; is "$(grep -c LOVABLE main/AGENTS.md)" 0 "block in main"; commit main; differ_in_nothing
}
case_agents_deleted_in_production_leaves_the_block() {
  pair; git -C main rm -q AGENTS.md; commit main; from; is $code 0 exit; says "delete    AGENTS.md (deleted in production)"; is "$(cat lovable/AGENTS.md)" "$BLOCK" "the block of Lovable"
  is "$(git -C lovable status --porcelain)" "M  AGENTS.md" "staged"; commit lovable; differ_in_nothing; from --dry-run; says "0 to copy, 0 to delete, 0 kept, 0 in conflict"
  put main/AGENTS.md "new rules"; commit main; from; is $code 0 "written again"; is "$(cat lovable/AGENTS.md)" "$BLOCK"$'\n\n'"new rules" "block and text"; commit lovable; differ_in_nothing
}
case_agents_text_deleted_in_lovable() {
  pair; printf '%s\n' "$BLOCK" > lovable/AGENTS.md; commit lovable; to; is $code 0 exit; says "delete    AGENTS.md (deleted in Lovable)"; [[ ! -e main/AGENTS.md ]] || fail "still in production"; commit main; differ_in_nothing
  # production changed it meanwhile, and the decision is that it stays deleted: the block is not lost
  pair_again; printf '%s\n' "$BLOCK" > lovable/AGENTS.md; commit lovable; put main/AGENTS.md "changed rules"; commit main; from; is $code 1 "a question"; from --decided AGENTS.md; is $code 0 "decided: $(cat out)"
  is "$(git -C lovable show HEAD:AGENTS.md)" "$BLOCK" "the block is committed"; is "$(git -C lovable status --porcelain)" "" status; to; is $code 0 "to production"; [[ ! -e main/AGENTS.md ]] || fail "still in production"
}
case_agents_as_a_link_is_refused() {
  pair; echo "my notes" > notes.txt; rm main/AGENTS.md; ln -s ../notes.txt main/AGENTS.md; commit main; to --take AGENTS.md; is $code 2 "link in main"; is "$(cat notes.txt)" "my notes" "the file behind the link"
  pair_again; put lovable/CLAUDE.md personal; rm lovable/AGENTS.md; ln -s CLAUDE.md lovable/AGENTS.md; commit lovable; to; is $code 2 "link in Lovable"; is "$(grep -c personal main/AGENTS.md)" 0 "personal settings in main"
}
case_agents_block_in_main_is_reported() {
  pair; cp lovable/AGENTS.md main/AGENTS.md; commit main; to --dry-run; is $code 2 exit; says "belongs only into Lovable"
}
case_agents_mode_changes_once() {
  pair; chmod +x lovable/AGENTS.md; commit lovable; to; is $code 0 exit; [[ -x main/AGENTS.md ]] || fail "executable bit"; git -C main commit -qm mode; differ_in_nothing
}
case_agents_damaged_block_stops_everything() {
  local broken
  pair; for broken in '/LOVABLE:END/d' '/LOVABLE:BEGIN/d' 's/LOVABLE:BEGIN/LOVABLE:BEGIN v2/' 's/LOVABLE:/Lovable:/'; do
    sed -i "$broken" lovable/AGENTS.md; put lovable/n.txt "$broken"; commit lovable; to; is $code 2 "exit for $broken"; says "does not look as expected"; [[ ! -e main/n.txt ]] || fail "copied although the block is damaged"
    printf '%s\n\n%s' "$BLOCK" "$RULES" > lovable/AGENTS.md; commit lovable
  done
}

# --- Options and wrong use -------------------------------------------------------------

case_take_refuses_what_it_cannot_do() {
  pair; to --take nothing.txt; is $code 2 "unknown file"; says "do not differ"; to --take f.txt; is $code 2 "equal file"; to --take; is $code 2 "no file"; says "needs a value"
  put main/mine.txt mine; commit main; to --take mine.txt; is $code 2 "a file of production alone"; says "Lovable never had this file"; is "$(cat main/mine.txt)" mine "the file of production"
}
case_take_of_a_deletion() {
  pair; git -C lovable rm -q other.txt src/deep/c.txt; commit lovable; put main/other.txt M; put main/src/deep/c.txt M; commit main
  to --take other.txt; is $code 1 "exit, one conflict is left"; says "delete    other.txt (deleted in Lovable, changed in production)"; [[ ! -e main/other.txt ]] || fail "not deleted"; is "$(cat main/src/deep/c.txt)" M "not named"
  # and in Lovable, where it is recorded
  pair_again; git -C main rm -q other.txt; commit main; put lovable/other.txt L; commit lovable; from --take other.txt; is $code 0 exit; from --decided other.txt; is $code 0 "decided: $(cat out)"; [[ ! -e lovable/other.txt ]] || fail "still in Lovable"; is "$(git -C lovable status --porcelain)" "" status; differ_in_nothing
  pair_again; git -C lovable rm -q other.txt; commit lovable; put main/other.txt M; commit main; put main/other.txt "not committed"; to --take other.txt; is $code 2 "not committed"; is "$(cat main/other.txt)" "not committed" "the text on disk"
}
case_take_changes_only_the_named_file() {
  pair; put lovable/f.txt L; put lovable/other.txt L; commit lovable; put main/f.txt M; put main/other.txt M; commit main
  to --take f.txt; is $code 1 "exit, one conflict is left"; is "$(cat main/f.txt)" L "taken"; is "$(cat main/other.txt)" M "not named"
}
case_force_never_deletes_what_was_changed() {
  pair; put lovable/f.txt L; git -C lovable rm -q other.txt; commit lovable; put main/f.txt M; put main/other.txt M; commit main
  to --force; is $code 1 "exit, the deleted file is still a question"; is "$(cat main/f.txt)" L "taken"; is "$(cat main/other.txt)" M "deleted in Lovable, changed in main"
}
case_dry_run_changes_nothing() {
  pair; put lovable/f.txt L; put lovable/n.txt n; git -C lovable rm -q src/deep/c.txt; commit lovable; put main/other.txt M; commit main
  local before; before="$(cd main && git status --porcelain && find . -path ./.git -prune -o -type f -print0 | sort -z | xargs -0 sha256sum)"
  to --dry-run; says "Dry run: nothing was changed."; is "$(cd main && git status --porcelain && find . -path ./.git -prune -o -type f -print0 | sort -z | xargs -0 sha256sum)" "$before" "production"
}
case_wrong_use_is_explained() {
  pair; to --wrong; is $code 2 option; says "unknown option"; to something; is $code 2 "a stray word"; PRODUCTION="$PWD/nowhere" to; is $code 2 path; says "folder not found"; PRODUCTION="$PWD/lovable" to; is $code 2 same; says "same folder"
  mkdir plain; PRODUCTION="$PWD/plain" to; is $code 2 "no repo"; says "not the root of a git repo"; bash "$tool/sync.sh" to > out 2>&1; [[ $? != 0 ]] || fail "it runs without the bridge"; says "start this with"
  git clone -q --depth 1 "file://$PWD/main" shallow; PRODUCTION="$PWD/shallow" to; is $code 2 shallow; says "shallow clone"
}
case_runs_from_any_folder() {
  pair; put lovable/n.txt n; commit lovable; local here="$PWD"; (cd / && LOVABLE="$here/lovable" PRODUCTION="$here/main" engine to > "$here/out" 2>&1); says "1 to copy"; is "$(cat main/n.txt)" n content
}
case_started_from_a_git_hook() {
  # Git sets GIT_DIR and its relatives for hooks and aliases; `git -C` would then work on the wrong repository
  pair; put lovable/n.txt n; commit lovable; git init -q third; put third/x x; commit third
  GIT_DIR="$PWD/third/.git" GIT_WORK_TREE="$PWD/third" GIT_INDEX_FILE="$PWD/third/.git/index" to; is $code 0 exit; says "1 to copy"; is "$(cat main/n.txt 2>&1)" n content
}

# --- Settling a conflict: --merge and --decided ------------------------------------------------

case_merge_writes_and_decided_records() {
  pair; sed -i 's/^3$/3 L/' lovable/f.txt; commit lovable; sed -i 's/^20$/20 M/' main/f.txt; commit main; local before; before="$(git -C lovable rev-parse HEAD)"
  from --merge f.txt; is $code 0 exit; is "$(grep -c '[LM]$' lovable/f.txt)" 2 "both changes"; is "$(git -C lovable rev-parse HEAD)" "$before" "nothing is committed yet"
  from --decided f.txt -m "Merge the numbers"; is $code 0 exit; is "$(git -C lovable log -1 --format=%s)" "Merge the numbers" message; is "$(git -C lovable status --porcelain)" "" "status"
  is "$(git -C lovable rev-parse HEAD^1)" "$before" "the first parent is Lovable as it was"; is "$(git -C lovable show HEAD^2:f.txt)" "$(cat main/f.txt)" "the second parent holds the version of production"
  from --dry-run; is $code 0 exit; says "keep      f.txt (newer in Lovable)"; to; is $code 0 exit; says "update    f.txt"; commit main; differ_in_nothing
}
case_merge_with_places_left_to_decide() {
  pair; sed -i 's/^3$/3 L/' lovable/f.txt; commit lovable; sed -i 's/^3$/3 M/' main/f.txt; commit main
  from --merge f.txt; is $code 1 exit; says "(1 places left to decide"; is "$(grep -c '^<<<<<<< Lovable$' lovable/f.txt)" 1 marker
  from --decided f.txt; is $code 2 "--decided with markers"; says "still places to decide"
  put lovable/f.txt "3 L and M"; from --decided f.txt; is $code 0 exit; to; is $code 0 "exit to main"; is "$(cat main/f.txt)" "3 L and M" content
}
case_merge_refuses_what_it_cannot_merge() {
  pair; printf '\0\1' > lovable/b.bin; commit lovable; to; commit main; printf '\0L' > lovable/b.bin; commit lovable; printf '\0M' > main/b.bin; commit main
  from --merge b.bin; is $code 2 binary; says "not a text file"; is "$(od -An -c lovable/b.bin | tr -d ' ')" '\0L' "the binary file is untouched"
  put lovable/f.txt L; commit lovable; git -C main rm -q f.txt; commit main; put main/f.txt "another file"; commit main; from --merge f.txt; is $code 2 "no certain common version"; says "not certain"
  from --merge other.txt; is $code 2 "no conflict"; says "not in conflict"
  put lovable/f.txt "not committed"; from --take f.txt; is $code 2 "uncommitted"; is "$(cat lovable/f.txt)" "not committed" "uncommitted work"
}
case_decided_takes_only_the_named_files() {
  pair; put lovable/f.txt L; put lovable/other.txt L; commit lovable; put main/f.txt M; put main/other.txt M; commit main
  put lovable/src/deep/c.txt "unfinished work"; from --dry-run; from --decided f.txt; is $code 0 exit
  is "$(git -C lovable status --porcelain)" " M src/deep/c.txt" "other work stays uncommitted"; from --dry-run; says "CONFLICT  other.txt"; says_not "CONFLICT  f.txt"
  from --decided src/nothing.txt; is $code 2 "no such file"; from --decided f.txt --take other.txt; is $code 2 "with another option"
}
case_decided_for_every_kind_of_answer() {
  pair; local name; for name in a b c d; do put lovable/$name.txt $name; done; commit lovable; to; commit main
  put lovable/a.txt L; put lovable/b.txt L; git -C lovable rm -q c.txt; put lovable/d.txt L; commit lovable; put main/a.txt M; put main/b.txt M; put main/c.txt M; git -C main rm -q d.txt; commit main
  from --take a.txt; from --decided a.txt --decided b.txt --decided c.txt --decided d.txt; is $code 0 exit   # GitLab's, Lovable's, stays deleted, stays although deleted there
  is "$(cat lovable/a.txt lovable/b.txt lovable/d.txt | tr '\n' ' ')$(ls lovable/c.txt 2>&1 | grep -c 'No such')" "M L L 1" "Lovable"; from --dry-run; is $code 0 "nothing left to decide"
  to; is $code 0 "exit to main"; says "update    b.txt"; says "add       d.txt"; says "delete    c.txt"; says "2 to copy, 1 to delete, 0 kept, 0 in conflict"
}
case_decided_with_links_and_the_executable_bit() {
  pair; put lovable/run.sh x; commit lovable; to; commit main; put lovable/run.sh L; ln -sf f.txt lovable/l; commit lovable; put main/run.sh M; chmod +x main/run.sh; ln -sf other.txt main/l; commit main
  from --take run.sh --take l; from --decided run.sh --decided l; is $code 0 exit; [[ -x lovable/run.sh ]] || fail "executable bit"; is "$(readlink lovable/l)" other.txt link; differ_in_nothing
}

case_decided_only_for_the_version_that_was_looked_at() {
  # The merge is written, somebody changes the file on GitLab, and the next session records the old merge
  pair; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/other.txt L; commit lovable; sed -i 's/^20$/20 M/' main/f.txt; put main/other.txt M; commit main; from --merge f.txt
  sed -i 's/^10$/10 M2/' main/f.txt; put main/other.txt M2; commit main "Meanwhile"; from --decided f.txt; is $code 2 "production changed after --merge"; from --decided other.txt; is $code 2 "production changed after the dry run"
  from --dry-run; from --decided other.txt; is $code 0 "looked at again"; from --decided f.txt; is $code 2 "a dry run does not renew the merge"
  git -C lovable checkout -q f.txt; from --merge f.txt; from --decided f.txt; is $code 0 "merged again"; is "$(grep -c '[LM]2\{0,1\}$' lovable/f.txt)" 3 "all three changes"
  pair_again; put lovable/f.txt L; commit lovable; put main/f.txt M; commit main; from --decided f.txt; is $code 2 "never listed"; says "has listed this file"
}
case_decided_for_files_that_were_settled_one_after_the_other() {
  # Take one file, merge the next, write the third by hand, and record all of them at the end
  pair; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/other.txt L; put lovable/src/deep/c.txt L; commit lovable; sed -i 's/^20$/20 M/' main/f.txt; put main/other.txt M; put main/src/deep/c.txt M; commit main
  from --dry-run; from --take other.txt; put lovable/src/deep/c.txt "L and M"; from --merge f.txt; from --decided other.txt --decided f.txt --decided src/deep/c.txt; is $code 0 "exit: $(cat out)"
  from --dry-run; is $code 0 "nothing left"; to; is $code 0 "to main"; git -C main commit -qm take; differ_in_nothing
}
case_merge_tells_what_gets_lost() {
  pair; lines 40 > lovable/f.txt; commit lovable; to; git -C main commit -qm take; lines 30 > lovable/f.txt; echo end >> lovable/f.txt; commit lovable "take ten lines back"; sed -i 's/^2$/2 M/' main/f.txt; commit main
  from --merge f.txt; is $code 0 exit; says "takes 10 line(s) from production's text"
}
case_decided_fails_without_a_trace() {
  pair; sed -i 's/^3$/3 L/' lovable/f.txt; commit lovable; sed -i 's/^20$/20 M/' main/f.txt; commit main; from --merge f.txt
  local before; before="$(git -C lovable rev-parse HEAD)"; touch lovable/.git/index.lock; from --decided f.txt; is $code 2 "exit while another program holds the index"; rm lovable/.git/index.lock
  is "$(git -C lovable rev-parse HEAD)" "$before" "the branch"; is "$(git -C lovable diff --staged --name-only)" "" "staged files"; from --decided f.txt; is $code 0 "the second try"; is "$(git -C lovable show HEAD:f.txt | grep -c '[LM]$')" 2 "both changes are committed"
}
case_decided_never_publishes_private_text() {
  pair; echo notes.md >> lovable/.gitignore; commit lovable; put lovable/notes.md "my private notes"; put main/notes.md shared; commit main; from --decided notes.md; is $code 2 "a file that git ignores"
  pair_again; mkdir -p shared; put shared/a.md "private, outside"; ln -s ../shared lovable/docs; commit lovable; put main/docs/a.md G; commit main; from --decided docs/a.md; is $code 2 "a file behind a link"
  pair_again; put lovable/f.txt L; commit lovable; put main/f.txt M; commit main; git -C lovable update-index --assume-unchanged f.txt; put lovable/f.txt "KEY=local"; from --decided f.txt; is $code 2 "hidden text in Lovable"; from --merge f.txt; is $code 2 "--merge over hidden text"; is "$(cat lovable/f.txt)" "KEY=local" "the hidden text"
  pair_again; put lovable/f.txt L; commit lovable; put main/f.txt M; commit main; git -C main update-index --skip-worktree f.txt; put main/f.txt "KEY=machine"; from --decided f.txt; is $code 2 "hidden text in main"
  pair_again; put lovable/.env old; git -C lovable add -f .env; commit lovable; put main/.env M; git -C main add -f .env; commit main; put lovable/.env "KEY=new"; from --decided .env; is $code 2 "a file of the ignore list"
  ! git -C lovable log --all -p | grep -qE 'my private notes|private, outside|KEY=' || fail "private text is in the history"
}
case_decided_refuses_folders_and_left_over_markers() {
  pair; put lovable/src/deep/c.txt L; commit lovable; put main/src/deep/c.txt M; commit main; from --decided src; is $code 2 "a folder"; is "$(git -C lovable log -1 --format=%s)" work "nothing committed"
  sed -i 's/^3$/3 L/' lovable/f.txt; commit lovable; sed -i 's/^3$/3 M/' main/f.txt; commit main; from --merge f.txt; sed -i '/^<<<<<<< /d' lovable/f.txt; from --decided f.txt; is $code 2 "half of the markers"
}
case_merge_refuses_links() {
  pair; put notes.txt precious; for repo in lovable main; do ln -s f.txt $repo/link; commit $repo; done; ln -sfn ../notes.txt lovable/link; commit lovable; ln -sfn other.txt main/link; commit main; from --merge link; is $code 2 exit; is "$(cat notes.txt)" precious "the file behind the link"
}

# --- What must not reach production by accident ------------------------------------------------

case_to_never_writes_on_main() {
  pair; git -C main switch -q main; put lovable/n.txt n; commit lovable; to --dry-run; is $code 0 "a dry run is fine"
  to; is $code 2 exit; says "switch it to a feature branch first"; [[ ! -e main/n.txt ]] || fail "written on main"; git -C main checkout -q --detach; to; is $code 2 "without a branch"
}
case_names_of_the_tooling_are_stopped() {
  local n=0 words=('run sync-to-main-repo.sh' '/^scripts\/sync\//' 'see internal/sync' 'The Sync Scripts' 'the private-skill skill' 'internal/README.md') fine=('an async script' 'sync the clocks' 'the copy tooling' 'scripts/delivery' 'internal/plan')
  pair; for word in "${words[@]}"; do put lovable/docs/x.md "$word"; commit lovable; to; is $code 2 "«$word»"; says "name this tooling or something private"; [[ ! -e main/docs/x.md ]] || fail "copied: $word"; done
  git -C lovable rm -q docs/x.md; put lovable/docs/private-skill.md x; commit lovable; to --dry-run; is $code 2 "in the name of a file"; git -C lovable rm -q docs/private-skill.md
  # a file that git shows as binary, a link that points at the scripts, and a hidden file
  put lovable/.gitattributes '*.gen.ts -diff'; put lovable/x.gen.ts '// run internal/sync/sync-to-main-repo.sh'; commit lovable; to; is $code 2 "a file with -diff"; git -C lovable rm -q x.gen.ts; mkdir -p lovable/docs; ln -s ../internal/sync/sync-to-main-repo.sh lovable/docs/copy.sh; commit lovable; to; is $code 2 "a link to the scripts"; git -C lovable rm -q docs/copy.sh
  put lovable/hidden.md private-skill; commit lovable; git -C lovable update-index --skip-worktree hidden.md; to; is $code 2 "a hidden file"; git -C lovable update-index --no-skip-worktree hidden.md; git -C lovable rm -q hidden.md
  for word in "${fine[@]}"; do n=$((n + 1)); put lovable/docs/fine$n.md "$word"; done; commit lovable; to; is $code 0 "harmless words: $(cat out)"
}
case_only_copied_files_are_staged() {
  pair; put lovable/n.txt n; put lovable/f.txt L; commit lovable; put main/.env secret; put main/test-results/x.json x
  to; is $code 0 exit; git -C main commit -qm "Feature"; is "$(git -C main show --name-only --format= HEAD | tr '\n' ' ')" "f.txt n.txt " "committed files"; is "$(git -C main status --porcelain | tr '\n' ' ')" "?? .env ?? test-results/ " "what was lying there"
  printf '%s\n' '*.tmp' >> main/.gitignore; git -C main commit -qam ignore; put lovable/keep.tmp k; commit lovable; to; git -C main commit -qm "Feature"; rm -r main/.env main/test-results; differ_in_nothing
}
case_tells_what_was_staged_before() {
  pair; put lovable/f.txt v2; commit lovable; put main/other.txt half-finished; git -C main add other.txt; to; is $code 0 exit; says "Note: other.txt was staged in production before"; says_not "Note: f.txt"
}
case_ready_protects_the_files_of_gitlab_alone() {
  # The conflict in .gitignore was settled with the side of the branch, and a colleague's lines are gone
  world; put lovable/n.txt n; commit lovable; git -C main switch -qc feature/x; echo '/connected-external-repos/*' >> main/.gitignore; git -C main commit -qm "Ignore links" -- .gitignore; to; git -C main commit -qm "Add n"; to --ready; is $code 0 "a line more in .gitignore"; says ".gitignore"
  elsewhere gitlab "echo '*.colleague' >> .gitignore; echo ci > .gitlab-ci.yml"; git -C main fetch -q; git -C main merge -q --no-commit origin/main > /dev/null 2>&1; git -C main checkout -q HEAD -- .gitignore; git -C main commit -q --no-edit
  to --ready; is $code 2 "a line of a colleague is gone"; says "removes 1 line(s) from .gitignore"
}
case_ready_looks_into_the_branch() {
  world; put lovable/n.md 'run sync-to-main-repo.sh'; commit lovable; git -C main switch -qc feature/x; cp lovable/n.md main/n.md; put main/.env secret; commit main "Add a page"; to --ready; is $code 2 "a hand copy that names the scripts"; says "the branch brings"
  git -C lovable rm -q n.md; commit lovable; git -C main rm -q n.md; commit main "Remove it"; to --ready; says "only in production: .env"
}
case_ready_says_what_is_missing() {
  world; put lovable/n.txt n; commit lovable; git -C main switch -q main; to --ready; is $code 2 "on main"
  git -C main switch -qc feature/x; to --ready; is $code 2 "not copied"; says "still differ"; to; to --ready; is $code 2 "not committed"; says "not committed"
  git -C main commit -qm "Take over from the sync scripts"; to --ready; is $code 2 "commit message"; says "a commit message names this tooling or something private"
  git -C main switch -q main; git -C main switch -qc feature/y; to; git -C main commit -qm "Add n"; to --ready; is $code 0 "ready"; says "Ready: feature/y"
  elsewhere gitlab "echo m > m.txt"; git -C main fetch -q; to --ready; is $code 2 "main moved"; says "origin/main has commits"
  git -C main switch -qc feature/from-lovable; to --ready; is $code 2 "name of the branch"; says "the name of the branch"
}

# --- Whole rounds, as the skill does them --------------------------------------------------

# Steps 2 to 5: bring main in on a Lovable branch, send the result to a branch of production
bring_in() { git -C lovable switch -q "feature/$1" 2> /dev/null || git -C lovable switch -qc "feature/$1"; from; git -C lovable diff --staged --quiet || git -C lovable commit -qm "Bring in main"; }
send_out() { git -C main switch -q "feature/$1" 2> /dev/null || git -C main switch -qc "feature/$1"; to; is $code 0 "sending out"; git -C main commit -q --allow-empty -m "Feature $1"; to --ready; is $code 0 "ready: $(cat out)"; }
# "Main moved", items 3 and 4: merge main without committing, keep the side of the branch, put Lovable's state, commit once
main_into_branch() {
  git -C main switch -q "feature/$1"; git -C main merge -q --no-ff --no-commit main > /dev/null 2>&1
  git -C main diff --name-only --diff-filter=U -z | while IFS= read -r -d '' name; do git -C main checkout -q HEAD -- "$name" 2> /dev/null || git -C main rm -q -- "$name"; done
  to "${@:2}"; is $code 0 "Lovable's state on the branch: $(cat out)"; git -C main commit -q --no-edit; to --ready; is $code 0 "ready: $(cat out)"
}
# Step 7: after the merge request is merged
finish() {
  git -C main switch -q main; git -C main pull -q --ff-only || fail "main cannot be pulled"
  local squash=(); git -C main merge-base --is-ancestor "feature/$1" main || squash=(--squashed "feature/$1")
  git -C lovable switch -q main; git -C lovable pull -q --no-rebase --no-edit || fail "Lovable cannot be pulled"
  git -C lovable merge -q --no-edit "feature/$1" || fail "Lovable main and the branch conflict"
  from "${squash[@]}"; is $code 0 "bringing the merged main back: $(cat out)"
  git -C lovable diff --staged --quiet || git -C lovable commit -qm "Bring back main"; from --dry-run "${squash[@]}"; says "0 to copy, 0 to delete"
  git -C lovable push -q origin main || fail "Lovable cannot be pushed"
}

case_round_with_a_conflict_and_a_review() {
  world; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/new.txt n; git -C lovable rm -q other.txt; commit lovable; git -C lovable push -q
  elsewhere gitlab "sed -i 's/^20\$/20 M/' f.txt; echo m > m.txt"; git -C main pull -q --ff-only
  bring_in one; is $code 1 "the conflict"; settle f.txt; is "$(grep -c '[LM]$' lovable/f.txt)" 2 "both changes"
  git -C main switch -qc feature/one; to; says "delete    other.txt"; git -C main commit -qm "Feature one"; to --ready; is $code 0 ready; git -C main push -q -u origin feature/one
  reviewer one "sed -i 's/^10\$/10 R/' f.txt"; merge_request feature/one; finish one
  is "$(grep -c '[LMR]$' lovable/f.txt)" 3 "all three changes in Lovable"; differ_in_nothing
  put lovable/f.txt next; commit lovable; to --dry-run; is $code 0 "the next round starts clean"; says "1 to copy, 0 to delete, 0 kept"
}
case_round_while_gitlab_is_down() {
  world; put lovable/new.txt n; commit lovable; mv gitlab.git away.git; git -C main fetch -q 2> /dev/null && fail "GitLab should be down"
  bring_in two; send_out two; mv away.git gitlab.git; git -C main fetch -q; to --ready; is $code 0 "main did not move"
  git -C main push -q -u origin feature/two; merge_request feature/two; finish two; differ_in_nothing
}
case_round_while_gitlab_is_down_and_main_moves() {
  world; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/other.txt L; put lovable/new.txt n; commit lovable; mv gitlab.git away.git
  bring_in three; send_out three; mv away.git gitlab.git
  elsewhere gitlab "sed -i 's/^20\$/20 M/' f.txt; git rm -q other.txt; echo m > m.txt; echo ci > .gitlab-ci.yml"
  git -C main fetch -q; to --ready; is $code 2 "main moved"; git -C main switch -q main; git -C main pull -q --ff-only; bring_in three; is $code 1 "conflicts with the new main"; settle f.txt
  from --decided other.txt; is $code 0 "deleted in main, and the decision is to keep it"
  main_into_branch three; is "$(cat main/.gitlab-ci.yml)" ci "the file of GitLab alone"; is "$(grep -c '[LM]$' main/f.txt)" 2 "both changes"; is "$(git -C main rev-list --count --min-parents=2 main..HEAD)" 1 "one merge commit, nothing in between"
  git -C main push -q -u origin feature/three; merge_request feature/three; finish three; is "$(cat lovable/other.txt)" L "the decision holds"; differ_in_nothing
}
case_round_with_a_squashed_request() {
  # Without --squashed, the page that the reviewer deleted would be sent again in the next round, without a question
  world; put lovable/f.txt L; put lovable/page.txt p; put lovable/untouched.txt u; lines > lovable/other.txt; commit lovable; bring_in four; send_out four; git -C main push -q -u origin feature/four
  reviewer four "echo 'L and review' > f.txt; git rm -q page.txt; git checkout -q HEAD~1 -- other.txt"; merge_request feature/four squash
  git -C main switch -q main; git -C main pull -q --ff-only; ! git -C main merge-base --is-ancestor feature/four main || fail "a squash should be visible"
  git -C lovable switch -q main; git -C lovable merge -q --no-edit feature/four; from --dry-run; says "keep      page.txt (only in Lovable)" "without --squashed, the dry run"
  from --squashed feature/four; is $code 1 "with --squashed"; says "CONFLICT  other.txt"; says "delete    page.txt"; says "update    f.txt"; is "$(cat lovable/f.txt)" "L and review" "the reviewed text"
  says_not "Note: nothing of"; from --squashed feature/nothing; is $code 2 "no such branch"; git -C lovable commit -qm "The reviewed text"; from --squashed feature/four --take other.txt; from --decided other.txt; finish four; differ_in_nothing
}
case_request_finds_out_how_it_was_merged() {
  local way
  for way in merge squash; do
    rm -rf lovable main github.git gitlab.git else; world; put lovable/f.txt L; put lovable/page.txt p; put lovable/n.txt n; commit lovable; bring_in req; send_out req; git -C main push -q -u origin feature/req
    from --request feature/req; is $code 2 "on the feature branch"; git -C main switch -q main; from --dry-run --request feature/req; is $code 2 "not merged yet"; says "probably not merged"
    # work that was committed on the branch and never pushed is nobody's deletion
    git -C main switch -q feature/req; put lovable/later.txt later; commit lovable; to; git -C main commit -qm "Never pushed"; reviewer req "git rm -q page.txt"; merge_request feature/req $way
    git -C main fetch -q; git -C main switch -q main; git -C main pull -q --ff-only; git -C lovable switch -q main; git -C lovable merge -q --no-edit feature/req
    from --dry-run --request feature/req; is $code 0 "$way: $(cat out)"; says "delete    page.txt"; says "keep      later.txt (only in Lovable)"; says "1 commit(s) of feature/req were never sent"
    if [[ $way == merge ]]; then says "merged with a merge commit"; else says "squashed or rebased"; fi
  done
}
case_squashed_with_a_request_that_is_not_merged() {
  world; put lovable/f.txt "new work"; put lovable/n.txt n; commit lovable; bring_in ten; send_out ten; git -C main switch -q main; put main/f.txt "work of somebody else"; commit main
  from --dry-run --squashed feature/ten; says "Note: nothing of feature/ten is in main as it was sent"
}
case_round_while_lovable_keeps_working() {
  world; put lovable/a.txt a; commit lovable; git -C lovable push -q; bring_in five; send_out five; git -C main push -q -u origin feature/five
  elsewhere github "echo later > later.txt; sed -i 's/^5\$/5 later/' f.txt"; merge_request feature/five; finish five
  is "$(cat lovable/later.txt)" later "later work"; to --dry-run; is $code 0 exit; says "2 to copy, 0 to delete, 0 kept"
}
case_round_with_a_reviewer_and_then_main_moves() {
  # "Main moved before the merge", item by item. Without item 1 the reviewer's commit was lost without a word.
  world; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/other.txt L; commit lovable; bring_in seven; send_out seven; git -C main push -q -u origin feature/seven
  reviewer seven "sed -i 's/^10\$/10 R/' f.txt; echo reviewed > src/deep/c.txt; echo r > r.txt"
  elsewhere gitlab "sed -i 's/^20\$/20 M/' f.txt; git rm -q other.txt; echo m > m.txt"
  git -C main fetch -q; git -C main switch -q feature/seven; git -C main pull -q --no-rebase --no-edit || fail "the branch cannot be pulled"
  bring_in seven; is $code 0 "1. the reviewer's work"; is "$(cat lovable/src/deep/c.txt)" reviewed "reviewed file in Lovable"
  git -C main switch -q main; git -C main pull -q --ff-only; bring_in seven; is $code 1 "2. the new main"; settle f.txt; from --decided other.txt
  main_into_branch seven; is "$(grep -c '[LMR]$' main/f.txt)" 3 "all three changes"; is "$(cat main/src/deep/c.txt)" reviewed "reviewed file on the branch"; is "$(cat main/other.txt)" L "the decision"
  git -C main push -q || fail "the branch cannot be pushed without force"; merge_request feature/seven; finish seven; is "$(cat lovable/r.txt)" r "the reviewer's new file"; differ_in_nothing
}
case_round_with_a_reviewer_during_the_push() {
  # A reviewer commits while Lovable's correction is on its way: the push is refused, and nothing may be forced
  world; put lovable/a.txt a; commit lovable; bring_in nine; send_out nine; git -C main push -q -u origin feature/nine
  git -C lovable switch -q feature/nine; put lovable/a.txt corrected; commit lovable; send_out nine; reviewer nine "echo r > r.txt; sed -i 's/^10\$/10 R/' f.txt"
  ! git -C main push -q 2> /dev/null || fail "the push should be refused"; git -C main pull -q --no-rebase --no-edit || fail "the reviewer's work does not merge"
  bring_in nine; is "$(cat lovable/r.txt)" r "the reviewer's file in Lovable"; to --ready; is $code 0 "ready: $(cat out)"; git -C main push -q || fail "the second push"
  merge_request feature/nine; finish nine; is "$(cat lovable/a.txt)" corrected "the correction"; differ_in_nothing
}
case_restored_by_a_reviewer_and_deleted_on_main() {
  # GitLab main made and deleted a file before the round, a reviewer brings it back on the branch: "delete" is a question, before the run
  world; elsewhere gitlab "echo x > x.txt"; elsewhere gitlab "git rm -q x.txt"; git -C main pull -q --ff-only; put lovable/n.txt n; commit lovable
  bring_in eight; send_out eight; git -C main push -q -u origin feature/eight; reviewer eight "echo x > x.txt"; git -C main pull -q --ff-only; bring_in eight; is "$(cat lovable/x.txt)" x "the reviewer's file"
  git -C main switch -q main; from --dry-run; says "delete    x.txt (deleted in production)"
  from --decided x.txt; is $code 0 "the answer is no, keep it"; from; says_not "delete    x.txt"; is "$(cat lovable/x.txt)" x "the kept file"
}
case_nothing_in_main_names_the_scripts() {
  world; commit lovable; bring_in six; send_out six; ! git -C main grep -nIE 'sync-(from|to)-main|sync-main-repo|internal/sync' > leak || fail "leak: $(cat leak)"
  is "$(git -C main ls-files | grep -c internal)" 0 "files of internal/"
}

# --- The commands of PROCEDURE.md, run as they are written ---------------------------

# skill <start of a heading> <number of the block under it> [sed expression]...: the placeholders are filled in, nothing else
skill() {
  local heading="$1" number="$2" fill=(-e 's/<NAME>/skill/g') expression
  shift 2; for expression in "$@"; do fill+=(-e "$expression"); done
  awk -v heading="## $heading" -v number="$number" '
    /^## / { here = index($0, heading) == 1 }
    here && /^ *```/ { if (open) { open = 0 } else { open = 1; count++ }; next }
    here && open && count == number { sub(/^   /, ""); print }' "$plugin/engine/PROCEDURE.md" | sed "${fill[@]}" > commands
  [[ -s commands ]] || fail "the procedure has no block $number under «$heading»"
  # lovable-git-bridge as the procedure calls it, for this pair
  mkdir -p tools; printf '#!/usr/bin/env bash\n[[ "$1" == engine ]] || exit 3; shift; exec bash "%s" "$@"\n' "$tool/sync.sh" > tools/lovable-git-bridge; chmod +x tools/lovable-git-bridge
  (cd lovable && PATH="$PWD/../tools:$PATH" BRIDGE_LOVABLE="$PWD" BRIDGE_PRODUCTION="$PWD/../main" BRIDGE_RULES="$root/rules" bash ../commands) > out 2>&1; code=$?
}
G=../main

case_skill_commands_for_a_whole_round() {
  world; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/new.txt n; git -C lovable rm -q other.txt; commit lovable; git -C lovable push -q; elsewhere gitlab "sed -i 's/^20\$/20 M/' f.txt; echo m > m.txt"
  skill "1. Look" 1; is $code 0 "step 1"; says "behind 1]"
  skill "2. Bring" 1; is $code 1 "step 2, dry run with a conflict"; says "add       m.txt"; says "CONFLICT  f.txt"; skill "2. Bring" 2 's/"Bring in ..."/"Bring in main"/'; is $code 0 "step 2, commit"
  from --merge f.txt; skill "3. Conflicts" 1 's/FILE --decided FILE2/f.txt/'; is $code 0 "step 3: $(cat out)"
  skill "5. Send" 1; is $code 0 "step 5, main"; says_not behind; skill "5. Send" 2; is $code 0 "step 5, dry run"; says "delete    other.txt"
  skill "5. Send" 3; is $code 0 "step 5, copy"; skill "5. Send" 4 's/"\.\.\."/"Add new"/'; is $code 0 "step 5: $(cat out)"; says "Ready: feature/skill"
  git -C main push -q -u origin feature/skill; merge_request feature/skill
  skill "7. After" 1; is $code 0 "step 7: $(cat out)"; says "merged with a merge commit"; says "0 to copy, 0 to delete"
  git -C lovable push -q || fail "push of Lovable"; git -C lovable branch -q -d feature/skill || fail "branch -d in Lovable"; git -C main branch -q -d feature/skill || fail "branch -d in GitLab"; differ_in_nothing
}
case_skill_commands_while_gitlab_is_down() {
  world; put lovable/new.txt n; commit lovable; git -C lovable push -q; mv gitlab.git away.git
  skill "1. Look" 1; says "does not appear to be a git repository"; local down=('s/git -C "$G" pull --ff-only/git -C "$G" merge --ff-only origin\/main/' 's/^git -C "$G" fetch; //')
  skill "2. Bring" 1 "${down[@]}"; is $code 0 "step 2: $(cat out)"; says "keep      new.txt"
  skill "5. Send" 2; is $code 0 "step 5, dry run"; skill "5. Send" 3; is $code 0 "step 5, copy"; skill "5. Send" 4 "${down[@]}" 's/"\.\.\."/"Add new"/'; is $code 0 "step 5: $(cat out)"; says "Ready: feature/skill"
  mv away.git gitlab.git; skill "Production does not answer" 1; is $code 0 "GitLab is back: $(cat out)"; says "Ready: feature/skill"
  git -C main push -q -u origin feature/skill || fail push; merge_request feature/skill; skill "7. After" 1; is $code 0 "step 7: $(cat out)"; differ_in_nothing
}
case_skill_commands_when_the_branch_and_main_moved() {
  world; sed -i 's/^3$/3 L/' lovable/f.txt; put lovable/page.txt p; put lovable/plain.txt x; commit lovable; git -C lovable push -q
  skill "1. Look" 1; skill "2. Bring" 1; is $code 0 "step 2"; skill "5. Send" 2; echo '/links/*' >> main/.gitignore; git -C main commit -qm "Ignore links" -- .gitignore; skill "5. Send" 3; skill "5. Send" 4 's/"\.\.\."/"Add a page"/'; is $code 0 "step 5: $(cat out)"; git -C main push -q -u origin feature/skill
  reviewer skill "sed -i 's/^10\$/10 R/' f.txt; git rm -q page.txt"; elsewhere gitlab "sed -i 's/^20\$/20 M/' f.txt; echo '*.colleague' >> .gitignore; echo ci > .gitlab-ci.yml"
  skill "The branch or main moved" 1; is $code 0 "item 1: $(cat out)"; says "update    f.txt"; says "delete    page.txt"; from; git -C lovable commit -qm "Bring in the review"
  skill "The branch or main moved" 2; is $code 1 "item 2"; says "CONFLICT  f.txt"; from --merge f.txt; from --decided f.txt; is $code 0 "deciding f.txt"
  # item 3, inline in the text: a file that travels keeps the side of the branch, a file of GitLab alone is merged by hand
  (cd lovable && git -C "$G" switch -q feature/skill && git -C "$G" merge -q --no-ff --no-commit main) > /dev/null 2>&1; git -C main checkout -q HEAD -- f.txt; printf '%s\n' node_modules '*.ignored' '/links/*' '*.colleague' > main/.gitignore; git -C main add .gitignore
  skill "The branch or main moved" 3 's/ *# when only.*//'; is $code 0 "item 4: $(cat out)"; says "Ready: feature/skill"; is "$(grep -c '[LMR]$' main/f.txt)" 3 "all three changes on the branch"; is "$(tail -2 main/.gitignore | tr '\n' ' ')" "/links/* *.colleague " "both lines in .gitignore"
  git -C main push -q || fail push; merge_request feature/skill squash; skill "7. After" 1; is $code 0 "step 7: $(cat out)"; says "squashed or rebased"; says "0 to copy, 0 to delete"
  ! git -C main branch -q -d feature/skill 2> /dev/null || true; is "$(cat main/.gitlab-ci.yml)" ci "the pipeline of GitLab"; differ_in_nothing
}

# --- Run them -----------------------------------------------------------------------------------

mapfile -t cases < <(declare -F | sed -n 's/^declare -f case_//p' | grep -F -- "${1-}")
(( ${#cases[@]} )) || { echo "No case with «$1» in its name"; exit 1; }
export -f $(declare -F | sed 's/^declare -f //'); export tool plugin root tick BLOCK RULES G
printf '%s\n' "${cases[@]}" | xargs -P 6 -I{} bash -uc 'mkdir "$root/{}" && cd "$root/{}" && { case_{}; } > noise 2>&1; echo $? > ended' || true
failed=0
for name in "${cases[@]}"; do
  if [[ ! -e "$root/$name/ended" ]]; then echo "BROKEN  ${name//_/ }"; sed 's/^/  /' "$root/$name/noise" | tail -5; failed=$((failed + 1))
  elif [[ -s "$root/$name/problems" ]]; then echo "FAIL    ${name//_/ }"; cat "$root/$name/problems"; failed=$((failed + 1))
  else echo "ok      ${name//_/ }"; fi
done
echo; echo "${#cases[@]} cases, $failed failed"
(( ! failed ))
