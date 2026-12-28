#!/usr/bin/env python3
"""Plays the life of a project with random work on both sides, through the real commands of the bridge.

  python3 tests/simulate.py                 in memory, then with real repositories
  python3 tests/simulate.py --memory 20000  only in memory
  python3 tests/simulate.py --real 24       only real repositories and the real commands
  python3 tests/simulate.py --broken NAME   with a mistake built in, see BROKEN; this must report a problem, or the test is blind

In every round people work on production and in Lovable at the same time. Production is brought in, a draft (or everything
on Lovable main) is delivered as a request, and while it is open reviewers commit on it, production moves, Lovable goes on
or corrects the feature, and production is brought in once more. Then it is merged, squashed or rejected, sometimes before a
correction arrived, and what production accepted goes back to Lovable. A rejected feature stays on Lovable main, never comes
along with "everything", and is delivered again later.

Every value that somebody writes is written only once. So at any time it is known which work must be there, and which must
not: a value may only disappear when somebody saw it and changed it, or when a person decided against it. The model in
memory is checked that way. In a world with real repositories, both main branches must equal the model after every step.
"""
import argparse
import json
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
SLOTS = 4  # independent places in a file
FILES = ["src/a.txt", "src/b.txt", "docs/ћ č.md", "d.txt"]
BROKEN = {
    "moving-base": "an import copies production instead of the difference",
    "no-delivered-base": "after a merge the starting point does not take over what was delivered",
    "whole-main": "a draft is taken for everything on Lovable main",
    "late-correction": "a correction that came too late counts as delivered",
    "rejected-too": "what was rejected comes along with everything",
}


class Problem(Exception):
    pass


def encode(path, content):
    """Every file has text of its own; two that look alike would be taken for a rename."""
    own = [f"{path} line {number}\n" for number in range(5 * (SLOTS + 1))]
    return "".join("".join(own[5 * i : 5 * i + 5]) + f"slot {i}: {value}\n" for i, value in enumerate(content)) + "".join(own[-5:])


def decode(text):
    return None if text is None else tuple(int(value) for value in re.findall(r"^slot \d+: (-?\d+)$", text, re.M))


class Model:
    """What must be the case. Files are tuples of values, None is a file that is not there."""

    def __init__(self, seed, broken=""):
        self.random, self.broken, self.value = random.Random(seed), broken, 0
        start = {path: tuple(range(-SLOTS * (number + 1), -SLOTS * number)) for number, path in enumerate(FILES[:3])} | {FILES[3]: None}
        self.production, self.lovable, self.base = dict(start), dict(start), dict(start)
        self.dead, self.decided, self.questions = set(), set(), 0
        self.waiting = []  # rejected features, still on Lovable main: (steps, number)

    # --- people

    def pick(self, path, ours, theirs):
        """Both changed the same place: a person decides. The answer depends on the question only."""
        self.questions += 1
        self.decided.add(path)
        return random.Random(repr((ours, theirs))).choice((ours, theirs))

    def work(self, state, times):
        for _ in range(times):
            path, content = self.random.choice(FILES), None
            now = state[path]
            if now is None:
                content = tuple(self.new() for _ in range(SLOTS))
            elif self.random.random() < 0.1:
                self.dead |= {(path, value) for value in now}
            else:
                slot = self.random.randrange(SLOTS)
                self.dead.add((path, now[slot]))
                content = (*now[:slot], self.new(), *now[slot + 1 :])
            state[path] = content

    def new(self):
        self.value += 1
        return self.value

    # --- merging

    def merge(self, path, base, ours, theirs):
        if ours == theirs or theirs == base:
            return ours
        if ours == base:
            return theirs
        if None in (base, ours, theirs):
            return self.pick(path, ours, theirs)
        return tuple(o if o == t or t == b else t if o == b else self.pick(path, o, t) for b, o, t in zip(base, ours, theirs))

    def put_on(self, onto, old, new):
        return {path: self.merge(path, old[path], onto[path], new[path]) for path in FILES}

    def clean(self, onto, old, new):
        """Whether git would merge it without a question."""
        before, decided = self.questions, set(self.decided)
        self.put_on(onto, old, new)
        asked = self.questions - before
        self.questions, self.decided = before, decided
        return not asked

    # --- the bridge

    def bring_in(self):
        if self.broken != "moving-base":
            self.lovable = self.put_on(self.lovable, self.base, self.production)
        else:
            self.lovable = dict(self.production)  # copying the whole state instead of the difference
        self.base = dict(self.production)

    def rest(self):
        """Where "everything" begins: the base, and what was rejected. None if later work cannot be told apart from it."""
        rest = dict(self.base)
        if self.broken == "rejected-too":
            return rest
        for steps, _ in self.waiting:
            for old, new in steps:
                if not self.clean(rest, old, new):
                    return None
                rest = self.put_on(rest, old, new)
        return rest if not self.waiting or self.clean(self.base, rest, self.lovable) else None

    def finish(self, features):
        base = dict(self.base)
        if self.broken != "no-delivered-base":
            for old, new in features:
                for path in FILES:
                    before, onto, after = old[path], base[path], new[path]
                    if onto == before:
                        base[path] = after
                    elif None not in (before, onto, after):  # where production changed the same place, the older base stays
                        base[path] = tuple(n if o == b else o for b, o, n in zip(before, onto, after))
        self.base = base
        self.bring_in()

    def check_values(self, final):
        """Production and Lovable are equal here. Nothing alive is missing, nothing dead is back."""
        for path in FILES:
            if path in self.decided:
                continue
            for value in final[path] or ():
                if (path, value) in self.dead:
                    raise Problem(f"{path}: {value} came back, although somebody had replaced it")


def rounds(seed, real, broken="", count=3):
    """Returns (rounds, questions, problem)."""
    model, world, step = Model(seed, broken), None, "start"
    r = model.random
    try:
        if real:
            world = Real(model)
        alive = {}  # value -> (path, where it was written): everything that has to arrive in production in the end
        for number in range(count):
            step = f"round {number + 1}"

            def written(state, before, where):
                for path in FILES:
                    for value in state[path] or ():
                        if value not in (before[path] or ()) and value > 0:
                            alive.setdefault(value, (path, where))

            # both sides work
            fork, draft = dict(model.lovable), dict(model.lovable)
            again = bool(model.waiting) and r.random() < 0.5  # what was rejected gets a second chance
            whole = not again and r.random() < 0.4
            if not whole and not again:
                model.work(draft, r.randint(1, 3))
            before = dict(model.production)
            model.work(model.production, r.randint(0, 3))
            written(model.production, before, "production")
            if r.random() < 0.5:
                before = dict(model.lovable)
                model.work(model.lovable, r.randint(1, 2))
                written(model.lovable, before, "Lovable")
            world and world.push("both sides work")

            # production comes in
            model.bring_in()
            world and world.bring_in()

            # a draft is accepted, or everything that is waiting is delivered
            if whole:
                rest = model.rest()
                if rest is None:
                    world and world.cannot_tell_apart()
                    continue
                feature = [(rest, dict(model.lovable))]
                world and world.start_everything()
            elif again:
                feature, rejected = model.waiting.pop(r.randrange(len(model.waiting)))
                world and world.start_again(rejected)
            else:
                start = dict(model.lovable)
                model.lovable = model.put_on(model.lovable, fork, draft)  # Lovable reworks the draft on the newest main
                written(model.lovable, start, "draft")
                feature = [(start, dict(model.lovable))]
                if model.broken == "whole-main":
                    feature = [(dict(model.base), dict(model.lovable))]
                world and world.accept(f"draft {number}")
                if model.lovable == start:  # Lovable had to decide against all of it
                    world and world.unaccepted()
                    continue
                if r.random() < 0.3:
                    before = dict(model.lovable)
                    model.work(model.lovable, 1)  # a teammate, right after it
                    written(model.lovable, before, "teammate")
                    world and world.push("a teammate")
                world and world.accepted()

            if r.random() < 0.4:
                before = dict(model.production)
                model.work(model.production, r.randint(1, 2))
                written(model.production, before, "production")
                world and world.push("production moves on")
            old, new = feature[0]
            forked = dict(model.production)
            branch = model.put_on(forked, old, new)
            for path in FILES:
                if branch[path] != forked[path] and old[path] == new[path]:
                    raise Problem(f"{path} is in the request, and the feature did not change it")
            if not whole and not again:
                truly = [path for path in FILES if start[path] != feature[0][1][path]]
                foreign = [path for path in FILES if branch[path] != forked[path] and path not in truly]
                if foreign:
                    raise Problem(f"work that belongs to nobody's draft is in the request: {foreign}")
            if whole:
                refused = {(path, value) for steps, _ in model.waiting for before, after in steps for path in FILES for value in after[path] or () if value not in (before[path] or ())}
                along = [(path, value) for path in FILES for value in branch[path] or () if value not in (forked[path] or ()) and (path, value) in refused and path not in model.decided]
                if along:
                    raise Problem(f"rejected work is in the request: {along}")
            nothing = branch == forked
            world and world.branch(f"feature/{number}", forked, branch, nothing)
            if nothing:  # production has all of it already
                world and world.close("abandoned")
                continue

            if r.random() < 0.2:
                world and world.close("rejected")
                model.waiting.append((feature, world.number if world else 0))
                continue

            # the request is open
            too_late = False
            for _ in range(r.choice((0, 0, 1, 2, 3))):
                what = r.random()
                if what > 0.85:
                    model.bring_in()
                    world and world.bring_in()
                elif what > 0.65:  # Lovable corrects the feature
                    before = dict(model.lovable)
                    model.work(model.lovable, 1)
                    written(model.lovable, before, "correction")
                    world and world.push("a correction")
                    correction, better = (before, dict(model.lovable)), model.put_on(branch, before, model.lovable)
                    too_late = r.random() < 0.4 and model.clean(model.production, forked, branch)
                    world and world.more(branch, better, send=not too_late)
                    if not too_late or broken == "late-correction":
                        feature = [*feature, correction]
                    if too_late:
                        break
                    branch = better
                elif what < 0.3:
                    before = dict(branch)
                    model.work(branch, 1)
                    written(branch, before, "reviewer")
                    world and world.reviewer(branch)
                elif what < 0.5:
                    before = dict(model.production)
                    model.work(model.production, 1)
                    written(model.production, before, "production")
                    world and world.push("production moves on")
                else:
                    before = dict(model.lovable)
                    model.work(model.lovable, 1)
                    written(model.lovable, before, "Lovable")
                    world and world.push("Lovable goes on")
            if not model.clean(model.production, forked, branch):  # GitHub reports conflicts: main goes into the branch
                branch = model.put_on(branch, forked, model.production)
                forked = dict(model.production)
                world and world.main_into_branch(branch)
            model.production, squash = model.put_on(model.production, forked, branch), r.random() < 0.5
            world and (world.merged_by_a_colleague(squash) if too_late else world.merge(squash))

            model.finish(feature)
            world and world.finish()

        # in the end what was rejected gets its last chance, and everything that is left is delivered; then both sides are equal
        step = "the end"
        model.bring_in()
        world and world.bring_in()
        while model.waiting:
            feature, rejected = model.waiting.pop(0)
            world and world.start_again(rejected)
            forked, branch = dict(model.production), model.put_on(model.production, *feature[0])
            world and world.branch(f"feature/again-{len(model.waiting)}", forked, branch, branch == forked)
            if branch == forked:
                world and world.close("abandoned")
                continue
            model.production = branch
            world and world.merge(squash=False)
            model.finish(feature)
            world and world.finish()
        model.production, feature = dict(model.lovable), None
        world and world.last()
        model.bring_in()
        if model.production != model.lovable:
            raise Problem("both sides differ although everything is delivered")
        model.check_values(model.production)
        for value, (path, where) in alive.items():
            if (path, value) not in model.dead and path not in model.decided and value not in (model.production[path] or ()):
                raise Problem(f"{path}: {value}, written by {where}, is gone, and nobody replaced it")
        return count, model.questions, None
    except Problem as problem:
        return count, model.questions, f"world {seed}{' (real)' if real else ''}, {step}: {problem}"
    except AssertionError as problem:
        return count, model.questions, f"world {seed}{' (real)' if real else ''}, {step}: {str(problem)[-900:]}"
    finally:
        if world:
            world.close()


class Real:
    """The same steps with real repositories and the real commands. Both main branches must equal the model."""

    def __init__(self, model):
        from world import World

        self.model, self.w, self.number, self.ids = model, World(), 0, {}
        self.push("start")
        self.w.bridge("project", "set", "acme", "checks.production", "[]")
        self.w.bridge("adopt", "--again")

    def close(self):
        self.w.close()

    def files(self, state):
        return {path: None if content is None else encode(path, content) for path, content in state.items()}

    def state(self, bare, branch="main"):
        return {path: decode(self.w.read(bare, path, branch)) for path in FILES}

    def compare(self, what):
        for name, bare, right in (("production", "production.git", self.model.production), ("Lovable", "github.git", self.model.lovable)):
            found = self.state(bare)
            if found != right:
                raise Problem(f"after “{what}” {name} is not what it must be\n" + "\n".join(f"  {path}: {found[path]}, right is {right[path]}" for path in FILES if found[path] != right[path]))

    def write(self, clone, branch, state, message):
        """Somebody pushes a state. Only files that change are written."""
        folder = self.w.root / clone
        self.w.git(folder, "fetch", "-q")
        self.w.git(folder, "checkout", "-q", "-B", branch, f"origin/{branch}")
        now = {path: decode((folder / path).read_text()) if (folder / path).exists() else None for path in FILES}
        if now != state:
            self.w.write(clone, {path: text for path, text in self.files(state).items() if now[path] != state[path]})
            self.w.commit(clone, message)
            self.w.git(folder, "push", "-q", "origin", branch)

    def push(self, message):
        self.write("colleague", "main", self.model.production, message)
        self.write("cloud", "main", self.model.lovable, message)
        self.compare(message)

    def settle(self, folder, right, out):
        """A person settles the files that the bridge names. All others must be right already."""
        conflicts = set(self.w.git(folder, "-c", "core.quotePath=false", "diff", "--name-only", "--diff-filter=U").splitlines())
        for path in FILES:
            file = folder / path
            if path in conflicts:
                if path not in out:
                    raise Problem(f"{path} is in conflict, and the bridge did not name it:\n{out}")
                if right[path] is None:
                    file.unlink(missing_ok=True)
                else:
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text(encode(path, right[path]))
            elif (decode(file.read_text()) if file.exists() else None) != right[path]:
                raise Problem(f"{path} was merged without a question, and wrong: {decode(file.read_text()) if file.exists() else None}, right is {right[path]}")
        for path in conflicts:
            self.w.git(folder, "add", "-A", "--", path)

    def bring_in(self):
        out = self.w.bridge("import", code=None)
        if "Settle them" in out:
            self.settle(self.w.work / "lovable", self.model.lovable, out)
            self.w.bridge("import", "--continue")
        self.compare("import")

    def accept(self, name):
        self.w.bridge("start", name, "--approval", "the simulation says so")
        self.w.bridge("accepting")
        self.write("cloud", "main", self.model.lovable, name)
        self.revision = self.w.head("github.git")

    def unaccepted(self):
        self.w.bridge("accepted", code=1)
        self.w.bridge("close", "unaccepted", "Lovable says that nothing is left of it")

    def accepted(self):
        self.w.bridge("accepted", "--to", self.revision)

    def start_everything(self, name="everything"):
        out = self.w.bridge("start", name, "--everything", code=None)
        if "went back" in out:  # a file was deleted in Lovable after an import had brought it back; here that is meant
            out = self.w.bridge("start", name, "--everything", "--meant", *(path for path in FILES if path in out))
        elif "Started" not in out:
            raise Problem(out)
        return out

    def cannot_tell_apart(self):
        out = self.w.bridge("start", "everything", "--everything", code=1)
        if "went back" in out:
            out = self.w.bridge("start", "everything", "--everything", "--meant", *(path for path in FILES if path in out), code=1)
        if "cannot be told apart" not in out:
            raise Problem(out)

    def more(self, now, right, send):
        """The newest commit on Lovable main is a correction for the open request."""
        folder = self.w.work / "production"
        out = self.w.bridge("more", "--only", self.w.head("github.git"), code=None)
        if "Settle them" in out:
            self.settle(folder, right, out)
            self.w.bridge("branch", "--continue")
        elif "is staged in" not in out:
            raise Problem(out)
        found = {path: decode((folder / path).read_text()) if (folder / path).exists() else None for path in FILES}
        if found != right:
            raise Problem(f"the corrected branch is not what it must be: {found}, right is {right}")
        if right != now:
            self.w.commit_feature("Correct it")
        self.w.bridge("check")
        if send:
            self.w.bridge("submit")
            self.compare("submit")

    def merged_by_a_colleague(self, squash):
        """The host merges what was sent before the correction."""
        self.w.merge_request(squash)
        if self.model.random.random() < 0.5:
            out = self.w.bridge("submit", code=1)
            if "merged already" not in out:
                raise Problem(out)
        found = self.state("production.git")
        if found != self.model.production:
            raise Problem(f"production is not what it must be after the merge: {found}, right is {self.model.production}")

    def start_again(self, rejected):
        self.w.bridge("start", f"again {self.w.head('github.git')[:6]}", "--again", self.ids[rejected])

    def branch(self, name, forked, right, nothing):
        self.name, folder = name, self.w.work / "production"
        out = self.w.bridge("branch", name, code=None)
        if "Settle them" in out:
            self.settle(folder, right, out)
            self.w.bridge("branch", "--continue")
        elif "is staged in" not in out:
            raise Problem(out)
        found = {path: decode((folder / path).read_text()) if (folder / path).exists() else None for path in FILES}
        if found != right:
            raise Problem(f"the branch is not what it must be: {found}, right is {right}")
        if nothing:
            return
        self.w.commit_feature(name)
        self.w.bridge("check")
        self.w.bridge("submit", "--title", name)
        self.compare("submit")

    def close_delivery(self, how):
        self.number += 1
        self.ids[self.number] = json.loads(self.w.bridge("status", "--json"))["acme"]["active"]["id"]
        self.w.bridge("close", how, "the simulation says so")

    def reviewer(self, state):
        self.write("colleague", self.name, state, "Review")

    def main_into_branch(self, right):
        folder = self.w.work / "production"
        self.w.git(folder, "fetch", "-q")
        self.w.git(folder, "merge", "-q", "--ff-only", f"origin/{self.name}")
        self.w.git(folder, "merge", "-q", "--no-commit", "--no-ff", "origin/main", ok=(0, 1))
        self.settle(folder, right, "\n".join(FILES))
        self.w.git(folder, "add", "-A")
        self.w.git(folder, "commit", "-q", "--no-edit")
        self.w.bridge("check")

    def merge(self, squash):
        self.w.bridge("project", "set", "acme", "production.merge", "squash" if squash else "merge")
        out = self.w.bridge("submit", "--merge", "now")
        if "merged" not in out:
            raise Problem(f"the request was not merged:\n{out}")
        found = self.state("production.git")
        if found != self.model.production:
            raise Problem(f"production is not what it must be after the merge: {found}, right is {self.model.production}")

    def finish(self):
        out = self.w.bridge("finish", code=None)
        if "Settle them" in out:
            self.settle(self.w.work / "lovable", self.model.lovable, out)
            self.w.bridge("import", "--continue")
            self.w.bridge("finish")
        elif "is delivered" not in out:
            raise Problem(out)
        self.compare("finish")

    def last(self):
        out = self.start_everything("the rest")
        if "changes 0 file(s)" in out:
            self.w.bridge("close", "abandoned", "nothing is left")
            return
        self.w.bridge("branch", "feature/rest")
        self.w.commit_feature("The rest")
        self.w.bridge("check")
        self.w.bridge("submit", "--title", "The rest", "--merge", "now")
        self.w.bridge("finish")
        self.compare("the rest")


# `close` has two meanings in a world: the delivery, and the folder
def _close(self, how=None):
    self.close_delivery(how) if how else self.w.close()


Real.close = _close


def play(name, seeds, real, broken, workers):
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(rounds, seeds, [real] * len(seeds), [broken] * len(seeds), chunksize=1 if real else 250))
    problems = [problem for _, _, problem in results if problem]
    print(f"{name}: {len(seeds)} worlds, {sum(count for count, *_ in results)} rounds, {sum(questions for _, questions, _ in results)} questions, {len(problems)} worlds with a problem")
    for problem in problems[:3]:
        print("  " + problem.replace("\n", "\n  "))
    return len(problems)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--memory", type=int)
    options.add_argument("--real", type=int)
    options.add_argument("--broken", choices=BROKEN, default="", help="; ".join(f"{name}: {text}" for name, text in BROKEN.items()))
    options.add_argument("--seed", type=int, default=1)
    options = options.parse_args()
    both, workers = options.memory is None and options.real is None, max(1, min(6, (os.cpu_count() or 2) - 2))
    memory, real, failed = options.memory or (20000 if both else 0), options.real or (18 if both and not options.broken else 0), 0
    if memory:
        failed += play(f"in memory{', with ' + options.broken if options.broken else ''}", range(options.seed, options.seed + memory), False, options.broken, workers)
    if real:
        failed += play("real repositories and commands", range(options.seed, options.seed + real), True, "", workers)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
