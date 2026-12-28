"""What travels between the two sides, and how a set of changes is put onto another state.

Both repositories keep their own history. Files are carried in commits that belong to no branch and have no parents of
either side, and git's own three-way merge applies the difference between two of them.
"""
import difflib
import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import BridgeError
from .git import Git
from .projects import SECRETS

CARRY = "refs/lovable-git-bridge/carry"


def _text(data):
    return data.decode("utf-8", "surrogateescape")


def _bytes(text):
    return text.encode("utf-8", "surrogateescape")


def _lines(data):
    """As git counts them: only a line feed ends a line."""
    return re.findall(rb"[^\n]*\n|[^\n]+", data)


def _core(marker):
    """<!-- LOVABLE:BEGIN --> without its comment signs, to find other spellings of it."""
    return re.sub(r"^\W+|\W+$", "", marker)


class Files:
    def __init__(self, project):
        self.project = project
        self.scratch = project.work / "scratch"
        self.scratch.mkdir(exist_ok=True)
        self._cache = {}

    # --- the rules

    def matching(self, rules, paths):
        """The paths that a list of .gitignore rules names. git does the matching, in a repository that knows only this list."""
        paths = list(paths)
        if not paths:
            return set()
        folder = self.scratch / f"rules-{hashlib.sha256(rules.encode()).hexdigest()[:16]}"
        if not (folder / ".git").exists():
            fresh = Path(tempfile.mkdtemp(dir=self.scratch))
            Git(fresh)("init", "-q")
            (fresh / ".git/info").mkdir(exist_ok=True)
            (fresh / ".git/info/exclude").write_text(rules, encoding="utf-8")
            try:
                fresh.rename(folder)
            except OSError:  # another run was faster
                shutil.rmtree(fresh)
        out = Git(folder)("-c", "core.excludesFile=/dev/null", "check-ignore", "--no-index", "-z", "--stdin", input="\0".join(paths) + "\0", ok=(0, 1))
        return set(out.split("\0")) - {""}

    def stays(self, paths):
        """The paths that never travel. Every list of rules counts: the one of this machine, and the one in the record."""
        paths, found = list(paths), set()
        for rules in self.project.rules():
            if self.matching(rules, [".env", ".lovable/x", "src/app.ts"]) != {".env", ".lovable/x"}:
                raise BridgeError("the rules for what never travels do not work: they must name .env and .lovable/, and not everything")
            found |= self.matching(rules, paths)
        return found

    def secrets(self, paths):
        return self.matching(SECRETS, paths)

    def ask_first(self, paths):
        return self.matching("\n".join(self.project["ask_first"]) + "\n", paths) if self.project["ask_first"] else set()

    # --- the part of a file that stays in Lovable

    def without_block(self, path, data, side):
        """The text of a file without the block that belongs to Lovable, and without the empty lines that set it apart."""
        if path not in self.project.blocks:
            return data
        begin, end = self.project.blocks[path]
        rest, inside, found, gap = [], False, False, False
        for line in _text(data).splitlines(keepends=True):
            mark = line.rstrip()
            if mark == begin:
                if inside:
                    raise BridgeError(f"{path} in {side}: {begin} twice without {end}")
                inside = found = True
            elif mark == end:
                if not inside:
                    raise BridgeError(f"{path} in {side}: {end} without {begin}")
                inside, gap = False, True
            elif not inside and (mark or not gap):
                rest.append(line)
                gap = False
        while gap and rest and not rest[-1].strip():  # the block was the last thing in the file
            rest.pop()
        text = "".join(rest)
        if inside or re.search(f"{re.escape(_core(begin))}|{re.escape(_core(end))}", text, re.I):
            raise BridgeError(f"{path} in {side}: the block that belongs to Lovable does not look as expected. It could be lost or get into production, so nothing is done")
        if found and side == "production":
            raise BridgeError(f"{path} in production holds a block that belongs only into Lovable; remove it there first")
        return _bytes(text)

    def shared(self, side, commit):
        """path -> (mode, blob) of everything in a commit that travels, without Lovable's own blocks."""
        key = (side, commit)
        if key not in self._cache:
            git, _ = self.project.side(side)
            entries = git.entries(commit)
            for path in self.stays(entries):
                del entries[path]
            for path in self.project.blocks:
                if path in entries:
                    mode, blob = entries[path]
                    if mode == "120000":
                        raise BridgeError(f"{path} in {side} is a link; its Lovable block cannot be kept apart")
                    whole = git.blob(blob)
                    rest = self.without_block(path, whole, side)
                    if rest or not whole:
                        entries[path] = (mode, git.write_blob(rest))
                    else:
                        del entries[path]  # it holds nothing but the block
            self._cache[key] = entries
        return dict(self._cache[key])

    def refilter(self, entries):
        """An older set of files under the rules of today: a file that no longer travels must not look deleted."""
        out = self.stays(entries)
        return {path: entry for path, entry in entries.items() if path not in out}

    # --- between the repositories

    def carry(self, source, target, entries):
        """Makes the files known to the other repository, without any history. Nothing is left behind but the files."""
        if source.folder().resolve() == target.folder().resolve():
            return
        commit = source.bare_commit(source.write_tree(entries, self.scratch))
        ref = f"{CARRY}/{self.project.name}/{commit}"
        source("update-ref", ref, commit)
        try:
            target("fetch", "-q", "--no-tags", "--no-write-fetch-head", str(source.path.resolve()), f"+{ref}:{ref}")
            target("update-ref", "-d", ref)
        finally:
            source("update-ref", "-d", ref)

    def tidy(self):
        """Removes what an interrupted command left behind while it carried files."""
        for side in ("lovable", "production"):
            git, _ = self.project.side(side)
            for ref in git("for-each-ref", "--format=%(refname)", f"{CARRY}/{self.project.name}").split():
                git("update-ref", "-d", ref)

    def put_on(self, worktree, old, new):
        """Applies the difference between two sets of files to a worktree, as git cherry-pick does. Returns the files in conflict."""
        if old == new:
            return []
        before = worktree.bare_commit(worktree.write_tree(old, self.scratch))
        after = worktree.bare_commit(worktree.write_tree(new, self.scratch), before)
        result = worktree.run(*_plain_drivers(worktree), "cherry-pick", "--no-commit", after)
        conflicts = worktree.unmerged()
        if result.returncode and not conflicts:
            raise BridgeError(f"git could not apply the changes in {worktree.path}: {(result.stderr or result.stdout).strip()}")
        return conflicts

    def combine(self, git, onto, old, new):
        """onto + (old → new), as git merges it with renames, but without a worktree: the files, and the paths where both changed
        the same places. These places stay as they are in `onto`."""
        if old == new or onto == new:
            return dict(onto), set()
        git = Git(git.folder())  # away from the files that the developer has open, and from their .gitattributes
        before = git.bare_commit(git.write_tree(old, self.scratch))
        ours, theirs = (git.bare_commit(git.write_tree(files, self.scratch), before) for files in (onto, new))
        result = git.run("merge-tree", "--write-tree", "-z", "--no-messages", ours, theirs)
        if result.returncode not in (0, 1):
            raise BridgeError(f"git could not merge two states: {(result.stderr or result.stdout).strip()[:300]}")
        tree, *listed = [part for part in result.stdout.split("\0") if part]
        files, stages = git.entries(tree), {}
        for item in listed:
            meta, path = item.split("\t", 1)
            mode, blob, stage = meta.split()
            stages.setdefault(path, {})[stage] = (mode, blob)
        for path in [path for path in files if path not in onto and path not in new]:
            del files[path]  # names that git makes up when a file and a folder meet
        for path, versions in stages.items():
            mine, other = versions.get("2"), versions.get("3")
            if mine and other and self._is_text(git, mine) and self._is_text(git, other):
                files[path] = (mine[0], self._merged_text(git, mine, versions.get("1"), other))
                continue
            files.pop(path, None)
            if path in onto:
                files[path] = onto[path]
            elif mine:  # `new` gave it this name; under its older name it stays
                files.update({name: entry for name, entry in onto.items() if entry == mine and name not in files})
        return files, set(stages)

    @staticmethod
    def _is_text(git, entry):
        return entry[0].startswith("100") and b"\0" not in git.blob(entry[1])[:8000]

    def _merged_text(self, git, mine, before, other):
        with tempfile.TemporaryDirectory(dir=self.scratch) as folder:
            for name, entry in (("mine", mine), ("before", before), ("other", other)):
                (Path(folder) / name).write_bytes(git.blob(entry[1]) if entry else b"")
            return git.write_blob(subprocess.run(["git", "merge-file", "-p", "--ours", "mine", "before", "other"], cwd=folder, capture_output=True).stdout)

    # --- what was really in a request

    def as_sent(self, git, base, whole, sent):
        """`whole` is `base` with a feature. Takes out again what is not in `sent`, the branch as it was submitted.

        What a person left out of a request was never in production. So production cannot have removed it, and it stays in Lovable.
        Lines that were rewritten for production count as sent: production's version of them goes back to Lovable."""
        result, older = dict(whole), git.renames(base, whole, self.scratch)
        newer = {old: new for new, old in git.renames(whole, sent, self.scratch).items()}
        for path, entry in whole.items():
            source = path if path in base else older.get(path)
            before = base.get(source) if source else None
            there = sent.get(path) or sent.get(newer.get(path, ""))
            if there == entry or entry == before and source == path:
                continue
            if there is None:
                if path in base:
                    continue  # the branch deleted a file that the feature only changed: a decision, and it goes back to Lovable
                del result[path]
                if source and source in sent:
                    result[source] = base[source]  # moved in Lovable, and not in the request
            elif self._is_text(git, entry) and self._is_text(git, there) and (before is None or self._is_text(git, before)):
                text = self._lines_as_sent(git, before, entry, there)
                if text or before:
                    result[path] = (entry[0] if there[0] == entry[0] or not before else before[0], git.write_blob(text))
                else:
                    del result[path]
            elif there == before:
                result[path] = before
        for path in set(base) - set(whole):
            if path in sent:
                result[path] = base[path]  # deleted in Lovable, and not in the request
        return result

    def _lines_as_sent(self, git, before, whole, there):
        """One file of that. Decided for each place that the feature changed: sent, left out, or some of its lines."""
        old, new, sent = (_lines(git.blob(entry[1])) if entry else [] for entry in (before, whole, there))
        in_sent, still = set(range(len(new))), set(range(len(old)))
        for a, b, c, d in git.hunks(whole[1], there[1]):
            in_sent -= set(range(a, b)) - _rewritten(new, range(a, b), sent[c:d])
        for a, b, _, _ in git.hunks(before[1], there[1]) if before else ():
            still -= set(range(a, b))
        result, position = [], 0
        for a, b, c, d in git.hunks(before[1], whole[1]) if before else [(0, 0, 0, len(new))]:
            result += old[position:a]
            position = b
            telling = [j for j in range(c, d) if _tells(new[j])] or list(range(c, d))
            came = {j for j in telling if j in in_sent}
            kept = [i for i in range(a, b) if i in still and _tells(old[i])]
            if not came and (telling or kept):
                result += old[a:b]  # nothing of this place was sent
                continue
            result += [old[i] for i in kept]
            take = len(came) == len(telling)
            for j in range(c, d):  # a bracket or an empty line goes with the line before it
                take = j in came if j in telling else take
                result += [new[j]] if take else []
        return b"".join(result + old[position:])

    # --- what must not reach production

    def private_words(self, git, olds, new):
        """Lines that a change adds and that match one of the project's private patterns, also in names of files. The marks of
        Lovable's own blocks are always private, whatever the file is called."""
        marks = [re.escape(_core(mark)) for block in self.project.blocks.values() for mark in block]
        return self.lines_with(["lovable-git-bridge", *self.project.private, *marks], git, olds, new)

    def lines_with(self, patterns, git, olds, new):
        """Of the files in `new`, the lines that match a pattern and are in none of the older states."""
        patterns = [re.compile(pattern, re.I) for pattern in patterns]
        found = []
        for path, entry in sorted(new.items()):
            if any(old.get(path) == entry for old in olds):
                continue
            if any(pattern.search(path) for pattern in patterns) and not any(path in old for old in olds):
                found.append(f"{path}: the name of the file")
            before = {line for old in olds if path in old for line in _text(git.blob(old[path][1])).splitlines()}
            for number, line in enumerate(_text(git.blob(entry[1])).splitlines(), 1):
                if line not in before and any(pattern.search(line) for pattern in patterns):
                    found.append(f"{path}:{number}: {line.strip()[:160]}")
        return found


def _tells(line):
    """A bracket or an empty line is everywhere, so it says nothing about where a text came from."""
    return re.search(rb"\w\w", line) is not None


def _rewritten(lines, places, instead):
    """Those of the lines that have a similar one among `instead`. Each of these stands for one line only."""
    if len(places) * len(instead) > 20000:
        return set()  # then the bridge asks
    text = {j: _text(lines[j]).strip() for j in places if _tells(lines[j])}
    other = [_text(line).strip() for line in instead]
    pairs = sorted(((difflib.SequenceMatcher(None, line, other[k]).ratio(), j, k) for j, line in text.items() for k in range(len(other))), reverse=True)
    found, used = set(), set()
    for likeness, j, k in pairs:
        if likeness < 0.6:
            break
        if j not in found and k not in used:
            found.add(j)
            used.add(k)
    return found


def _plain_drivers(git):
    """A repository can have its own ways to merge a file, such as "always keep ours". An import would then drop what production
    changed, without a word. So every such driver merges as git does."""
    named = git.try_line("config", "--name-only", "--get-regexp", r"^merge\..*\.driver$").splitlines()
    return [part for name in named for part in ("-c", f"{name}=git merge-file --marker-size=%L %A %O %B")]


def differences(old, new):
    """(added, changed, deleted) between two sets of files."""
    return sorted(set(new) - set(old)), sorted(path for path in new if path in old and new[path] != old[path]), sorted(set(old) - set(new))
