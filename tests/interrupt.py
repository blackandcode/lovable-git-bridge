#!/usr/bin/env python3
"""Stops one delivery at every possible moment, and lets the next command go on with nothing but the record.

  python3 tests/interrupt.py                 kill -9 before every eighth call of git, gh or a check (about a minute)
  python3 tests/interrupt.py --every 1       before each of them
  python3 tests/interrupt.py --fail          the call fails instead, as with a full disk or a lost network

The delivery has all of it: undelivered work of a teammate, production that moves on several times, two conflicts, a reviewer who
commits, an import while the request is open. In the end both sides must be exactly right, with one request that holds one feature.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True


def launch(arguments):
    """Runs a command of the bridge, and does something before its call number STOP_AT."""
    sys.path.insert(0, str(HERE.parent / "lib"))
    at, mode, log, real, count = int(os.environ.pop("STOP_AT", "0")), os.environ.pop("STOP_HOW", ""), os.environ.pop("STOP_LOG", ""), subprocess.run, 0

    def run(args, *rest, **options):
        nonlocal count
        count += 1
        if log:
            with open(log, "a") as out:
                out.write(" ".join(word for number, word in enumerate(map(str, args)) if word != "-c" and args[number - 1] != "-c")[:120].replace("\n", " ").replace("\0", " ") + "\n")
        if count == at and mode == "kill":
            os.kill(os.getpid(), signal.SIGKILL)
        if count == at:
            return subprocess.CompletedProcess(args, 128, "" if options.get("text") else b"", "fatal: No space left on device" if options.get("text") else b"fatal: No space left on device")
        return real(args, *rest, **options)

    subprocess.run = run
    from bridge.cli import main as command

    sys.exit(command(arguments))


if sys.argv[1:2] == ["--launch"]:
    launch(sys.argv[2:])

from world import APP, World  # noqa: E402

PAGE, OPEN = "  const page = 0;\n", ("open", "accepting", "accepted", "resolving", "on_branch", "checked", "submitted", "merged")
RIGHT = {
    "src/filters.tsx": "export const filters = ['name'];\n",
    "src/customers.tsx": APP["src/customers.tsx"].replace(PAGE, "  const page = filtered ? 1 : usePage();\n"),
    "src/api.ts": APP["src/api.ts"].replace("fetchRows(page)", "fetchRows(page, 20)"),
    "src/billing.ts": "export const billing = 1;\n",
    "src/layout.tsx": APP["src/layout.tsx"],
    "package.json": APP["package.json"],
}


class Stuck(Exception):
    pass


class Drive:
    """One delivery. The next command follows from the record alone."""

    def __init__(self, root, done=None):
        self.w, self.done, self.said = World(root=root), done or {}, []
        self.w.drafts = dict(self.done.get("drafts", {}))

    def prepare(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Third part.", "Third part, Lovable."), "Undelivered work of a teammate")
        w.production_changes({**w.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, 20)"), "src/billing.ts": "export const billing = 1;\n"})
        w.draft("F", {"src/filters.tsx": "export const filters = [];\n", **w.edit("lovable", "src/customers.tsx", PAGE, "  const page = filtered ? 1 : 0;\n")})
        self.done["drafts"] = dict(w.drafts)

    def once(self, what, act):
        """People do things only once, also when a command is repeated."""
        if what not in self.done:
            self.done[what] = act() or True
        return self.done[what]

    def settle(self, folder):
        for path, line in {"src/customers.tsx": "  const page = filtered ? 1 : usePage();\n", "docs/guide.md": "Third part, both.\n"}.items():
            file = folder / path
            if file.exists():
                file.write_text(re.sub(r"<<<<<<<.*?>>>>>>>[^\n]*\n", lambda _: line, file.read_text(), flags=re.S))

    def command(self, *args, stop=None):
        result = subprocess.run([sys.executable, str(HERE / "interrupt.py"), "--launch", *args], cwd=self.w.root / "lovable", env={**self.w.env, **(stop or {})}, capture_output=True, text=True, input="")
        self.said.append(f"$ {' '.join(args)}   [{result.returncode}]\n{(result.stdout + result.stderr).rstrip()}")
        return result.returncode, result.stdout + result.stderr

    def record(self):
        return json.loads(self.w.git(self.w.root / "lovable", "show", "refs/lovable-git-bridge/state:state.json"))

    def next(self):
        w, data = self.w, self.record()
        active = next((delivery for delivery in reversed(data["deliveries"]) if delivery["state"] in OPEN), None)
        if data.get("import"):
            if not (w.work / "lovable").exists():
                return "import", "--abort"
            self.settle(w.work / "lovable")
            return "import", "--continue"
        if not active:
            return None if data["deliveries"] and data["deliveries"][-1]["state"] == "done" else ("start", "F", "--draft", "d1", "--approval", "yes")
        state, tree = active["state"], w.work / "production"
        if state == "open":
            return ("import",) if "Next: import" in self.command("status")[1] else ("accepting",)
        if state == "accepting":
            return "accepted", "--to", self.once("accepted", lambda: w.accept("F"))
        if state == "accepted":
            self.once("production moves", lambda: w.production_changes(w.edit("production", "src/customers.tsx", PAGE, "  const page = usePage();\n")))
            return "branch", "feature/filters"
        if state == "resolving":
            self.settle(tree) if tree.exists() else None
            return "branch", "--continue"
        if state == "on_branch":
            if tree.exists() and w.git(tree, "diff", "--cached", "--name-only"):
                w.commit_feature("Add filters")
            return ("check",)
        if state == "checked":
            return "submit", "--title", "Add filters"
        if state == "submitted":
            if "reviewed" not in self.done:
                self.once("reviewed", lambda: w.reviewer(active["branch"], {"src/filters.tsx": "export const filters = ['name'];\n"}))
                self.once("production moves again", lambda: w.production_changes(w.edit("production", "docs/guide.md", "Third part.", "Third part, production.")))
                return ("import",)
            self.once("merged", lambda: w.merge_request())
        return ("finish",)

    def go(self, stop=None, first=None, before=None):
        repeated = {}
        for number in range(30):
            args, first = tuple(first) if first else self.next(), None
            if args is None:
                return
            if before:
                before(number, args)
            was, (code, out), stop = self.record(), self.command(*args, stop=stop), None
            if "Traceback" in out:
                raise Stuck(f"{' '.join(args)}: {out.strip()[-600:]}")
            if code and self.record() == was:
                repeated[args] = repeated.get(args, 0) + 1
                if repeated[args] > 2:
                    raise Stuck(f"{' '.join(args)}: {out.strip()[-500:]}")
        raise Stuck("it does not come to an end")

    def problems(self):
        w, found = self.w, []
        for repository, guide in (("production.git", "Third part, production."), ("github.git", "Third part, both.")):
            for path, text in {**RIGHT, "docs/guide.md": APP["docs/guide.md"].replace("Third part.", guide)}.items():
                if w.read(repository, path) != text:
                    found.append(f"{repository}: {path} is {w.read(repository, path)!r}")
        if len(w.requests()) != 1:
            found.append(f"{len(w.requests())} requests")
        elif w.request_files(1) != ["src/customers.tsx", "src/filters.tsx"]:
            found.append(f"the request holds {w.request_files(1)}")
        for side in ("lovable", "production"):
            if len(w.git(w.root / side, "worktree", "list").splitlines()) > 1 or w.git(w.root / side, "for-each-ref", "refs/lovable-git-bridge/carry"):
                found.append(f"something is left behind in the clone of {side}")
        return found


def move(source, target, old):
    subprocess.run(["cp", "-a", str(source), str(target)], check=True)
    for file in [target / "gitconfig", *target.glob("home/*/projects.json"), *target.glob("*/.git/worktrees/*/gitdir"), *target.glob("home/*/work/*/*/.git")]:
        if file.is_file():
            file.write_text(file.read_text().replace(str(old), str(target)))


def master(folder):
    """One delivery without a disturbance, with a copy of the world before each command: [(command, what people did, calls)]."""
    drive, steps, log = Drive(folder / "world"), [], folder / "calls"
    drive.prepare()

    def before(number, args):
        subprocess.run(["cp", "-a", str(drive.w.root), str(folder / f"before-{number}")], check=True)
        steps.append([args, dict(drive.done), 0])

    real = drive.command

    def counted(*args, stop=None):
        log.write_text("")
        result = real(*args, stop={"STOP_LOG": str(log)})
        if steps and args == steps[-1][0]:
            steps[-1][2] = log.read_text().splitlines()
        return result

    drive.command = counted
    drive.go(before=before)
    if drive.problems():
        sys.exit("even without a disturbance: " + "; ".join(drive.problems()))
    return steps


def one(job):
    folder, number, at, how, (args, done, calls) = job
    root = folder / f"{number}-{at}"
    move(folder / f"before-{number}", root, folder / "world")
    drive = Drive(root, dict(done))
    try:
        drive.go(stop={"STOP_AT": str(at), "STOP_HOW": how}, first=args)
        problem = "; ".join(drive.problems())
    except Stuck as stuck:
        problem = f"stuck: {stuck}"
    except AssertionError as wrong:
        problem = f"the test itself: {str(wrong)[-500:]}"
    shutil.rmtree(root, ignore_errors=True)
    return f"{' '.join(args)[:40]}, before call {at} ({calls[at - 1]})", problem, "\n\n".join(drive.said)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--every", type=int, default=8, help="only every so many calls")
    options.add_argument("--offset", type=int, default=0, help="begin with another one, to run parts side by side")
    options.add_argument("--fail", action="store_true")
    options.add_argument("--keep", type=Path, help="folder for what happened in the bad cases")
    options = options.parse_args()
    folder, bad = Path(tempfile.mkdtemp(prefix="bridge-test-")).resolve(), 0
    try:
        steps = master(folder)
        places = [(number, at) for number, (_, _, calls) in enumerate(steps) for at in range(1, len(calls) + 1)]
        jobs = [(folder, number, at, "fail" if options.fail else "kill", steps[number]) for number, at in places[options.offset :: options.every]]
        with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 2))) as pool:
            for place, problem, said in pool.map(one, jobs):
                if problem:
                    bad += 1
                    print(f"{place}: {problem[:700]}")
                    if options.keep:
                        options.keep.mkdir(parents=True, exist_ok=True)
                        (options.keep / f"{bad}.txt").write_text(f"{place}\n\n{said}\n\n{problem}\n")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(f"{'a call fails' if options.fail else 'kill -9'} at {len(jobs)} of {len(places)} moments of a delivery: {bad} with a problem")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
