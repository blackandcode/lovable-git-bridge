#!/usr/bin/env python3
"""Random work with files that move, folders that are renamed, files that become folders, links to nothing in common: through the
real commands, with real repositories. tests/simulate.py knows exactly what must come out, but its files never move. Here they do.

  python3 tests/fuzz.py                      40 worlds
  python3 tests/fuzz.py --worlds 200 --seed 5000 --keep FOLDER     and write down what happened in worlds with a problem

Every line that somebody writes is written once, "T<number> <who>". So it is known where it can come from. A conflict is settled
by keeping every line of both sides. After each step it must be true that

  A  import and finish take only lines out of Lovable main that production once had, or that were in the request
  B  a request adds only lines of the feature, and takes out only lines that the feature took out
  C  after an import and after finish, every line of production is on Lovable main, unless somebody in Lovable took it out
  D  what a person left out of a request on purpose is still on Lovable main
  E  a rejected feature is in no later request, until it is delivered again
"""
import argparse
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from world import World  # noqa: E402

OWN = (".gitignore", "Dockerfile", ".github", ".lovable")  # never travels
FOLDERS = ("src", "src/ui", "src/pages", "docs", "lib")


class Broken(Exception):
    pass


def tokens(tree):
    return {token for text in tree.values() for token in re.findall(r"T\d+ \w+", text)}


class Fuzz:
    def __init__(self, seed):
        self.random, self.w, self.number, self.said, self.asked = random.Random(seed), World(), 0, [], False
        self.w.bridge("project", "set", "acme", "checks.production", "[]")
        self.seen, self.taken_in_lovable, self.kept, self.rejected = set(), set(), set(), {}
        self.double = set()  # a person who keeps both sides of a move has the same lines in two files; each goes its own way then

    def tree(self, repository, ref="main"):
        """path -> text of everything that travels."""
        out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=self.w.root / repository, env=self.w.env, capture_output=True, text=True).stdout
        found = {}
        for meta, path in (item.split("\t", 1) for item in out.split("\0") if item):
            if path.split("/")[0] not in OWN:
                found[path] = subprocess.run(["git", "cat-file", "blob", meta.split()[2]], cwd=self.w.root / repository, env=self.w.env, capture_output=True).stdout.decode()
        return found

    def line(self, who):
        self.number += 1
        return f"T{self.number} {who}\n"

    # --- people

    def work(self, folder, who, times):
        """Somebody works in a clone that is checked out and clean."""
        r, done = self.random, []
        for _ in range(times):
            files = sorted(str(file.relative_to(folder)) for file in folder.rglob("*") if file.is_file() and ".git" not in file.relative_to(folder).parts and file.relative_to(folder).parts[0] not in (*OWN, "AGENTS.md", "package.json"))
            what, file = r.random(), folder / r.choice(files) if files else None
            new = folder / r.choice(FOLDERS) / (f"{r.choice(('one', 'two', 'three', 'four', 'five', 'six'))}{r.choice(('.ts', '.tsx', ''))}" if what < 0.65 else f"moved{r.randint(1, 9)}.ts")
            free = not new.exists() and not any(parent.is_file() for parent in new.parents)
            if what < 0.4 and file:
                lines = file.read_text().splitlines(keepends=True)
                lines.insert(r.randint(0, len(lines)), self.line(who))
                file.write_text("".join(lines))
                done.append(f"a line in {file.relative_to(folder)}")
            elif what < 0.5 and file:
                lines = file.read_text().splitlines(keepends=True)
                if len(lines) > 3:
                    lines.pop(r.randrange(len(lines)))
                    file.write_text("".join(lines))
                    done.append(f"a line less in {file.relative_to(folder)}")
            elif what < 0.65 and free:
                new.parent.mkdir(parents=True, exist_ok=True)
                new.write_text("".join(self.line(who) for _ in range(r.randint(3, 12))))
                done.append(f"new {new.relative_to(folder)}")
            elif 0.65 <= what < 0.8 and file and free:
                new.parent.mkdir(parents=True, exist_ok=True)
                file.rename(new)
                done.append(f"{file.relative_to(folder)} is now {new.relative_to(folder)}")
            elif 0.8 <= what < 0.86 and file and len(file.relative_to(folder).parts) > 2:
                other = file.parent.parent / f"dir{r.randint(1, 5)}"
                if not other.exists():
                    file.parent.rename(other)
                    done.append(f"{file.parent.relative_to(folder)}/ is now {other.relative_to(folder)}/")
            elif 0.86 <= what < 0.91 and file:
                file.unlink()
                done.append(f"without {file.relative_to(folder)}")
            elif 0.91 <= what < 0.95 and file:
                text = file.read_text()
                file.unlink()
                file.mkdir()
                (file / "index.ts").write_text(text)
                (file / "more.ts").write_text(self.line(who))
                done.append(f"{file.relative_to(folder)} is a folder now")
            elif what >= 0.95 and file:
                file.chmod(file.stat().st_mode ^ 0o111)
                done.append(f"another mode of {file.relative_to(folder)}")
        self.said.append(f"{who}: {'; '.join(done) or 'nothing'}")

    def push(self, clone, who, times, branch="main"):
        w, folder = self.w, self.w.root / clone
        w.git(folder, "fetch", "-q")
        w.git(folder, "checkout", "-q", "-f", "-B", branch, f"origin/{branch}")
        w.git(folder, "clean", "-fdq")
        before = tokens(self.tree(clone, "HEAD"))
        self.work(folder, who, times)
        w.git(folder, "add", "-A")
        w.git(folder, "commit", "-q", "--allow-empty", "-m", who)
        w.git(folder, "push", "-q", "origin", branch)
        if clone == "cloud":
            self.taken_in_lovable |= before - tokens(self.tree(clone, "HEAD"))
        w.git(folder, "checkout", "-q", "main")

    # --- the bridge

    def run(self, *args, code=(0, 1)):
        result = subprocess.run([str(Path(__file__).resolve().parent.parent / "bin/lovable-git-bridge"), *args], cwd=self.w.root / "lovable", env=self.w.env, capture_output=True, text=True)
        out = result.stdout + result.stderr
        self.said.append(f"$ {' '.join(args)}   [{result.returncode}]\n{out.rstrip()}")
        if "Traceback" in out or result.returncode not in code:
            raise Broken(f"{' '.join(args)}: {out.strip()[-600:]}")
        return out

    def settle(self, folder):
        """A person who keeps every line of both sides."""
        w, self.asked = self.w, True
        for path in w.git(folder, "-c", "core.quotePath=false", "diff", "--name-only", "--diff-filter=U").splitlines():
            file = folder / path
            if file.is_file():
                file.write_text("".join(line for line in file.read_text().splitlines(keepends=True) if not re.match(r"<{7}|>{7}|={7}", line)))
                w.git(folder, "add", "-A", "--", path)
            else:
                w.git(folder, "rm", "-q", "--cached", "--", path, ok=(0, 128))

    def bring_in(self, *command):
        before, production = tokens(self.tree("github.git")), tokens(self.tree("production.git"))
        self.asked = False
        for _ in range(4):
            out = self.run(*command)
            if "Settle them" not in out:
                break
            self.settle(self.w.work / "lovable")
            self.run("import", "--continue", code=(0,))
            if command == ("import",):
                break
        if command == ("finish",) and "is delivered" not in out:
            raise Broken(f"finish does not come to an end: {out[-500:]}")
        after, how = tokens(self.tree("github.git")), f"{command[0]}{' with a question' if self.asked else ' WITHOUT A QUESTION'}"
        lost = before - after - self.seen
        if lost:
            raise Broken(f"A: {how} took out of Lovable main what production never had: {sorted(lost)}")
        self.seen |= production
        for repository in ("production.git", "github.git"):
            texts = [tokens({"": text}) for text in self.tree(repository).values()]
            self.double |= {token for number, one in enumerate(texts) for other in texts[number + 1 :] for token in one & other}
        missing = production - after - self.taken_in_lovable - self.double
        if missing:
            raise Broken(f"C: after {how} Lovable main lacks what production has: {sorted(missing)}")
        gone = self.kept & before - after
        if gone:
            raise Broken(f"D: {how} took out of Lovable main what was left out of the request on purpose: {sorted(gone)}")

    def leave_out(self, folder, feature):
        """The person who makes the request keeps something back: a new file, or some new lines."""
        w, r = self.w, self.random
        new = [path for path in w.git(folder, "-c", "core.quotePath=false", "diff", "--staged", "--name-only", "--diff-filter=A").splitlines()]
        if new and r.random() < 0.5:
            path = r.choice(new)
            self.kept |= tokens({path: (folder / path).read_text()}) & feature
            w.git(folder, "rm", "-q", "-f", "--", path)
            self.said.append(f"left out: the file {path}")
        else:
            for path in w.git(folder, "-c", "core.quotePath=false", "diff", "--staged", "--name-only", "--diff-filter=M").splitlines():
                lines = (folder / path).read_text().splitlines(keepends=True)
                mine = [line for line in lines if line.strip() in feature]
                if mine:
                    line = r.choice(mine)
                    self.kept.add(line.strip())
                    (folder / path).write_text("".join(one for one in lines if one != line))
                    self.said.append(f"left out: {line.strip()} in {path}")
                    break
        w.git(folder, "add", "-A")

    def request(self, number, feature, taken_out, refused):
        """From the branch to the merge. `feature`: lines that belong to it. Returns whether something was delivered."""
        w, r, tree = self.w, self.random, self.w.work / "production"
        fork = tokens(self.tree("production.git"))
        self.asked = False
        if "Settle them" in self.run("branch", f"feature/{number}"):
            self.settle(tree)
            self.run("branch", "--continue", code=(0,))
        staged = tokens({"": w.git(tree, "grep", "-hoE", "--cached", "T[0-9]+ [a-z]+", "--", ".", ok=(0, 1))})
        if staged - fork - feature and not self.asked:
            raise Broken(f"B: the request adds WITHOUT A QUESTION what is not in the feature: {sorted(staged - fork - feature)}")
        if staged - fork & refused and not self.asked:
            raise Broken(f"E: rejected work is in the request: {sorted(staged - fork & refused)}")
        if fork - staged - taken_out:
            raise Broken(f"B: the request takes out of production what the feature did not: {sorted(fork - staged - taken_out)}")
        if r.random() < 0.3 and not self.asked:
            self.leave_out(tree, feature & staged - fork)
        if not w.git(tree, "status", "--porcelain"):
            self.run("close", "abandoned", "nothing is left of it", code=(0,))
            return False
        w.git(tree, "commit", "-q", "-m", "A feature")
        self.run("check", code=(0,))
        self.run("submit", "--title", "A feature", code=(0,))
        if r.random() < 0.25:
            self.run("close", "rejected", "not like this", "--request", code=(0,))
            identity = self.run("status").split("(rejected, ")[-1].split(")")[0]
            self.rejected[identity] = feature, taken_out
            return False
        for _ in range(r.randint(0, 2)):
            what = r.random()
            if what < 0.35:
                self.push("colleague", "reviewer", 1, f"feature/{number}")
            elif what < 0.7:
                self.push("cloud", "later", 1)
            else:
                self.bring_in("import")
        try:
            w.merge_request(squash=r.random() < 0.5)
        except subprocess.CalledProcessError:
            return None  # conflicts on the host are not the matter here
        self.seen |= tokens(self.tree("production", f"origin/feature/{number}")) | staged
        self.bring_in("finish")
        return True

    def refused(self):
        return {token for lines, _ in self.rejected.values() for token in lines}

    def play(self):
        w, r = self.w, self.random
        start = {f"{folder}/{name}": "".join(self.line("start") for _ in range(12)) for folder, name in (("src", "one.ts"), ("src/ui", "two.tsx"), ("src/ui", "three.tsx"), ("docs", "four"), ("lib", "five.ts"))}
        w.production_changes(start)
        w.lovable_push(start)
        w.bridge("adopt", "--again")
        self.seen = tokens(self.tree("production.git"))
        for number in range(r.randint(2, 4)):
            self.push("cloud", "teammate", r.randint(0, 3))
            self.push("colleague", "production", r.randint(0, 3))
            self.bring_in("import")
            kind = r.random()
            if self.rejected and kind < 0.3:
                identity, (feature, taken_out) = self.rejected.popitem()
                self.run("start", f"F{number}", "--again", identity, code=(0,))
            elif kind < 0.7 if self.rejected else kind < 0.2:
                if "Started" not in self.run("start", f"F{number}", "--everything"):
                    continue
                here, there = tokens(self.tree("github.git")), tokens(self.tree("production.git"))
                feature, taken_out = here - there - self.refused(), there - here
            else:
                self.run("start", f"F{number}", "--approval", "yes", code=(0,))
                self.run("accepting", code=(0,))
                old = self.tree("github.git")
                self.push("cloud", "feature", r.randint(1, 4))
                new = self.tree("github.git")
                feature, taken_out = tokens(new) - tokens(old), tokens(old) - tokens(new)
                # a draft can put a file in the place of another one; then all of its text belongs to the draft
                feature |= {token for path in set(old) & set(new) for token in tokens({path: new[path]}) - tokens({path: old[path]})}
                self.run("accepted", "--to", w.head("github.git"), code=(0,))
            if r.random() < 0.4:
                self.push("colleague", "production", r.randint(1, 2))
            if self.request(number, feature, taken_out, self.refused() - feature) is None:
                return


def one(seed):
    fuzz = Fuzz(seed)
    try:
        fuzz.play()
        return seed, "", ""
    except Broken as broken:
        return seed, str(broken), "\n".join(fuzz.said)
    except AssertionError as broken:
        return seed, f"the test itself: {str(broken)[-500:]}", "\n".join(fuzz.said)
    finally:
        fuzz.w.close()


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--worlds", type=int, default=40)
    options.add_argument("--seed", type=int, default=1)
    options.add_argument("--keep", type=Path)
    options = options.parse_args()
    bad = 0
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 2))) as pool:
        for seed, problem, said in pool.map(one, range(options.seed, options.seed + options.worlds)):
            if problem:
                bad += 1
                print(f"world {seed}: {problem[:500]}")
                if options.keep:
                    options.keep.mkdir(parents=True, exist_ok=True)
                    (options.keep / f"{seed}.txt").write_text(f"{said}\n\n{problem}\n")
    print(f"files that move, real repositories: {options.worlds} worlds, {bad} with a problem")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
