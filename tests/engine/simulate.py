#!/usr/bin/env python3
"""Plays the whole procedure of the engine (engine/PROCEDURE.md) with random work on both sides.

  python3 tests/engine/simulate.py                in memory, then with real repositories
  python3 tests/engine/simulate.py --memory 5000  only in memory, 5000 worlds
  python3 tests/engine/simulate.py --real 24      only real Git repositories and the real script
  python3 tests/engine/simulate.py --rule old     in memory with the first rule of the engine;
                                                  this must report lost work, or the test is blind

One world is a Lovable repository and a main repository that live through a few rounds: people edit,
undo, delete, restore and create files on both sides, a round of the procedure brings them together, and
while the merge request is open main moves, reviewers commit and Lovable keeps working, in any order.
Some requests are squashed. After every step the result is compared with a true three-way merge that
knows the real last common state. Reported are: work that was lost or came back, a question where the
procedure promises none, and two sides that are not equal at the end of a round. A world with real
repositories is also played in memory, and the scripts must give the same answer at every step. Only
a temporary folder is written.
"""
import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN / "lib"))
sys.dont_write_bytecode = True
from bridge.projects import NEVER  # noqa: E402

SLOTS = 5  # independent places in a file; two sides that change different ones can be merged
NAMES = ["a.txt", "b.txt", "src/c.txt", "docs/ћ č.md"]


class Problem(Exception):
    pass


# --- What is right: a merge that knows the true last common state ----------------------------------


def merge3(base, ours, theirs, pick):
    """`pick` stands for the person who is asked when both changed the same thing."""
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    if None in (base, ours, theirs):
        return pick(ours, theirs)
    return tuple(o if o == t or t == b else t if o == b else pick(o, t) for b, o, t in zip(base, ours, theirs))


def acceptable(base, ours, theirs, got):
    if ours == theirs or theirs == base:
        return got == ours
    if ours == base:
        return got == theirs
    if None in (base, ours, theirs):
        return got in (ours, theirs)
    return got is not None and all(g in ((o,) if o == t or t == b else (t,) if o == b else (o, t)) for b, o, t, g in zip(base, ours, theirs, got))


# --- The rule of the scripts, in memory. Histories are newest first; None is "gone" ------------------


def only_other_moved(version, own, other):
    if version not in other:
        return False
    return not any(newer in own for newer in other[: other.index(version)])


def decide(s, d, s_old, d_old, rule="new"):
    if s == d:
        return "same"
    if rule == "old":
        d_known, s_known = d in s_old, s in d_old
        if d is None:
            return "keep" if s_known else "add"
        if s is None:
            return "removed" if d_known else "keep"
        return "update" if d_known else "keep" if s_known else "changed in both"
    if d is None and not d_old:
        return "add"
    if s is None and not s_old:
        return "keep"
    if only_other_moved(d, d_old, s_old):
        return "removed" if s is None else "add" if d is None else "update"
    if only_other_moved(s, s_old, d_old):
        return "keep"
    if d in s_old or s in d_old:
        return "went back"
    return "deleted and changed" if None in (s, d) else "changed in both"


def certain_base(s_old, d_old):
    """The last version both had: both histories name the same one, and neither side deleted the file after it."""
    base = next((v for v in d_old if v in s_old), None)
    if base is None or base != next((v for v in s_old if v in d_old), None):
        return None
    return None if None in s_old[: s_old.index(base)] or None in d_old[: d_old.index(base)] else base


def since(history, base):
    return history[: history.index(base)] if base in history else history


# --- Two kinds of repository with the same methods -------------------------------------------------


class MemoryRepo:
    """Commits with their parents, a folder with changes that are not committed, and the history as
    `git log --topo-order -m` shows it."""

    def __init__(self):
        self.commits, self.branches, self.current = [], {}, "main"  # a commit: (parents, {path: content})
        self.folder, self.merging = {}, None

    def add(self, parents, tree):
        self.commits.append((parents, tree))
        return len(self.commits) - 1

    def tree(self, branch=None):
        tip = self.branches.get(branch or self.current)
        return {} if tip is None else self.commits[tip][1]

    def read(self, path, branch=None):
        return self.folder[path] if branch is None and path in self.folder else self.tree(branch).get(path)

    def write(self, path, content):
        self.folder[path] = content

    def paths(self):
        return {path for path in NAMES if self.read(path) is not None}

    def snapshot(self, branch=None):
        return {path: self.read(path, branch) for path in NAMES}

    def commit(self, _message=""):
        tip = self.branches.get(self.current)
        parents = ([] if tip is None else [tip]) + ([] if self.merging is None else [self.merging])
        self.branches[self.current] = self.add(parents, {**self.tree(), **self.folder})
        self.folder, self.merging = {}, None

    finish_commit = commit

    def ancestors(self, tip):
        found, todo = set(), [tip]
        while todo:
            commit = todo.pop()
            if commit not in found:
                found.add(commit)
                todo += self.commits[commit][0]
        return found

    def order(self, tip):
        """Children before parents, one line of history after the other, the merged branch first: like Git."""
        children = dict.fromkeys(self.ancestors(tip), 0)
        for commit in children:
            for parent in self.commits[commit][0]:
                children[parent] += 1
        stack, result = [tip], []
        while stack:
            commit = stack.pop()
            result.append(commit)
            for parent in self.commits[commit][0]:
                children[parent] -= 1
                if not children[parent]:
                    stack.append(parent)
        return result

    def history(self, path, squashed=None):
        tip = self.branches[self.current]
        if squashed:
            tip = self.add([tip, self.branches[squashed]], self.tree())
        states = []
        for commit in self.order(tip):
            parents, tree = self.commits[commit]
            now = tree.get(path)
            states += [now for before in ([self.commits[parent][1].get(path) for parent in parents] or [None]) if before != now]
        return states

    def branch(self, name):
        self.branches[name] = self.branches[self.current]
        self.current = name

    def mark(self, name):
        self.branches[name] = self.branches[self.current]

    def switch(self, name):
        self.current = name

    def contains(self, name):
        return self.branches[name] in self.ancestors(self.branches[self.current])

    def merge(self, name, resolve, commit=True):
        """Merges a branch; `resolve(path, base, ours, theirs)` answers what both sides changed."""
        if self.contains(name):
            return
        ours_tip, theirs_tip = self.branches[self.current], self.branches[name]
        base = self.commits[max(self.ancestors(ours_tip) & self.ancestors(theirs_tip))][1]  # the flow has no crossed merges
        for path in NAMES:
            sides = base.get(path), self.read(path), self.read(path, name)
            merged = merge3(*sides, lambda *_: Problem)
            self.write(path, resolve(path, *sides) if merged is Problem or (merged and Problem in merged) else merged)
        self.merging = theirs_tip
        if commit:
            self.commit()

    def squash(self, name):
        self.folder = dict(self.tree(name))
        self.commit()

    def settle(self, seen):
        """--decided: one commit with two parents, the second holds the other side's version of the files."""
        tip = self.branches[self.current]
        beside = self.add([tip], {**self.tree(), **seen})
        mine = {path: self.folder.pop(path) for path in seen if path in self.folder}
        self.branches[self.current] = self.add([tip, beside], {**self.tree(), **mine})


class RealRepo:
    clock = random.Random(1)  # commits get dates in no order at all, as if every machine had a wrong clock

    def __init__(self, folder):
        self.folder, self.current = Path(folder), "main"
        self.folder.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        (self.folder / "keep.md").write_text("The scripts stop when a repository has no files at all.\n")

    @staticmethod
    def environment():
        date = f"{1_700_000_000 + RealRepo.clock.randrange(10_000_000)} +0000"
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        env.update({f"GIT_{who}_{what}": "simulation@example.invalid" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")})
        return env

    def git(self, *args, ok=(0,)):
        run = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self.folder, env=self.environment(), capture_output=True, text=True)
        if run.returncode not in ok:
            raise Problem(f"git {' '.join(args)}: {run.stdout}{run.stderr}")
        return run.stdout

    @staticmethod
    def encode(path, content):
        """Every file has text of its own; two that look alike would be taken for a rename by git merge."""
        own = [f"{path} line {number}\n" for number in range(5 * (SLOTS + 1))]
        return "".join("".join(own[5 * i : 5 * i + 5]) + f"slot {i}: {value}\n" for i, value in enumerate(content)) + "".join(own[-5:])

    @staticmethod
    def decode(text):
        return tuple(int(value) for value in re.findall(r"^slot \d+: (-?\d+)$", text, re.M))

    def paths(self):
        return {name for name in NAMES if self.read(name) is not None}

    def read(self, path, branch=None):
        if branch:
            run = subprocess.run(["git", "show", f"{branch}:{path}"], cwd=self.folder, capture_output=True, text=True)
            return self.decode(run.stdout) if run.returncode == 0 else None
        file = self.folder / path
        return self.decode(file.read_text()) if file.exists() else None

    def write(self, path, content):
        file = self.folder / path
        if content is None:
            file.unlink(missing_ok=True)
        elif self.read(path) != content:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(self.encode(path, content))

    def snapshot(self, branch=None):
        return {path: self.read(path, branch) for path in NAMES}

    def commit(self, message="work"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def finish_commit(self, message="sync"):
        """Commits what is staged, and nothing may be left over: the scripts stage exactly what they copy."""
        self.git("commit", "-q", "--allow-empty", "-m", message)
        left = self.git("status", "--porcelain", "--untracked-files=all")
        if left:
            raise Problem(f"not staged by the scripts: {left}")

    def history(self, path, squashed=None):
        commits = self.git("log", "--topo-order", "--format=%H", "--full-history", "HEAD", *([f"origin/{squashed}"] if squashed else []), "--", path).split()
        return [self.read(path, commit) for commit in commits]

    def branch(self, name):
        self.git("switch", "-q", "-C", name)
        self.current = name

    def mark(self, name):
        """What was pushed: the state of the branch as origin has it."""
        self.git("update-ref", f"refs/remotes/origin/{name}", "HEAD")

    def switch(self, name):
        self.git("switch", "-q", name)
        self.current = name

    def merge(self, name, resolve, commit=True):
        base_commit = self.git("merge-base", "HEAD", name).strip()
        ours = self.snapshot()
        self.git("merge", "-q", "--no-ff", "--no-commit", name, ok=(0, 1))
        for path in {line.split("\t", 1)[1] for line in self.git("ls-files", "--unmerged", "-z").split("\0") if line}:
            content = resolve(path, self.read(path, base_commit), ours.get(path), self.read(path, name))
            (self.folder / path).unlink(missing_ok=True)
            self.write(path, content)
            self.git("add", "-A", "--", path)
        if commit:
            self.git("commit", "-q", "--allow-empty", "-m", f"Merge {name}")

    def squash(self, name):
        self.git("merge", "-q", "--squash", name)
        self.git("commit", "-q", "--allow-empty", "-m", f"Squashed {name}")


# --- Two kinds of world ----------------------------------------------------------------------------


class MemoryWorld:
    def __init__(self, rule):
        self.lovable, self.main, self.rule = MemoryRepo(), MemoryRepo(), rule

    def sync(self, direction, take=(), squashed=None):
        source, target = (self.lovable, self.main) if direction == "to" else (self.main, self.lovable)
        copied, removed, conflicts, kept = [], [], {}, []
        for path in sorted(source.paths() | target.paths()):
            s, d = source.read(path), target.read(path)
            s_old, d_old = source.history(path, squashed), target.history(path)
            action = decide(s, d, s_old, d_old, self.rule)
            if action in ("add", "update") or path in take:
                target.write(path, s)
                copied.append(path)
            elif action == "removed":
                removed.append(path)
            elif action == "keep":
                kept.append(path)
            elif action != "same":
                conflicts[path] = (action, certain_base(s_old, d_old) if action == "changed in both" else None)
        return copied, removed, conflicts, kept

    def merge(self, path, base):
        """--merge: the merged text in Lovable, or None when places are left to decide."""
        places = []
        merged = merge3(base, self.lovable.read(path), self.main.read(path), lambda *sides: places.append(sides))
        return None if places else merged

    def decided(self, paths):
        self.lovable.settle({path: self.main.read(path) for path in paths})

    def ready(self):
        pass


class RealWorld:
    def __init__(self, folder):
        self.lovable, self.main = RealRepo(folder / "lovable"), RealRepo(folder / "main")
        self.rules = folder / "rules"
        self.rules.write_text(NEVER)

    def run(self, direction, *options, ok=(0, 1)):
        env = {**RealRepo.environment(), "BRIDGE_LOVABLE": str(self.lovable.folder), "BRIDGE_PRODUCTION": str(self.main.folder), "BRIDGE_RULES": str(self.rules)}
        run = subprocess.run(["bash", str(PLUGIN / "engine/sync.sh"), direction, *options], env=env, capture_output=True, text=True)
        if run.returncode not in ok:
            raise Problem(f"the script failed with {options}:\n{run.stdout}{run.stderr}")
        return run

    def sync(self, direction, take=(), squashed=None):
        run = self.run(direction, *(part for path in take for part in ("--take", path)), *(["--squashed", squashed] if squashed else []))
        if squashed and "is compared as if it had been merged" not in run.stdout:
            raise Problem(f"--squashed was ignored:\n{run.stdout}")
        copied = [path for pair in re.findall(r"^  (?:add|update) +(.+)$|^  take +(.+) \([^()]*\)$", run.stdout, re.M) for path in pair if path]
        kept = re.findall(r"^  keep +(.+) \([^()]*\)$", run.stdout, re.M)
        removed = re.findall(r"^  removed +(.+) \(deleted in [^)]*\)$", run.stdout, re.M)
        conflicts = {}
        for path, why in re.findall(r"^  CONFLICT  (.+) \(([^()]*)\)$", run.stdout, re.M):
            action = "went back" if why.startswith("one side") else "deleted and changed" if why.startswith("deleted") else why
            commit = re.search(rf"^  {re.escape(path)}: changed in both\n.*\n    last common +git -C .+ show '?([0-9a-f]+):", run.stderr, re.M)
            conflicts[path] = (action, self.lovable.read(path, commit[1]) if commit else None)
        return copied, removed, conflicts, kept

    def merge(self, path, _base):
        clean = self.run("from", "--merge", path, ok=(0, 1)).stdout
        if f"  merge     {path} (nothing left to decide" in clean:
            return self.lovable.read(path)
        if f"  merge     {path} (" not in clean:
            raise Problem(f"--merge did nothing for {path}:\n{clean}")
        return None

    def decided(self, paths):
        self.run("from", *(part for path in paths for part in ("--decided", path)), ok=(0,))
        left = self.lovable.git("status", "--porcelain", "--untracked-files=all")
        if left:
            raise Problem(f"--decided left something behind: {left}")

    def ready(self):
        self.main.git("update-ref", "refs/remotes/origin/main", "main")
        self.run("to", "--ready", ok=(0,))


# --- The workflow, as the skill describes it ---------------------------------------------------------


class Rounds:
    def __init__(self, world, rng):
        self.w, self.rng, self.value, self.answers = world, rng, 0, []
        self.count = {"rounds": 0, "merged alone": 0, "asked": 0}
        self.decided = set()  # the files in conflict that a person or a merge settled in Lovable
        self.seen = {}  # (repository, branch) -> path -> every content a person on that branch can go back to

    def sync(self, direction, take=(), squashed=None):
        copied, removed, conflicts, kept = self.w.sync(direction, take, squashed)
        self.answers.append((direction, sorted(take), sorted(copied), sorted(removed), sorted(conflicts.items()), sorted(kept)))
        return copied, removed, conflicts, kept

    def pick(self, ours, theirs):
        """A person decides. The answer depends on the question only, so it is the same in memory and for real."""
        self.count["asked"] += 1
        return random.Random(repr((ours, theirs))).choice((ours, theirs))

    def new(self):
        self.value += 1
        return self.value

    # Random work

    def work(self, repo, times):
        on_main = self.seen.setdefault((repo, "main"), {path: set() for path in NAMES})
        seen = on_main if repo.current == "main" else self.seen.setdefault((repo, repo.current), {path: set() for path in NAMES})
        for _ in range(times):
            for path in NAMES:
                seen[path].add(repo.read(path))
            path = self.rng.choice(NAMES)
            now = repo.read(path)
            past = sorted((seen[path] | on_main[path]) - {now}, key=repr)
            kind = self.rng.random()
            if now is None:
                content = self.rng.choice(past) if past and kind < 0.4 else tuple(self.new() for _ in range(SLOTS))
            elif kind < 0.12:
                content = None
            elif kind < 0.35 and past:
                content = self.rng.choice(past)  # back to an older version, or to "deleted"
            else:
                slot = self.rng.randrange(SLOTS)
                content = (*now[:slot], self.new(), *now[slot + 1 :])
            repo.write(path, content)
            repo.commit("work")

    # Steps of the procedure

    def bring_in(self, base, squashed=None):
        """From the main repo into Lovable, until every difference is decided. `base`: the true last common state."""
        lovable, main = self.w.lovable, self.w.main
        ours, theirs = lovable.snapshot(), main.snapshot()
        past = {path: (lovable.history(path), main.history(path, squashed)) for path in NAMES}
        copied, removed, conflicts, _ = self.sync("from", squashed=squashed)
        if copied:
            lovable.finish_commit("Bring in")
        settle, gone = [], []
        for path in removed:  # the developer is asked, and says no when somebody else still wants the file
            wanted = merge3(base.get(path), ours[path], None, self.pick) is not None
            (settle if wanted else gone).append(path)
        if gone:
            for path in gone:
                lovable.write(path, None)
            lovable.commit("Remove what the main repo removed")
        for path, (reason, found) in conflicts.items():
            b, o, t = base.get(path), ours.get(path), theirs.get(path)
            if reason == "changed in both" and found is not None:
                self.count["merged alone"] += 1
                if found != b and not all(found in since(history, b) for history in past[path]):
                    raise Problem(f"wrong common version for {path}: {found}, and it is {b}")
                expected = merge3(found, o, t, self.pick)
                if not squashed:
                    merged = self.w.merge(path, found)
                    if merged is not None and merged != expected:
                        raise Problem(f"--merge wrote {merged} into {path}, and right is {expected}")
                lovable.write(path, expected)
            else:
                self.count["asked"] += 1
                lovable.write(path, merge3(b, o, t, self.pick))
            settle.append(path)
        if settle:
            self.w.decided(sorted(settle))
        self.decided |= set(settle)
        self.check("bring in", base, ours, theirs, lovable.snapshot(), past)

    def send_out(self, moved=False):
        """To the main repo's feature branch. Whatever is still listed must have been decided before."""
        lovable, main = self.w.lovable, self.w.main
        _, removed, conflicts, kept = self.sync("to")
        left = {**{path: "newer or deleted in the main repo" for path in kept}, **{path: reason for path, (reason, _) in conflicts.items()}}
        for path, reason in left.items():
            if path in self.decided and reason == "went back":
                continue  # a decision that equals an older version is listed once more
            if not moved:
                raise Problem(f"unexpected on the way to the main repo: {path} ({reason})")
            self.count["asked"] += 1  # several people went back to older versions; Lovable has everything by now
        if not moved or not main_is_merging(main):
            main.finish_commit("Feature")
        take = [path for path in left if lovable.read(path) is not None]
        gone = [*removed, *(path for path in left if lovable.read(path) is None)]
        if moved and (take or gone):
            main.finish_commit("Merge main")
        if take:
            self.sync("to", take=take)
            main.finish_commit("Decided")
        if gone:
            for path in gone:
                main.write(path, None)
            main.commit("Remove")
        if moved and not (take or gone) and main_is_merging(main):
            main.finish_commit("Merge main")
        rest = self.sync("to")
        if any(rest) or self.present(main.snapshot()) != self.present(lovable.snapshot()):
            raise Problem(f"after sending out the two sides differ: {rest}\n  Lovable {lovable.snapshot()}\n  main    {main.snapshot()}")
        self.w.ready()
        main.mark("sent")
        self.decided = set()

    @staticmethod
    def present(snapshot):
        return {path: content for path, content in snapshot.items() if content is not None}

    def check(self, step, base, ours, theirs, got, past=None):
        """Nothing lost, nothing back. A text that both sides had after the last sync, each on its own, is as good a base."""
        for path in NAMES:
            b, o, t, g = (side.get(path) for side in (base, ours, theirs, got))
            bases = {b}
            if past:
                lovable, main = (since(history, b) for history in past[path])
                bases |= {version for version in lovable if version in main}
            if not any(acceptable(common, o, t, g) for common in bases):
                raise Problem(f"{step}: work was lost or came back in {path}\n  common  {b}\n  Lovable {o}\n  main    {t}\n  result  {g}")

    def main_moved(self, main_base, sent):
        """Someone else's merge request went first. Reviewers may have committed on the branch before that."""
        main = self.w.main
        main.switch("main")
        self.work(main, self.rng.randint(1, 3))
        main.switch("feature")
        reviewed = main.snapshot()
        self.bring_in(sent)  # 1. what is new on the branch
        main.switch("main")
        self.bring_in(main_base)  # 2. what is new on main
        moved = main.snapshot()
        main.switch("feature")
        main.merge("main", lambda _path, _base, ours, _theirs: ours, commit=False)  # 3. for the moment the side of the branch
        self.send_out(moved=True)  # 4. Lovable holds the decided version of every file
        for path in NAMES:
            if reviewed[path] != sent.get(path) and moved[path] == main_base.get(path) and main.read(path) != reviewed[path]:
                raise Problem(f"a reviewer's commit was lost in {path}: {reviewed[path]} became {main.read(path)}")
        return moved

    def round(self, main_base):
        lovable, main = self.w.lovable, self.w.main
        self.count["rounds"] += 1
        self.work(lovable, self.rng.randint(0, 4))
        self.work(main, self.rng.randint(0, 3))
        before = lovable.snapshot()

        lovable.branch("feature")
        self.bring_in(main_base)
        main_base = main.snapshot()
        main.branch("feature")
        self.seen.pop((main, "feature"), None)  # nobody knows what stood on the branch of an earlier round
        self.send_out()
        sent = lovable.snapshot()
        for _ in range(self.rng.choice((0, 0, 1, 2, 3))):  # while the merge request is open
            if self.rng.random() < 0.5:
                self.work(main, self.rng.randint(1, 2))  # a reviewer commits on the branch
            else:
                main_base = self.main_moved(main_base, sent)
                sent = lovable.snapshot()

        reviewed = main.snapshot()
        main.switch("main")
        squashed = None
        if self.rng.random() < 0.3:
            main.squash("feature")  # against the advice of the procedure
            squashed = "sent"
        else:
            main.merge("feature", lambda path, *_: self.fail(f"the merge request has a conflict in {path}"))
        if self.present(main.snapshot()) != self.present(reviewed):
            raise Problem("the merged main is not what the merge request showed")

        lovable.switch("main")
        if self.rng.random() < 0.35:
            self.work(lovable, self.rng.randint(1, 3))  # Lovable kept working while the request was open
        kept_working = lovable.snapshot()
        lovable.merge("feature", lambda _path, b, o, t: merge3(b, o, t, self.pick))
        self.check("Lovable main takes the branch", before, kept_working, sent, lovable.snapshot())
        self.bring_in(sent, squashed)

        copied, removed, conflicts, _ = self.sync("from", squashed=squashed)
        if copied or any(path not in self.decided for path in [*removed, *conflicts]):
            raise Problem(f"a finished round still has work to bring in: {copied} {removed} {conflicts}")
        self.decided = set()
        return main.snapshot()

    def fail(self, text):
        raise Problem(text)


def main_is_merging(repo):
    return repo.merging is not None if isinstance(repo, MemoryRepo) else (repo.folder / ".git/MERGE_HEAD").exists()


def run_world(seed, real, rule="new", rounds=4):
    rng = random.Random(seed)
    folder = Path(tempfile.mkdtemp(prefix="bridge-simulation.")) if real else None
    play = None
    try:
        world = RealWorld(folder) if real else MemoryWorld(rule)
        start = {path: tuple(range(-SLOTS, 0)) for path in NAMES[:3]}
        for repo in (world.lovable, world.main):
            for path, content in start.items():
                repo.write(path, content)
            repo.commit("start")
        play, base = Rounds(world, rng), dict(start)
        for _ in range(rounds):
            base = play.round(base)
        if real:  # the same world in memory must have got the same answer at every step
            twin = run_world(seed, False, rounds=rounds)[2]
            for step, (here, there) in enumerate(zip(play.answers, twin)):
                if here != there:
                    raise Problem(f"step {step}: the scripts and the model disagree\n  scripts {here}\n  model   {there}")
            if len(twin) != len(play.answers):
                raise Problem("the scripts and the model took a different number of steps")
        return play.count, None, play.answers
    except Problem as problem:
        return play.count, f"world {seed}{' (real)' if real else ''}: {problem}", play.answers
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)


def play(name, seeds, real, rule="new", workers=1):
    total, problems = {"rounds": 0, "merged alone": 0, "asked": 0}, []
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            results = list(pool.map(run_world, seeds, [real] * len(seeds), [rule] * len(seeds), chunksize=1 if real else 200))
    else:
        results = [run_world(seed, real, rule) for seed in seeds]
    for count, problem, _ in results:
        total = {key: total[key] + count[key] for key in total}
        problems += [problem] if problem else []
    print(f"{name}: {len(seeds)} worlds, {total['rounds']} rounds, {total['merged alone']} files merged alone, {total['asked']} questions, {len(problems)} worlds with a problem")
    for problem in problems[:3]:
        print("  " + problem.replace("\n", "\n  "))
    return len(problems)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--memory", type=int)
    parser.add_argument("--real", type=int)
    parser.add_argument("--rule", choices=("new", "old"), default="new")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    both = args.memory is None and args.real is None
    memory, real = args.memory or (4000 if both else 0), args.real or (24 if both and args.rule == "new" else 0)
    workers = max(1, min(6, (os.cpu_count() or 2) - 2))
    failed = 0
    if memory:
        failed += play(f"in memory ({args.rule} rule)", range(args.seed, args.seed + memory), False, args.rule, workers)
    if real:
        failed += play("real repositories and scripts", range(args.seed, args.seed + real), True, workers=workers)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
