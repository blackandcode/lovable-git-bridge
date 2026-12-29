#!/usr/bin/env bash
# Brings the shared files of a Lovable repository and a production repository together, new, changed and deleted ones, and
# decides from the two histories alone what may be overwritten or deleted. It is the first generation of the bridge. The
# normal way records its starting points and does not need this; it is kept for cases in which no starting point is known.
# See PROCEDURE.md.
# Started by: lovable-git-bridge engine from|to. Needs bash 4.4+, git and rsync (on Windows: WSL).
# After every change here run: bash tests/engine/run-cases.sh
set -euo pipefail
shopt -s inherit_errexit # a command that fails inside $(...) stops the script as well
export LC_ALL=C GIT_OPTIONAL_LOCKS=0
# Inside a hook or an alias git points these at another repo, and "git -C" would follow them.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_COMMON_DIR GIT_NAMESPACE GIT_PREFIX GIT_LITERAL_PATHSPECS GIT_GLOB_PATHSPECS GIT_NOGLOB_PATHSPECS GIT_ICASE_PATHSPECS

usage() {
  cat <<'TXT'
Usage: lovable-git-bridge engine from [options]   production -> Lovable
       lovable-git-bridge engine to   [options]   Lovable -> production

  --dry-run          show the plan, change nothing
  --take FILE        take the source version of this one file, although it is in conflict or newer
                     in the destination. If the source deleted the file, it is deleted
  --force            take the source version of every file in conflict; prefer --take. A file that
                     one side deleted and the other changed stays a question

  Only from production, to settle a conflict in Lovable:
  --merge FILE       write the merge of both versions into Lovable, for you to check
  --decided FILE     commit FILE as it is in Lovable now, also when it is deleted there. The history
                     then shows that production's version was seen. -m TEXT sets the message
  --request BRANCH   the merge request of BRANCH is merged: finds out how, and if it was squashed or
                     rebased, compares as if it had been merged with a merge commit
  --squashed BRANCH  the same without finding out; only if you are sure that it is merged

  Only to production:
  --ready            check whether its feature branch can be pushed

--take, --merge and --decided can be repeated. Pull both repos first. Only --decided commits; what
is copied or deleted is staged: look at it with git diff --staged, then commit it.
What is never copied: lovable-git-bridge project show.

A file is copied or deleted only when the destination has nothing of its own to lose: its version
is an earlier one of the source, and it never had a later one. Otherwise it is left alone:
  newer in the destination   kept; sync in the other direction to get it
  conflict, exit code 1      changed in both, deleted in one and changed in the other, or back to
                             an older version in one of them
A file that only the destination ever had is kept. One that is not committed there is never deleted.

Exit codes: 0 done, 1 conflicts or places to decide are left, 2 stopped by an error.
TXT
}

die() { echo "Error: $*" >&2; exit 2; }

lovable="${BRIDGE_LOVABLE:?start this with: lovable-git-bridge engine}"
main="${BRIDGE_PRODUCTION:?start this with: lovable-git-bridge engine}"
rules="${BRIDGE_RULES:?start this with: lovable-git-bridge engine}"
target="${BRIDGE_TARGET:-main}" # the branch of production that changes only through requests
# What names this tooling, or anything else that is private. A file that holds one of these is not copied to production.
private="${BRIDGE_PRIVATE:-lovable-git-bridge}"

direction="${1:-}"
[[ $# -eq 0 ]] || shift
case "$direction" in
  to | from) ;;
  -h | --help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

dry_run=0 force=0 ready=0 request="" squashed="" message=""
declare -A take=() merge=() decided=()
while (( $# )); do
  case "$1" in
    --dry-run) dry_run=1 ;;
    --force) force=1 ;;
    --ready) ready=1 dry_run=1 ;;
    --take | --merge | --decided | --request | --squashed | -m)
      [[ -n "${2-}" ]] || die "$1 needs a value"
      case "$1" in
        --take) take["$2"]=1 ;;
        --merge) merge["$2"]=1 ;;
        --decided) decided["$2"]=1 ;;
        --request) request="$2" ;;
        --squashed) squashed="$2" ;;
        -m) message="$2" ;;
      esac
      shift ;;
    -h | --help) usage; exit 0 ;;
    -*) die "unknown option: $1" ;;
    *) die "unexpected: $1" ;;
  esac
  shift
done
if [[ "$direction" == to ]]; then
  (( ${#merge[@]} + ${#decided[@]} == 0 )) && [[ -z "$request$squashed" ]] || die "--merge, --decided, --request and --squashed work only from production: conflicts are settled in Lovable"
else
  (( ! ready )) || die "--ready works only to production"
fi
(( ${#decided[@]} == 0 || ${#take[@]} + ${#merge[@]} + force + dry_run == 0 )) || die "--decided cannot be combined with other options than -m"

command -v rsync >/dev/null || die "rsync is required"
[[ -s "$rules" ]] || die "missing or empty: $rules"
for repo in "$lovable" "$main"; do [[ -d "$repo" ]] || die "folder not found: $repo"; done
lovable="$(cd "$lovable" && pwd)" main="$(cd "$main" && pwd)"
[[ ! "$main" -ef "$lovable" ]] || die "both sides are the same folder"
for repo in "$lovable" "$main"; do
  [[ "$(git -C "$repo" rev-parse --show-toplevel 2>/dev/null || true)" -ef "$repo" ]] || die "not the root of a git repo: $repo"
  git -C "$repo" rev-parse -q --verify HEAD >/dev/null || die "no commits yet: $repo"
  [[ "$(git -C "$repo" rev-parse --is-shallow-repository)" == false ]] || die "shallow clone, the full history is needed: $repo"
  [[ -z "$(git -C "$repo" ls-files --unmerged)" ]] || die "a merge with conflicts is not finished: $repo"
  [[ "$(git -C "$repo" config --type=bool --default true core.fileMode)" == true ]] || die "core.fileMode is off in $repo, so nobody knows which files are executable; keep the clone on a Linux disk (not under /mnt/c) and set it to true"
done
main_branch="$(git -C "$main" branch --show-current)"
if [[ "$direction" == to ]] && (( ! dry_run || ready )); then
  [[ -n "$main_branch" && "$main_branch" != "$target" ]] || die "production is on ${main_branch:-no branch}; switch it to a feature branch first, its $target changes only through requests"
fi

# --request and --squashed: the state of the branch that production's host got, and how it came into main
if [[ -n "$request$squashed" ]]; then
  name="${request:-$squashed}" sent="refs/remotes/origin/${request:-$squashed}"
  [[ "$main_branch" == "$target" ]] || die "production is on ${main_branch:-no branch}; switch it to $target and pull first"
  if git -C "$main" rev-parse -q --verify "$sent^{commit}" >/dev/null; then
    # The local branch can hold commits that were never pushed. They are nobody's deletion.
    if git -C "$main" rev-parse -q --verify "refs/heads/$name^{commit}" >/dev/null; then
      unsent="$(git -C "$main" rev-list --count "$sent..refs/heads/$name")"
      (( unsent == 0 )) || echo "Note: $unsent commit(s) of $name were never sent; what they hold counts as new work of Lovable."
    fi
  else
    sent="refs/heads/$name"
    git -C "$main" rev-parse -q --verify "$sent^{commit}" >/dev/null || die "production knows no branch $name"
    echo "Note: origin/$name is not known here, so the local branch stands for what was sent."
  fi
  # Files that the branch changed and that main has in the same version
  fork="$(git -C "$main" merge-base HEAD "$sent")"
  arrived="$(comm -23 <(git -C "$main" diff --name-only --no-renames "$fork" "$sent" | sort) <(git -C "$main" diff --name-only --no-renames HEAD "$sent" | sort) | wc -l)"
  if git -C "$main" merge-base --is-ancestor "$sent" HEAD; then
    echo "$name was merged with a merge commit."
    squashed=""
  elif (( arrived )) || [[ -n "$squashed" ]]; then
    (( arrived )) || echo "Note: nothing of $name is in main as it was sent. Make sure that the request is really merged."
    echo "$name was squashed or rebased; it is compared as if it had been merged with a merge commit."
    squashed="$sent"
  else
    die "nothing of $name is in main as it was sent, so the request is probably not merged; if you are sure that it is, use --squashed $name"
  fi
fi

if [[ "$direction" == to ]]; then
  src="$lovable" dst="$main" src_name="Lovable" dst_name="production"
else
  src="$main" dst="$lovable" src_name="production" dst_name="Lovable"
fi

# Working files of this run alone: two runs side by side, also a dry run beside a real one, would
# otherwise read each other's lists and overwrite files that only the other plan names
store="$(git -C "$lovable" rev-parse --absolute-git-dir)/lovable-git-bridge"
mkdir -p "$store"
find "$store" -mindepth 1 -maxdepth 1 -name 'run.*' -mmin +1440 -exec rm -rf {} +
work="$(mktemp -d "$store/run.XXXXXX")"
open=0 # set before the script ends with 1 on purpose; every other failure ends with 2
trap 'code=$?; rm -rf "$work"; (( code == 0 || open )) || exit 2' EXIT

# The settings of a user must not change what git log prints: the plan is made from it
git_log() { git -c log.showSignature=false -c log.showRoot=true -c log.diffMerges=separate -C "$1" log "${@:2}"; }

# Two lists that outlive a run: production's version of each file that a run from production
# listed as open, and of each file that --merge or --take used. --decided vouches for these.
recall() { # <list> <array>
  local path version
  local -n recall_out="$2"
  [[ -f "$store/$1" ]] || return 0
  while IFS= read -r -d '' path && IFS= read -r -d '' version; do recall_out["$path"]="$version"; done < "$store/$1"
}
remember() { # <list> <array>
  local path
  local -n remember_in="$2"
  : > "$work/$1"
  for path in "${!remember_in[@]}"; do
    [[ -z "${remember_in["$path"]}" ]] || printf '%s\0%s\0' "$path" "${remember_in["$path"]}" >> "$work/$1"
  done
  mv "$work/$1" "$store/$1"
}
declare -A listed=() used=()
if [[ "$direction" == from ]]; then recall listed listed; recall used used; fi

# patiently <input file> <git arguments>: an editor or another git program may hold the index for a moment
patiently() {
  local input="$1" try
  shift
  for try in {1..20}; do
    if git "$@" < "$input" 2> "$work/error"; then return 0; fi
    grep -q 'index.lock' "$work/error" || break
    sleep 0.1
  done
  cat "$work/error" >&2
  return 1
}

# --- AGENTS.md: the block Lovable writes into it stays in the Lovable repo ----

block='/^<!-- LOVABLE:BEGIN -->/,/^<!-- LOVABLE:END -->/'
without_block() { sed "${block}d" | sed '/./,$!d'; } # also drops the empty lines left at the top
nothing="$(git hash-object --stdin < /dev/null)"
# only_block <hash of a whole AGENTS.md> <hash of it without the block>: it holds nothing else. Between the two repos such
# a file counts as gone, so that a deletion can travel and the block still stays in Lovable
only_block() { [[ "$2" == "$nothing" && "$1" != "$nothing" ]]; }

for repo in "$lovable" "$main"; do
  [[ ! -L "$repo/AGENTS.md" ]] || die "$repo/AGENTS.md is a link; the engine would write or read whatever it points at"
  [[ -f "$repo/AGENTS.md" ]] || continue
  begin="$(grep -c '^<!-- LOVABLE:BEGIN -->' "$repo/AGENTS.md" || true)" end="$(grep -c '^<!-- LOVABLE:END -->' "$repo/AGENTS.md" || true)"
  rest="$(without_block < "$repo/AGENTS.md")"
  [[ "$begin" == "$end" ]] && ! grep -qiE 'lovable:(begin|end)' <<< "$rest" ||
    die "the Lovable block in $repo/AGENTS.md does not look as expected; it could be copied or lost, so nothing is copied"
  [[ "$repo" != "$main" || "$begin" == 0 ]] || die "$repo/AGENTS.md holds a Lovable block, which belongs only into Lovable; remove it there"
done

# incoming <path>: the text of a source file as it belongs into the destination
incoming() {
  if [[ "$1" != AGENTS.md ]]; then cat -- "$src/$1"; return; fi
  if [[ "$direction" == from && -f "$dst/AGENTS.md" ]] && grep -q '^<!-- LOVABLE:BEGIN -->' "$dst/AGENTS.md"; then
    sed -n "${block}p" "$dst/AGENTS.md"
    echo
  fi
  without_block < "$src/AGENTS.md"
}

# --- Reading the two repos ----------------------------------------------------
#
# A version of a file is "mode:blob hash", or "gone" when there is no file.

# excluded: of the NUL-separated paths on stdin, those the ignore list names. A repo of its own
# that knows only this list lets git do the matching.
git init -q "$work/rules"
mkdir -p "$work/rules/.git/info"
cp "$rules" "$work/rules/.git/info/exclude"
excluded() { git -C "$work/rules" -c core.excludesFile=/dev/null check-ignore --no-index -z --stdin || [[ $? -eq 1 ]]; }
[[ "$(printf '%s\0' .env .lovable/x src/app.ts | excluded | tr '\0' ' ')" == ".env .lovable/x " ]] || die "the list $rules does not work: it has to exclude .env and .lovable/, and not everything"

# on_disk <repo> <path>: the version of a file as it is on disk now
on_disk() {
  local file="$1/$2" mode=100644 hash
  if [[ -L "$file" ]]; then
    mode=120000 hash="$(readlink -n "$file" | git hash-object --stdin)"
  elif [[ -f "$file" ]]; then
    [[ ! -x "$file" ]] || mode=100755
    if [[ "$2" == AGENTS.md ]]; then
      hash="$(without_block < "$file" | git hash-object --stdin)"
      if only_block "$(git hash-object --stdin < "$file")" "$hash"; then echo gone; return; fi
    else hash="$(git -C "$1" hash-object -- "$2")"; fi
  else
    echo gone; return
  fi
  echo "$mode:$hash"
}

# scan <repo> <array>: path -> version of every synced file, tracked or new, as it is on disk
scan() {
  local repo="$1" meta path mode hash
  local -n scan_out="$2"
  local -A skip=()
  git -C "$repo" ls-files -z --cached --others --exclude-standard > "$work/files"
  excluded < "$work/files" > "$work/skip"
  while IFS= read -r -d '' path; do skip["$path"]=1; done < "$work/skip"
  git -C "$repo" ls-files -z --stage > "$work/index"
  while IFS=$'\t' read -r -d '' meta path; do
    [[ -z "${skip["$path"]-}" ]] || continue
    read -r mode hash _ <<< "$meta"
    [[ "$mode" == 160000 ]] || scan_out["$path"]="$mode:$hash"
  done < "$work/index"
  git -C "$repo" ls-files -z --modified --others --exclude-standard > "$work/changed"
  while IFS= read -r -d '' path; do
    [[ -n "${skip["$path"]-}" || "$path" == */ ]] || scan_out["$path"]="$(on_disk "$repo" "$path")"
  done < "$work/changed"
  [[ -z "${scan_out[AGENTS.md]-}" ]] || scan_out[AGENTS.md]="$(on_disk "$repo" AGENTS.md)"
}

# version_in <repo> <commit> <path>: the version of a file in a commit
version_in() {
  local entry mode hash rest
  entry="$(git -C "$1" ls-tree "$2" -- ":(literal)$3")"
  [[ -n "$entry" ]] || { echo gone; return; }
  read -r mode _ hash _ <<< "$entry"
  if [[ "$3" == AGENTS.md ]]; then
    rest="$(git -C "$1" cat-file blob "$hash" | without_block | git hash-object --stdin)"
    if only_block "$hash" "$rest"; then echo gone; return; fi
    hash="$rest"
  fi
  echo "$mode:$hash"
}

# history <repo> <array>: path -> "|version|version|...", every version committed on the current
# branch, newest first. Newest by ancestry (--topo-order), not by date: the clocks of a developer, of
# Lovable and of production's host differ, and the plan depends on this order.
history() {
  local repo="$1" tip=HEAD meta path mode hash version
  local -n history_out="$2"
  local -A agents=()
  if [[ -n "$squashed" && "$repo" == "$main" ]]; then
    # A squash leaves no trace of the versions on the branch: compare with a merge commit that no branch knows
    tip="$(git -C "$repo" commit-tree 'HEAD^{tree}' -p HEAD -p "$squashed" -m "as if $squashed had been merged")"
  fi
  git_log "$repo" --topo-order -m --format= --raw -z --no-abbrev --no-renames "$tip" -- > "$work/log"
  while IFS= read -r -d '' meta && IFS= read -r -d '' path; do
    read -r _ mode _ hash _ <<< "$meta"
    if [[ "$mode" == 000000 ]]; then version=gone
    elif [[ "$path" == AGENTS.md ]]; then
      [[ -n "${agents["$hash"]-}" ]] || agents["$hash"]="$(git -C "$repo" cat-file blob "$hash" | without_block | git hash-object --stdin)"
      version="$mode:${agents["$hash"]}"
      if only_block "$hash" "${agents["$hash"]}"; then version=gone; fi
    else version="$mode:$hash"; fi
    history_out["$path"]="${history_out["$path"]-|}$version|"
  done < "$work/log"
}

describe() { echo "$2: $1 ($(git_log "$1" -1 --format='%h %cs'), branch $(git -C "$1" branch --show-current))"; }
describe "$src" "From"
describe "$dst" "To  "
echo

# The comparison relies on history, so what is synced has to be committed in the source.
git -C "$src" status --porcelain -z --no-renames --untracked-files=all > "$work/status"
uncommitted=()
while IFS= read -r -d '' entry; do uncommitted+=("${entry:3}"); done < "$work/status"
if (( ${#uncommitted[@]} )); then
  declare -A skip_uncommitted=()
  printf '%s\0' "${uncommitted[@]}" > "$work/files"
  excluded < "$work/files" > "$work/skip"
  while IFS= read -r -d '' path; do skip_uncommitted["$path"]=1; done < "$work/skip"
  for i in "${!uncommitted[@]}"; do [[ -z "${skip_uncommitted["${uncommitted[$i]}"]-}" ]] || unset "uncommitted[$i]"; done
fi
if (( ${#uncommitted[@]} )); then
  printf '  %s\n' "${uncommitted[@]}" | sort >&2
  die "commit these files in $src_name first"
fi

declare -A src_now=() dst_now=() src_old=() dst_old=()
scan "$src" src_now

# --- --decided: record a decision in Lovable ------------------------------------
#
# One new commit with two parents: Lovable as it was, and a commit beside it that holds the main
# repo's version of the files. So the branch never stands at production's version, where
# Lovable's own text would be missing if somebody stopped halfway.

if (( ${#decided[@]} )); then
  tip="$(git -C "$lovable" rev-parse HEAD)" names=()
  printf '%s\0' "${!decided[@]}" | sort -z > "$work/files"
  mapfile -d '' -t names < "$work/files"
  # All checks first. What is committed here is pushed later, so nothing private may slip in.
  for path in "${names[@]}"; do
    before="$(version_in "$lovable" "$tip" "$path")"
    [[ "$before" != 040000:* && ( ! -d "$lovable/$path" || -L "$lovable/$path" ) ]] || die "--decided $path: this is a folder; name the files"
    [[ "${src_now["$path"]:-gone}" != "$before" ]] || die "--decided $path: both repos have the same version of this file, or none"
    printf '%s\0' "$path" | excluded > "$work/skip"
    [[ ! -s "$work/skip" ]] || die "--decided $path: the ignore list names this file, it never travels"
    part="$path"
    while [[ "$part" == */* ]]; do
      part="${part%/*}"
      [[ ! -L "$lovable/$part" ]] || die "--decided $path: $part is a link in Lovable"
    done
    if [[ "$before" == gone && -e "$lovable/$path" ]] && git -C "$lovable" check-ignore -q --no-index -- "$path"; then
      die "--decided $path: git ignores this file in Lovable, and the commit would publish it"
    fi
    flags="$(git -C "$lovable" ls-files -v -- ":(literal)$path")"
    [[ "$flags" != [a-zS]* ]] || die "--decided $path: git was told to hide changes of this file in Lovable"
    now="$(on_disk "$main" "$path")"
    [[ "$now" == "${src_now["$path"]:-gone}" ]] || die "--decided $path: it was changed in production, and git does not show that"
    [[ -n "${listed["$path"]-}" ]] || die "--decided $path: no run from production has listed this file as open; start with --dry-run and read what changed"
    [[ "$now" == "${listed["$path"]}" ]] || die "--decided $path: production changed this file after you looked at it; start again with --dry-run"
    [[ -z "${used["$path"]-}" || "$now" == "${used["$path"]}" ]] || die "--decided $path: production changed this file after --merge or --take; undo that with git checkout, and do it again"
    ! grep -qsE $'^(<{7} Lovable|[|]{7} last common|>{7} production)\r?$' "$lovable/$path" || die "--decided $path: there are still places to decide; look for <<<<<<< and >>>>>>> in the file"
  done
  # Two lists of index entries: production's version of the files, and what is in Lovable now
  : > "$work/theirs"; : > "$work/mine"
  entry() { # <list> <version> <hash> <path>
    if [[ "$2" == gone ]]; then printf '0 %s\t%s\0' "${tip//?/0}" "$4" >> "$1"
    else printf '%s %s\t%s\0' "${2%%:*}" "$3" "$4" >> "$1"; fi
  }
  for path in "${names[@]}"; do
    version="${src_now["$path"]:-gone}" hash=""
    if [[ "$version" == 120000:* ]]; then hash="$(readlink -n "$main/$path" | git -C "$lovable" hash-object -w --stdin)"
    elif [[ "$version" != gone ]]; then hash="$(incoming "$path" | git -C "$lovable" hash-object -w --stdin --path="$path")"; fi
    entry "$work/theirs" "$version" "$hash" "$path"
    version="$(on_disk "$lovable" "$path")" hash=""
    if [[ "$path" == AGENTS.md && "$version" == gone && -f "$lovable/$path" ]]; then # only the block is left, and it stays in Lovable
      if [[ -x "$lovable/$path" ]]; then version=100755:block; else version=100644:block; fi
    fi
    if [[ "$version" == 120000:* ]]; then hash="$(readlink -n "$lovable/$path" | git -C "$lovable" hash-object -w --stdin)"
    elif [[ "$version" != gone ]]; then hash="$(git -C "$lovable" hash-object -w -- "$path")"; fi
    entry "$work/mine" "$version" "$hash" "$path"
  done
  tree_with() { # <list>: the last commit of Lovable with these entries
    rm -f "$work/tree"
    GIT_INDEX_FILE="$work/tree" git -C "$lovable" read-tree "$tip"
    GIT_INDEX_FILE="$work/tree" git -C "$lovable" update-index --add --replace -z --index-info < "$1"
    GIT_INDEX_FILE="$work/tree" git -C "$lovable" write-tree
  }
  tree="$(tree_with "$work/theirs")"
  seen="$(git -C "$lovable" commit-tree "$tree" -p "$tip" -m "The production version of: ${names[*]}")"
  tree="$(tree_with "$work/mine")"
  commit="$(git -C "$lovable" commit-tree "$tree" -p "$tip" -p "$seen" -m "${message:-Settle with production: ${names[*]}}")"
  # First the index, then the branch: if the first fails, nothing has happened yet
  patiently "$work/mine" -C "$lovable" update-index --add --replace -z --index-info || die "another git program holds the index of Lovable; nothing was committed, try again"
  git -C "$lovable" update-ref -m "lovable-git-bridge: decided" HEAD "$commit" "$tip" || die "the branch of Lovable moved meanwhile; nothing was committed, try again"
  for path in "${names[@]}"; do used["$path"]="" listed["$path"]=""; done
  remember used used
  remember listed listed
  printf '  decided   %s\n' "${names[@]}"
  echo "Committed in Lovable: $(git_log "$lovable" -1 --format='%h %s')"
  exit 0
fi

scan "$dst" dst_now
history "$src" src_old
history "$dst" dst_old
(( ${#src_now[@]} )) || die "nothing to copy in $src"

# --- Plan ---------------------------------------------------------------------

# only_other_moved <version> <own history> <other history>: the other side has had this version and
# moved on, to versions that were never here. Without the second half, a file that deliberately went
# back to an older version would look out of date and be overwritten.
only_other_moved() {
  local version newer="${3%%"|$1|"*}"
  [[ "$3" == *"|$1|"* ]] || return 1
  for version in ${newer//|/ }; do [[ "$2" != *"|$version|"* ]] || return 1; done
}

# in_the_way <path>: why this file cannot simply be written in the destination
in_the_way() {
  local part="$1" now
  if [[ -d "$dst/$1" && ! -L "$dst/$1" ]]; then echo "$1 is a folder in $dst_name"; return; fi
  while [[ "$part" == */* ]]; do
    part="${part%/*}"
    if [[ -L "$dst/$part" ]] || [[ -e "$dst/$part" && ! -d "$dst/$part" ]]; then echo "$part is not a folder in $dst_name"; return; fi
  done
  if [[ "${dst_now["$1"]:-gone}" == gone ]] && [[ -e "$dst/$1" || -L "$dst/$1" ]] && [[ "$1" != AGENTS.md || "$(on_disk "$dst" "$1")" != gone ]]; then echo "a file with this name that git ignores is in $dst_name"; return; fi
  # git can be told to hide changes (skip-worktree, assume-unchanged), and an editor can save at any time
  now="$(on_disk "$dst" "$1")"
  [[ "$now" == "${dst_now["$1"]:-gone}" ]] || { echo "it was changed in $dst_name, and git does not show that"; return; }
  now="$(git -C "$dst" status --porcelain --untracked-files=no --no-renames -- ":(literal)$1")"
  [[ ! "$now" =~ ^[MADTU][MDTU] ]] || { echo "another text of it is staged in $dst_name than the one on disk"; return; }
  if [[ "${src_now["$1"]:-gone}" == gone ]]; then # to be deleted here; what the source still has on disk is not in its git
    git_has "$1" || echo "it is not committed in $dst_name"
    return
  fi
  now="$(on_disk "$src" "$1")"
  [[ "$now" == "${src_now["$1"]}" ]] || echo "it was changed in $src_name, and git does not show that"
}

# git_has <path>: the destination has committed this version of the file, or takes it over in a merge that is not committed yet
git_has() {
  local commit
  for commit in HEAD MERGE_HEAD; do
    if git -C "$dst" rev-parse -q --verify "$commit^{commit}" > /dev/null && [[ "$(version_in "$dst" "$commit" "$1")" == "${dst_now["$1"]:-gone}" ]]; then return 0; fi
  done
  return 1
}

copy=() delete=() keep=() conflicts=()
declare -A why=() by_hand=()
keep() { keep+=("$1"); why["$1"]="$2"; }
conflict() { conflicts+=("$1"); why["$1"]="$2"; }
printf '%s\0' "${!src_now[@]}" "${!dst_now[@]}" | sort -zu > "$work/files"
mapfile -d '' -t all < "$work/files"
for path in "${all[@]}"; do
  s="${src_now["$path"]:-gone}" d="${dst_now["$path"]:-gone}"
  [[ "$s" != "$d" ]] || continue
  s_old="${src_old["$path"]-}" d_old="${dst_old["$path"]-}"
  action=""
  if [[ "$d" == gone && -z "$d_old" ]]; then action=add
  elif [[ "$s" == gone && -z "$s_old" ]]; then keep "$path" "only in $dst_name"
  elif only_other_moved "$d" "$d_old" "$s_old"; then
    if [[ "$s" == gone ]]; then action=delete
    elif [[ "$d" == gone ]]; then action=add
    else action=update; fi
  elif only_other_moved "$s" "$s_old" "$d_old"; then
    if [[ "$d" == gone ]]; then keep "$path" "deleted in $dst_name"
    elif [[ "$s" == gone ]]; then keep "$path" "made again in $dst_name"
    else keep "$path" "newer in $dst_name"; fi
  elif [[ "$s_old" == *"|$d|"* || "$d_old" == *"|$s|"* ]]; then conflict "$path" "one side went back to an older version, or deleted or restored the file"
  elif [[ "$d" == gone ]]; then conflict "$path" "deleted in $dst_name, changed in $src_name"
  elif [[ "$s" == gone ]]; then conflict "$path" "deleted in $src_name, changed in $dst_name"
  else conflict "$path" "changed in both"; fi

  if [[ -n "$action" ]]; then
    obstacle="$(in_the_way "$path")"
    if [[ -n "$obstacle" ]]; then conflict "$path" "$obstacle"; by_hand["$path"]=1
    elif [[ "$action" == delete ]]; then echo "  delete    $path (deleted in $src_name)"; delete+=("$path")
    else printf '  %-9s %s\n' "$action" "$path"; copy+=("$path"); fi
  fi
done

# newest_common <history> <other history>: the newest version in the first that is also in the second
newest_common() {
  local version
  for version in ${1//|/ }; do [[ "$2" != *"|$version|"* ]] || { echo "$version"; return; }; done
}

# merge_base <path>: the Lovable commit that holds the last version both sides had, when it is certain:
# both histories name the same one, and neither side deleted the file after it (what came later under
# that name can be another file)
merge_base() {
  local version commit newer
  version="$(newest_common "${src_old["$1"]-}" "${dst_old["$1"]-}")"
  [[ -n "$version" && "$version" != gone && "$version" == "$(newest_common "${dst_old["$1"]-}" "${src_old["$1"]-}")" ]] || return 0
  newer="${src_old["$1"]%%"|$version|"*}${dst_old["$1"]%%"|$version|"*}"
  [[ "$newer" != *"|gone"* ]] || return 0
  for commit in $(git_log "$lovable" --format=%H --full-history -- ":(literal)$1"); do
    if [[ "$(version_in "$lovable" "$commit" "$1")" == "$version" ]]; then echo "$commit"; return; fi
  done
}

# committed <path>: overwriting is safe only when git can bring the old version back
committed() {
  local state
  state="$(git -C "$dst" status --porcelain --ignored --untracked-files=all -- ":(literal)$1")" || die "git status failed in $dst"
  [[ -z "$state" ]] || die "$1 has uncommitted changes in $dst_name; commit them first"
}

# --take and --force: these files get the source version. Only --take also deletes.
if (( force || ${#take[@]} )); then
  for path in "${!take[@]}"; do
    [[ "${src_now["$path"]:-gone}" != "${dst_now["$path"]:-gone}" ]] || die "--take $path: the two repos do not differ in a file with this name"
    [[ "${src_now["$path"]:-gone}" != gone || -n "${src_old["$path"]-}" ]] || die "--take $path: $src_name never had this file; if it is not wanted, delete it in $dst_name yourself"
    obstacle="$(in_the_way "$path")"
    [[ -z "$obstacle" ]] || die "--take $path: $obstacle; clear that by hand first"
  done
  taken=()
  # takes <path> <keep or conflict>: whether this file is one of them; if so, it goes to the files to copy
  takes() {
    [[ -n "${take["$1"]-}" ]] || { (( force )) && [[ "$2" == conflict && "${src_now["$1"]:-gone}" != gone && -z "${by_hand["$1"]-}" && -z "$(in_the_way "$1")" ]]; } || return 1
    committed "$1"
    taken+=("$1")
  }
  left=(); for path in "${conflicts[@]}"; do takes "$path" conflict || left+=("$path"); done; conflicts=("${left[@]}")
  left=(); for path in "${keep[@]}"; do takes "$path" keep || left+=("$path"); done; keep=("${left[@]}")
  for path in "${taken[@]}"; do
    if [[ "${src_now["$path"]:-gone}" == gone ]]; then echo "  delete    $path (${why["$path"]})"; delete+=("$path")
    else echo "  take      $path (${why["$path"]})"; copy+=("$path"); fi
  done
fi

if [[ "$direction" == from ]]; then
  # Earlier entries stay: a file that is settled on disk is not open any more, and still waits for --decided
  for path in "${delete[@]}" "${conflicts[@]}" "${!take[@]}"; do listed["$path"]="${src_now["$path"]:-gone}"; done
  remember listed listed
fi

# --merge: write the merge of both versions into Lovable
unresolved=0
if (( ${#merge[@]} )); then
  for path in "${!merge[@]}"; do
    [[ "${why["$path"]-}" == "changed in both" ]] || die "--merge $path: this file is not in conflict because both changed it; decide with --take or leave it, then --decided"
    obstacle="$(in_the_way "$path")"
    [[ -z "$obstacle" ]] || die "--merge $path: $obstacle"
    [[ ! -L "$lovable/$path" && ! -L "$main/$path" ]] || die "--merge $path: this is a link; choose one version with --take, or leave Lovable's"
    committed "$path"
    base="$(merge_base "$path")"
    [[ -n "$base" ]] || die "--merge $path: the last common version is not certain; read git log -p of this file in both repos and write the result by hand"
    git -C "$lovable" show "HEAD:$path" > "$work/ours"
    git -C "$lovable" show "$base:$path" > "$work/common"
    incoming "$path" > "$work/theirs"
    places=0
    git merge-file -p -L Lovable -L "last common" -L "production" "$work/ours" "$work/common" "$work/theirs" > "$work/merged" || places=$?
    (( places < 128 )) || die "--merge $path: this is not a text file; choose one version with --take, or leave Lovable's"
    if (( ! dry_run )); then cat "$work/merged" > "$lovable/$path"; used["$path"]="${src_now["$path"]}"; fi
    if (( places )); then echo "  merge     $path ($places places left to decide; look for <<<<<<<)"; unresolved=1
    else
      away_there="$(diff "$work/theirs" "$work/merged" | grep -c '^<' || true)" away_here="$(diff "$work/ours" "$work/merged" | grep -c '^<' || true)"
      echo "  merge     $path (nothing left to decide; it takes $away_there line(s) from production's text and $away_here from Lovable's; read it)"
    fi
  done
  left=(); for path in "${conflicts[@]}"; do [[ -n "${merge["$path"]-}" ]] || left+=("$path"); done; conflicts=("${left[@]}")
  if (( ! dry_run )); then remember used used; fi
fi

for path in "${keep[@]}"; do echo "  keep      $path (${why["$path"]})"; done
for path in "${conflicts[@]}"; do echo "  CONFLICT  $path (${why["$path"]})"; done

echo
echo "${#copy[@]} to copy, ${#delete[@]} to delete, ${#keep[@]} kept, ${#conflicts[@]} in conflict"

# Nothing that names this tooling reaches production.
if [[ "$direction" == to ]] && (( ${#copy[@]} )); then
  named="$(printf '%s\n' "${copy[@]}" | grep -iE -- "$private" || [[ $? -eq 1 ]])"
  lines="$(git -C "$src" --literal-pathspecs grep --cached -naiE -e "$private" -- "${copy[@]}" || [[ $? -eq 1 ]])"
  for path in "${copy[@]}"; do
    [[ "${src_now["$path"]}" == 120000:* ]] || continue
    target="$(readlink -n "$src/$path")"
    ! grep -qiE -- "$private" <<< "$target" || named+="$path (what the link points at)"
  done
  if [[ -n "$named$lines" ]]; then
    { [[ -z "$named" ]] || printf '  %s\n' "$named"; [[ -z "$lines" ]] || printf '%s\n' "$lines" | cut -c1-200 | sed 's/^/  /'; } >&2
    die "these files or lines name this tooling or something private, which must not reach production; reword them in Lovable first"
  fi
fi

if (( ready )); then
  problems=()
  (( ${#copy[@]} + ${#delete[@]} + ${#keep[@]} + ${#conflicts[@]} == 0 )) || problems+=("the two repos still differ in the files above")
  git -C "$main" status --porcelain --untracked-files=all > "$work/status"
  [[ ! -s "$work/status" ]] || problems+=("production has files that are not committed")
  if git -C "$main" rev-parse -q --verify origin/$target >/dev/null; then
    git -C "$main" merge-base --is-ancestor origin/$target HEAD || problems+=("main moved: origin/$target has commits that $main_branch does not have")
    messages="$(git_log "$main" --format='%h %B' origin/$target..HEAD | grep -iE -- "$private" || [[ $? -eq 1 ]])"
    [[ -z "$messages" ]] || problems+=("a commit message names this tooling or something private: $messages")
    git -C "$main" diff --name-only --no-renames -z origin/$target...HEAD > "$work/files"
    excluded < "$work/files" | tr '\0' ' ' > "$work/own"
    { tr '\0' '\n' < "$work/files"; git -C "$main" diff --text origin/$target...HEAD | grep -aE '^[+]' || true; } > "$work/brought"
    lines="$(grep -aiE -- "$private" "$work/brought" | cut -c1-200 || [[ $? -eq 1 ]])"
    [[ -z "$lines" ]] || problems+=("the branch brings text that names this tooling or something private: $lines")
    git -C "$main" diff --numstat --no-renames -z origin/$target HEAD > "$work/numbers"
    while IFS=$'\t' read -r -d '' _ minus path; do
      [[ "$minus" != 0 && " $(cat "$work/own")" == *" $path "* ]] || continue
      problems+=("the branch removes $minus line(s) from $path, a file that only production has; merge it by hand and keep the work of others")
    done < "$work/numbers"
  else problems+=("production does not know origin/$target"); fi
  ! printf '%s\n' "$main_branch" | grep -qiE -- "$private|lovable" || problems+=("the name of the branch says something private: $main_branch")
  [[ ! -s "$work/own" ]] || echo "In this branch and only in production: $(cat "$work/own")(right for its .gitignore and CI files, wrong for anything private)"
  if (( ${#problems[@]} )); then printf '  %s\n' "${problems[@]}" >&2; die "$main_branch is not ready to be pushed"; fi
  echo "Ready: $main_branch is committed, equals Lovable and contains origin/$target as of the last fetch."
  exit 0
fi

# --- Apply --------------------------------------------------------------------

# replaced <path>: the hash of the text that has just been replaced or deleted
replaced() {
  local file="$work/replaced/$1" rest
  if [[ ! -e "$file" && ! -L "$file" ]]; then echo gone
  elif [[ -L "$file" ]]; then readlink -n "$file" | git hash-object --stdin
  elif [[ "$1" == AGENTS.md ]]; then
    rest="$(without_block < "$file" | git hash-object --stdin)"
    if only_block "$(git hash-object --stdin < "$file")" "$rest"; then echo gone; else echo "$rest"; fi
  else git -C "$dst" hash-object --path="$1" -- "$file"; fi
}

if (( dry_run )); then
  echo "Dry run: nothing was changed."
  git -C "$dst" status --porcelain --untracked-files=all > "$work/status"
  if [[ -s "$work/status" ]]; then echo "Note: $dst_name has $(wc -l < "$work/status") changed or new file(s) that are not committed."; fi
else
  if [[ "$direction" == to ]]; then
    now="$(git -C "$main" branch --show-current)"
    [[ "$now" == "$main_branch" ]] || die "somebody switched production from $main_branch to ${now:-no branch}; nothing was copied"
  fi
  git -C "$dst" diff --staged --name-only --no-renames -z > "$work/files"
  declare -A part_of_sync=()
  for path in "${copy[@]}" "${delete[@]}"; do part_of_sync["$path"]=1; done
  while IFS= read -r -d '' path; do
    [[ -n "${part_of_sync["$path"]-}" || "${src_now["$path"]:-gone}" == "${dst_now["$path"]:-gone}" ]] || echo "Note: $path was staged in $dst_name before; the next commit takes it along"
  done < "$work/files"
  mkdir -p "$work/replaced"
  # Deleted files are moved away first, so that a text that somebody saves in this moment is found below
  for path in "${delete[@]}"; do
    if [[ "$path" == AGENTS.md ]] && grep -q '^<!-- LOVABLE:BEGIN -->' "$dst/AGENTS.md"; then
      cp "$dst/AGENTS.md" "$work/replaced/AGENTS.md"
      sed -n "${block}p" "$work/replaced/AGENTS.md" > "$dst/AGENTS.md"
      continue
    fi
    part="$path"
    [[ "$path" != */* ]] || mkdir -p "$work/replaced/${path%/*}"
    mv -- "$dst/$path" "$work/replaced/$path"
    while [[ "$part" == */* ]]; do part="${part%/*}"; rmdir -- "$dst/$part" 2> /dev/null || break; done # git knows no empty folders
  done
  files=()
  for path in "${copy[@]}"; do
    if [[ "$path" == AGENTS.md ]]; then
      incoming AGENTS.md > "$work/AGENTS.md"
      if [[ -f "$dst/AGENTS.md" ]]; then cp "$dst/AGENTS.md" "$work/replaced/AGENTS.md"; fi
      cat "$work/AGENTS.md" > "$dst/AGENTS.md"
      if [[ "${src_now[AGENTS.md]}" == 100755:* ]]; then chmod +x "$dst/AGENTS.md"; else chmod -x "$dst/AGENTS.md"; fi
    else
      files+=("./$path") # "./": rsync reads a name that starts with "#" or ";" as a comment
    fi
  done
  if (( ${#files[@]} )); then
    printf '%s\0' "${files[@]}" | rsync -lE --ignore-times --backup --backup-dir="$work/replaced" --from0 --files-from=- "$src/" "$dst/"
  fi
  for path in "${delete[@]}" "${copy[@]}"; do
    now="$(on_disk "$dst" "$path")"
    [[ "$now" == "${src_now["$path"]:-gone}" ]] || die "$path was not copied or deleted correctly; look at git -C $dst status"
    planned="${dst_now["$path"]:-gone}"
    now="$(replaced "$path")"
    if [[ "$now" != "${planned#*:}" ]]; then
      saved="$store/saved.$(date +%Y%m%d-%H%M%S)"
      mv "$work/replaced" "$saved"
      die "$path was changed in $dst_name while the engine ran; the text that was there is in $saved"
    fi
  done
  if (( ${#copy[@]} + ${#delete[@]} )); then
    # Exactly these files, so that a commit takes along nothing else that lies there
    : > "$work/files"; : > "$work/gone"
    if (( ${#copy[@]} )); then printf '%s\0' "${copy[@]}" > "$work/files"; fi
    for path in "${delete[@]}"; do
      if [[ -f "$dst/$path" ]]; then printf '%s\0' "$path" >> "$work/files"; else printf '%s\0' "$path" >> "$work/gone"; fi # AGENTS.md with its block
    done
    { [[ ! -s "$work/gone" ]] || patiently "$work/gone" -C "$dst" update-index --force-remove -z --stdin; } &&
      { [[ ! -s "$work/files" ]] || patiently /dev/null -C "$dst" --literal-pathspecs add -f --pathspec-from-file="$work/files" --pathspec-file-nul; } ||
      die "the files above are copied or deleted, but not staged, because another git program holds the index of $dst_name; stage them yourself with git add -f, and git rm --cached for the deleted ones"
    if [[ "$direction" == from ]] && (( ${#take[@]} )); then
      for path in "${!take[@]}"; do used["$path"]="${src_now["$path"]:-gone}"; done
      remember used used
    fi
    echo "${#copy[@]} copied and ${#delete[@]} deleted, compared and staged. Look at git -C $dst diff --staged, then commit without -a."
    if [[ " ${copy[*]} " == *" bun.lock "* ]]; then echo "Dependencies changed: run bun install there."; fi
    if (( ${#delete[@]} && ${#by_hand[@]} )); then echo "Run it again: what stood in the way of another file may be deleted now."; fi
  fi
fi

# quoted <text>: ready to paste into a shell, and readable when it holds letters like ћ or č
quoted() {
  if [[ "$1" != *[!A-Za-z0-9_./:@%+,=-]* ]]; then printf '%s' "$1"
  elif [[ "$1" != *\'* ]]; then printf "'%s'" "$1"
  else printf '%q' "$1"; fi
}

if (( ${#conflicts[@]} )); then
  {
    echo
    if [[ "$direction" == from ]]; then echo "Conflicts are not touched. Settle each one in Lovable: --merge or --take FILE, or leave it, then --decided FILE."
    else echo "Conflicts are not touched. Settle them in Lovable first, from production; then --take FILE where it is still listed."; fi
    for path in "${conflicts[@]}"; do
      echo "  $path: ${why["$path"]}"
      if [[ "${why["$path"]}" == "changed in both" ]]; then
        echo "    compare           git diff --no-index $(quoted "$dst/$path") $(quoted "$src/$path")"
        base="$(merge_base "$path")"
        if [[ -n "$base" ]]; then echo "    last common       git -C $(quoted "$lovable") show $(quoted "$base:$path")"
        else echo "    last common       not certain; read git log -p of this file in both repos"; fi
      fi
    done
  } >&2
  unresolved=1
fi
if (( unresolved )); then open=1; exit 1; fi
