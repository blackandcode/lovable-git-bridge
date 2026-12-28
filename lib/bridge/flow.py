"""The way of a reviewed draft: production into Lovable, accept once, deliver exactly that feature, bring production back.

Everything happens in worktrees of its own. The files that the developer has open are never touched, and no branch is ever
moved backwards: there is no reset of a branch, no rebase of anything published and no forced push.
"""
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import BridgeError, Undecided, history, host
from .files import Files, differences
from .git import Git, GitError
from .requests import Requests
from .state import CLOSED, State, now
from .text import quoted, short, some

LOCKFILES = {"bun.lock": "bun install", "bun.lockb": "bun install", "package-lock.json": "npm install", "pnpm-lock.yaml": "pnpm install", "yarn.lock": "yarn install"}
BACKEND = "supabase/\ndrizzle/\n"


class Bridge(Requests):
    def __init__(self, project, online=True, say=print):
        self.project, self.online, self.say, self.noted = project, online, say, set()
        self.files = Files(project)
        self.state = State(project, self.files, self.note)

    def note(self, text):
        """Said once in a command, also when it is noticed again and again."""
        if text not in self.noted:
            self.noted.add(text)
            self.say(f"Note: {text}")

    # --- where both sides stand

    def look(self):
        """Reads the record, then both remotes: a main that is newer than the record is normal, the other way round is not."""
        self.state.refresh(self.online)
        if self.online:
            sides = ("lovable", "production")
            with ThreadPoolExecutor() as both:
                results = list(both.map(self._fetch, sides))
            for side, result in zip(sides, results):
                if result.returncode:
                    git, _ = self.project.side(side)
                    newest = git.line("log", "-1", "--format=%h of %cs, %s", self.tip(side))
                    raise BridgeError(f"the {side} remote does not answer: {result.stderr.strip()[:300]}\nThe newest commit known here is {newest}. Add --offline to go on with that; nothing is pushed then")
        others = self.project.differs_from(self.state.data.get("settings") or {})
        if others:
            self.note(f"the settings of {self.project.name} on this machine differ from those in its record: {', '.join(others)}. To take the recorded ones: project remove {self.project.name}, then project add. To record yours: project set {self.project.name} KEY VALUE")
        return self.tip("production"), self.tip("lovable")

    def _fetch(self, side):
        """All branches by name: a clone can be set up to know only its main."""
        git, settings = self.project.side(side)
        return git.run("fetch", "-q", settings["remote"], f"+refs/heads/*:refs/remotes/{settings['remote']}/*", timeout=180)

    def stranger(self):
        """The side whose main branch does not contain the commit that the starting point was recorded with, or ""."""
        base = self.state.data["base"] or {}
        return next((side for side in ("production", "lovable") if base.get(side) and not self.project.side(side)[0].is_ancestor(base[side], self.tip(side))), "")

    def need_same_repositories(self):
        side = self.stranger()
        if side:
            _, settings = self.project.side(side)
            raise BridgeError(f"{settings['branch']} of {side} does not contain {short(self.state.data['base'][side])}, where both sides were in step the last time. It is another repository or branch, or its history was rewritten, so nothing is done. If it is meant to be so: compare, then adopt --again")

    def apart(self):
        """Lovable writes to a branch of its own when its main and the one on GitHub do not fit together."""
        lovable, settings = self.project.side("lovable")
        theirs = lovable.commit(f"refs/remotes/{settings['remote']}/lovable-sync")
        if not theirs or lovable.is_ancestor(theirs, self.tip("lovable")):
            return ""
        if self.online and not lovable.try_line("ls-remote", settings["remote"], "refs/heads/lovable-sync"):
            return ""  # gone in the meantime
        return "Lovable could not write to its main branch on GitHub and uses the branch lovable-sync. Bring both together in Lovable first (Git settings of the project), or what is accepted does not arrive on main"

    def tip(self, side):
        git, _ = self.project.side(side)
        return git.commit(self.project.tip_name(side))

    def shared(self, side, commit=None):
        return self.files.shared(side, commit or self.tip(side))

    def need_online(self, what):
        if not self.online:
            raise BridgeError(f"{what} needs both remotes; run it again without --offline when they answer")

    # --- setup: compare, adopt

    def compare(self):
        return history.compare(self.files, self.tip("production"), self.tip("lovable"))

    def adopt(self, answers):
        """Records the common starting point. Changes no branch. `answers`: path -> "production" or "lovable", who has the newer version."""
        verdicts = self.compare()
        production, lovable = self.shared("production"), self.shared("lovable")
        for path in answers:
            if path not in verdicts:
                raise BridgeError(f"{path} is in neither repository, or never travels")
        open_ones = [path for path, (verdict, _) in verdicts.items() if verdict.startswith("unclear") and path not in answers]
        if open_ones:
            raise Undecided(f"{len(open_ones)} file(s) need a decision first, because the histories do not tell who has the newer version:\n{some(open_ones, 40)}\nLook at both sides, then add --newer production FILE or --newer lovable FILE for each")
        self.files.carry(self.project.production, self.project.lovable, production)
        base = {}
        for path, (verdict, version) in verdicts.items():
            if path in answers:
                version = lovable.get(path) if answers[path] == "production" else production.get(path)
            if version is not None:
                base[path] = version
        self.state.data["base"] = {"production": self.tip("production"), "lovable": self.tip("lovable"), "how": "adopted", "when": now()}
        self.state.data.setdefault("first", self.tip("lovable"))
        self.state.data["settings"] = self.project.common()
        self.state.save("Record the common starting point", base)
        return verdicts

    # --- worktrees

    def worktree(self, side):
        return Git(self.project.work / side)

    def _clear(self, side, keep=True):
        """Removes a worktree of the bridge. What was not committed there is kept as a patch."""
        git, _ = self.project.side(side)
        folder = self.project.work / side
        if folder.exists():
            worktree = Git(folder)
            if keep and worktree.is_root() and not worktree.is_clean():
                worktree("add", "-A")
                patch = self._log(side, "patch")
                patch.write_text(worktree("diff", "--cached", "--binary", "HEAD"), encoding="utf-8", errors="surrogateescape")
                self.note(f"what was not committed in {folder} is kept as {patch}")
            if git.run("worktree", "remove", "--force", str(folder)).returncode:
                shutil.rmtree(folder)
        # When the folder is gone, git still knows it. "git worktree prune" would also forget worktrees of the developer that are
        # only out of reach at this moment, on a drive or in a container.
        for known in (git.folder() / "worktrees").glob("*/gitdir"):
            if Path(known.read_text(encoding="utf-8", errors="surrogateescape").strip()).parent == folder:
                shutil.rmtree(known.parent)

    def _open_worktree(self, side, *what):
        self._clear(side)
        git, _ = self.project.side(side)
        git("worktree", "add", "-q", "--no-track", *what) if "-b" in what else git("worktree", "add", "-q", *what)
        return self.worktree(side)

    @staticmethod
    def _has_marks(file):
        return file.is_file() and not file.is_symlink() and re.search(rb"^(<{7,}|>{7,}) ", file.read_bytes(), re.M) is not None

    def _to_decide(self, worktree, conflicts):
        """What goes into the record about a conflict: which files, and whether git could mark the places."""
        return {path: self._has_marks(worktree.path / path) for path in conflicts}

    def _settled(self, worktree, deciding):
        """Nothing is left to decide in a worktree. Files that were edited by hand are staged."""
        left = worktree.unmerged()
        marked = [path for path in sorted({*left, *deciding}) if self._has_marks(worktree.path / path)]
        if marked:
            raise Undecided(f"these files still have places to decide, marked with <<<<<<<, in {worktree.path}:\n{some(marked)}")
        silent = [path for path in left if not deciding.get(path)]
        if silent:
            raise Undecided(f"nothing is decided about these files yet. They have no marks, because one side deleted or moved them, or because they are no text. In {worktree.path}, `git add FILE` keeps what is there, and `git rm FILE` deletes it:\n{some(silent)}")
        for path in left:
            worktree("add", "-A", "--", path) if (worktree.path / path).exists() or (worktree.path / path).is_symlink() else worktree("rm", "-q", "--cached", "--", path)

    def _advice(self, side, conflicts):
        lines = []
        for path in conflicts:
            name = Path(path).name
            if name in LOCKFILES:
                keep = "--ours" if side == "production" else "--theirs"
                lines.append(f"  {path}: never merge it. Settle package.json, take production's file (git checkout {keep} -- {path}), then run {LOCKFILES[name]}")
        guarded = self.files.ask_first(conflicts)
        if guarded:
            lines.append(f"  Ask the developer before settling: {', '.join(sorted(guarded))}")
        return ("\n" + "\n".join(lines)) if lines else ""

    def _log(self, label, kind="log"):
        folder = self.project.work / "logs"
        folder.mkdir(exist_ok=True)
        return folder / f"{label}-{time.strftime('%Y%m%d-%H%M%S')}.{kind}"

    def _run_checks(self, side, folder, label):
        """Runs the project's own commands. Returns [(command, exit code)] and the log file."""
        log = self._log(label)
        results = []
        with open(log, "w", encoding="utf-8") as out:
            for command in self.project["checks"][side]:
                self.say(f"  $ {command}")
                out.write(f"$ {command}\n")
                out.flush()
                code = subprocess.run(command, shell=True, cwd=folder, stdout=out, stderr=subprocess.STDOUT).returncode
                results.append((command, code))
                if code:
                    break
        return results, log

    # --- production into Lovable main

    def ask_host(self, delivery):
        """What the host says about the request of a delivery now; None if there is none, or if it cannot be asked."""
        there, address = host.of(self.project), (delivery.get("review") or {}).get("url", "")
        if not there or not address.startswith("http") or not self.online:
            return None
        try:
            return there.view(address)
        except BridgeError as silent:
            self.note(f"the request cannot be asked now: {silent}")
            return None

    def _merged_already(self):
        """An import would ask about everything that a reviewer changed; `finish` knows what Lovable has delivered."""
        delivery = self.state.active()
        if not delivery or not delivery.get("review"):
            return
        how = "merged" if delivery["state"] == "merged" else self._came_in(delivery)
        if how != "merged":  # after a squash git can only guess
            says = self.ask_host(delivery)
            how = how if says is None else "merged" if says["state"] == "merged" else ""
        if how == "merged":
            raise Undecided(f"the request of “{delivery['name']}” is in production. Run: finish. That brings production in as well")
        if how:
            self.note(f"parts of “{delivery['name']}” are in production. If its request is merged, give this import up (import --abort) and run: review --merged, then finish")

    def _merged_after_all(self, production):
        """A delivery that was closed here, and whose request somebody merged later. Production has decided, so it is delivered."""
        for delivery in self.state.data["deliveries"]:
            if delivery["state"] in ("rejected", "abandoned") and delivery.get("sent") and not delivery.get("reverted") and self.project.production.is_ancestor(delivery["sent"], production):
                self.note(f"“{delivery['name']}” was closed as {delivery['state']}, but its request was merged after all. It is delivered now")
                base = None if delivery.get("removed") else self._with(self.state.base(), delivery["ranges"])[0]
                self.state.move(delivery, "done", "its request was merged after all", base=base, base_moved=True)

    def undone(self):
        """Files on Lovable main that are again what they were before an import. Somebody restored an older version there, or
        deleted what production had added, and no delivery covers it."""
        lovable, here = self.project.lovable, self.shared("lovable")
        open_ones = {path for paths in differences(self.state.base(), here) for path in paths}
        for delivery in self.state.data["deliveries"]:
            if open_ones and delivery["ranges"] and not delivery.get("base_moved") and not delivery["ranges"][0]["from"].startswith("tree:"):
                open_ones -= set(self.feature(delivery)[0])
        if not open_ones:
            return []
        there, found = lovable.entries(self.tip("lovable")), set()
        for entry in self.state.data["imports"]:
            if entry["commits"] and lovable.commit(entry["before"]):
                found |= {path for path, (old, new) in lovable.changes(entry["before"], entry["after"]).items() if path in open_ones and there.get(path) == old}
        return sorted(found)

    def _base_for(self, again):
        """The starting point, or for files that are brought in once more: what Lovable has of them now."""
        base, here = self.state.base(), self.shared("lovable") if again else {}
        for path in again:
            if path not in base and path not in here and path not in self.shared("production"):
                raise BridgeError(f"{path} is in neither repository, or never travels")
            base.pop(path, None)
            if path in here:
                base[path] = here[path]
        return base

    def _dropped(self, job, worktree):
        """What production changed and an import should have brought, but did not, although nobody was asked about it."""
        lovable, base, new = self.project.lovable, self._base_for(job.get("again", ())), self.shared("production", job["production"])
        self.files.carry(self.project.production, lovable, new)
        before, after = self.shared("lovable", job["lovable"]), self.shared("lovable", worktree.commit("HEAD"))
        expected, conflicts = self.files.combine(lovable, before, base, new)
        return sorted(path for path in {*before, *expected} - conflicts - set(job.get("deciding", {})) if expected.get(path) != before.get(path) == after.get(path))

    def _with(self, files, steps):
        """A set of files with steps of a feature added: (files, those that cannot be merged alone)."""
        unsure = set()
        for step in steps:
            files, more = self.files.combine(self.project.lovable, files, *self.range_files(step))
            unsure |= more
        return files, unsure

    def bring_in(self, go_on=False, checks=True, finishing=False, again=(), without=()):
        """The complete state of production's shared files into Lovable main. Lovable's own work stays."""
        self.look()
        lovable = self.project.lovable
        job = self.state.data.get("import")
        if job and not go_on:
            if not self.worktree("lovable").path.exists():
                raise Undecided(f"an import of production {short(job['production'])} is not finished, and its folder is not on this machine. Finish it where it was begun, or give it up: import --abort. What was settled there stays in that folder")
            raise Undecided(f"an import of production {short(job['production'])} is not finished; settle it in {self.project.work / 'lovable'}, then: import --continue (or: import --abort)")
        if go_on and not job:
            raise BridgeError("no import is waiting")
        if not job:
            production = self.tip("production")
            self.need_same_repositories()
            new = self.shared("production", production)
            if self._base_for(again) == new:
                self._clear("lovable")  # of a run that was interrupted after its last step
                undone = self.undone()
                if undone:
                    self.say(f"Production has nothing new ({short(production)}). But these files on Lovable main went back to what they were before an import, so what production changed is missing there:\n{some(undone)}\nTo bring it in once more: import --again {quoted(undone)}")
                else:
                    self.say(f"Lovable has everything from production ({short(production)}).")
                return False
            if not finishing and self.online:
                self._merged_already()
            self._merged_after_all(production)
            base = self._base_for(again)
            self.files.carry(self.project.production, lovable, new)
            start = self.tip("lovable")
            worktree = self._open_worktree("lovable", "--detach", str(self.project.work / "lovable"), start)
            job = {"production": production, "lovable": start, "when": now(), "committed": False, "again": list(again)}
            conflicts = self.files.put_on(worktree, base, new)
            if conflicts:
                self.state.data["import"] = {**job, "deciding": self._to_decide(worktree, conflicts)}
                self.state.save(f"Import of production {short(production)} waits for decisions")
                raise Undecided(f"production and Lovable changed the same places. Settle them in {worktree.path}, keep what both sides wanted:\n{some(conflicts, 40)}{self._advice('lovable', conflicts)}\nThen: lovable-git-bridge import --continue")
        worktree = self.worktree("lovable")
        if not worktree.path.exists():
            raise BridgeError(f"the folder {worktree.path} of the waiting import is gone; start again with: import --abort, then import")
        self._settled(worktree, job.get("deciding", {}))
        if worktree.commit("CHERRY_PICK_HEAD"):
            self._pick(job, worktree, "--continue")
        if not job["committed"]:
            job["committed"] = True
            if worktree.run("diff", "--cached", "--quiet").returncode:
                worktree("commit", "-q", "--no-verify", "-m", f"Bring in production up to {short(job['production'])}")
        if not worktree.is_clean():
            self._wait(job, "Import waits for a commit", f"{worktree.path} has changes that are not committed; commit them there, then: import --continue")
        head, theirs = lovable.entries(worktree.commit("HEAD")), self.project.production.entries(job["production"])
        never = sorted(path for path in self.files.stays(lovable.changes(job["lovable"], worktree.commit("HEAD"))) if path in theirs and head.get(path) == theirs[path])
        if never:
            self._wait(job, "Import waits, the rules changed", f"by the rules of now these files of production never travel, and this import brings them:\n{some(never)}\nBegin it again: import --abort, then import")
        dropped = [path for path in self._dropped(job, worktree) if path not in without]
        if dropped:
            self._wait(job, "Import waits, something is missing", f"production changed these files, and nothing of that is in {worktree.path}:\n{some(dropped)}\nIf somebody emptied the folder: import --abort, then import. If it is left out on purpose: import --continue --without {quoted(dropped)}")
        if checks and self.project["checks"]["lovable"] and worktree.commit("HEAD") != job["lovable"]:
            results, log = self._run_checks("lovable", worktree.path, "import")
            if results[-1][1]:
                self._wait(job, "Import waits, a check failed", f"“{results[-1][0]}” failed, see {log}. Correct it in {worktree.path}, commit there, then: import --continue")
        return self._publish_import(job, worktree)

    def _wait(self, job, message, question):
        self.state.data["import"] = job
        self.state.save(message)
        raise Undecided(question)

    def _on_top_of(self, job, worktree, tip):
        """Lovable main moved while an import was prepared. Its commits go on top of it, one by one. If one touches the same places,
        what was decided so far is one side of the new question."""
        commits = worktree("rev-list", "--reverse", f"{job['lovable']}..HEAD").split()
        worktree("checkout", "-q", "--detach", tip)
        job["lovable"] = tip
        self._pick(job, worktree, *commits)

    def _pick(self, job, worktree, *what):
        result = worktree.run("-c", "core.hooksPath=/dev/null", "cherry-pick", *what)
        while result.returncode:
            conflicts = worktree.unmerged()
            if conflicts:
                job["deciding"] = {**job.get("deciding", {}), **self._to_decide(worktree, conflicts)}
                self._wait(job, "Import waits, Lovable main moved in the same places", f"Lovable main moved while this import was prepared, in the same places. What was decided so far is one side of the question. Settle it once more in {worktree.path}:\n{some(conflicts, 40)}\nThen: lovable-git-bridge import --continue")
            if not worktree.commit("CHERRY_PICK_HEAD"):
                raise BridgeError(f"git could not apply the import in {worktree.path}: {(result.stderr or result.stdout).strip()[:300]}")
            result = worktree.run("cherry-pick", "--skip")  # nothing is left of this commit, Lovable main has the same already

    def _publish_import(self, job, worktree):
        lovable, settings = self.project.side("lovable")
        for _ in range(6):
            head, tip = worktree.commit("HEAD"), self.tip("lovable")
            if lovable.is_ancestor(head, tip):
                break  # nothing to push, or it was pushed before the last run was interrupted
            if not self.online:
                self._wait(job, "Import is ready, the push is missing", "the import is ready, and nothing is pushed while --offline is used. Later: lovable-git-bridge import --continue")
            if not lovable.is_ancestor(tip, head):
                self._on_top_of(job, worktree, tip)
                continue
            pushed = worktree.run("push", "-q", "--no-verify", settings["remote"], f"HEAD:refs/heads/{settings['branch']}")
            self._fetch("lovable")
            if pushed.returncode and self.tip("lovable") == tip:
                raise BridgeError(f"Lovable main cannot be pushed: {pushed.stderr.strip()[:400]}")
        else:
            raise BridgeError("Lovable main keeps moving; run the import again in a moment")
        commits = worktree("rev-list", "--reverse", f"{job['lovable']}..HEAD").split()
        new = self.shared("production", job["production"])
        before = self.state.base()
        after = worktree.commit("HEAD")
        self.state.data["import"] = None
        self.state.data["base"] = {"production": job["production"], "lovable": after, "how": "import", "when": now()}
        self.state.data["imports"] = [*self.state.data["imports"], {"when": now(), "production": job["production"], "before": job["lovable"], "after": after, "commits": commits}]
        self.state.save(f"Lovable has production {short(job['production'])}", new)
        self._clear("lovable")
        added, changed, deleted = differences(before, new)
        self.say(f"Lovable main {short(after)} has everything from production {short(job['production'])}: {len(added)} new, {len(changed)} changed, {len(deleted)} deleted file(s){'' if commits else ', all of them were there already'}.")
        if commits:
            self.say(some([*(f"new      {path}" for path in added), *(f"changed  {path}" for path in changed), *(f"deleted  {path}" for path in deleted)], 20))
        backend = sorted(self.files.matching(BACKEND, [*added, *changed, *deleted]))
        if backend and commits:
            self.say(f"Note: Lovable does not run migrations or deploy functions that arrive by git. Tell the developer about:\n{some(backend)}")
        self._follow("lovable")
        return bool(commits)

    def abort_import(self):
        self.state.refresh(self.online)
        job, worktree = self.state.data.get("import"), self.worktree("lovable")
        if not job:
            raise BridgeError("no import is waiting")
        if worktree.path.exists():
            if self.online:
                self._fetch("lovable")
            head = worktree.commit("HEAD")
            if head != job["lovable"] and self.project.lovable.is_ancestor(head, self.tip("lovable")):
                raise Undecided("this import is on Lovable main already, so it cannot be given up any more. To record it: import --continue")
        self.state.data["import"] = None
        self.state.save("Import given up")
        self._clear("lovable")
        self.say("The import was given up. Nothing was pushed.")

    def _follow(self, side):
        """Brings the developer's own clone up to date, only if it is clean and on this branch."""
        git, settings = self.project.side(side)
        if git.branch() != settings["branch"]:
            return
        if git.is_clean() and git.run("merge", "-q", "--ff-only", "--no-overwrite-ignore", self.project.tip_name(side)).returncode == 0:
            self.say(f"Your clone {git.path} has it too.")
        else:
            self.note(f"{git.path} was left as it is; pull there when it suits you")

    # --- one delivery

    def start(self, name, draft="", issue="", approval="", everything=False, again="", meant=()):
        self.look()
        base = self.state.base()
        self.need_same_repositories()
        busy = self.state.active()
        if busy:
            raise BridgeError(f"“{busy['name']}” is still in progress ({busy['state']}). One delivery at a time; finish it, or close it first")
        for old in self.state.data["deliveries"]:
            if draft and old["draft"] == draft and old["state"] != "abandoned":
                raise BridgeError(f"this draft was already delivered as “{old['name']}” ({old['state']}{', ' + old['review']['url'] if old.get('review') else ''})" + (f". To deliver it once more: start NAME --again {old['id']}" if old["state"] == "rejected" else ""))
        old = self._given_up(again) if again else None
        if everything:
            self._need_no_import()
            if self.shared("production") != base:
                raise Undecided("production has changes that Lovable does not have yet; run: import, then start again. So every decision is made once")
            undone = [path for path in self.undone() if path not in meant]
            if undone:
                raise Undecided(f"these files on Lovable main went back to what they were before an import: somebody restored an older version, or deleted them. Delivering everything would undo there what production changed:\n{some(undone)}\nTo bring production's version in once more: import --again {quoted(undone)}. If going back is meant: start NAME --everything --meant {quoted(undone)}")
            rest = self._without_rejected(base)
        delivery = {"id": f"{time.strftime('%Y%m%d')}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'delivery'}", "name": name, "draft": draft, "issue": issue, "approval": approval, "state": "open", "started": now(), "ranges": [], "steps": []}
        taken = {old["id"] for old in self.state.data["deliveries"]}
        while delivery["id"] in taken:
            delivery["id"] += "x"
        self.state.data["deliveries"].append(delivery)
        self.state.move(delivery, "open", "started")
        if everything:
            tip, tree = self.tip("lovable"), self.project.lovable.write_tree(rest, self.files.scratch)
            self.state.move(delivery, "accepted", f"everything on Lovable main up to {short(tip)}", start=tree, ranges=[{"from": f"tree:{tree}", "to": tip}], revision=tip)
        elif old:
            old["again"] = delivery["id"]
            self.state.move(delivery, "accepted", f"once more what was “{old['name']}”", ranges=[dict(step) for step in old["ranges"]], revision=old["revision"])
        else:
            loose = self.unexplained()
            if loose:
                self.note(f"these commits on Lovable main belong to no delivery. If this draft is one of them, it is accepted already: do not accept it again, but name it with: accepted --only COMMIT\n{some([self.line(entry) for entry in loose], 8)}")
        return delivery

    def _need_no_import(self):
        if self.state.data.get("import"):
            raise Undecided(f"an import is not finished; settle it in {self.project.work / 'lovable'}, then: import --continue")

    @staticmethod
    def line(entry):
        commit, who, day, subject, *_ = entry
        return f"{short(commit)}  {day}  {who}: {subject}"

    def _without_rejected(self, base):
        """Where “everything” begins: what production has, and what was rejected. So a rejected feature does not come along."""
        rest, mixed, names = base, set(), []
        for delivery in self.state.data["deliveries"]:
            if delivery["state"] != "rejected" or not delivery["ranges"] or delivery.get("removed") or delivery.get("again"):
                continue
            rest, unsure = self._with(rest, delivery["ranges"])
            mixed |= unsure
            names.append(f"{delivery['name']} --again {delivery['id']}")
        if not names:
            return base
        mixed |= self.files.combine(self.project.lovable, base, rest, self.shared("lovable"))[1]
        if mixed:
            raise Undecided(f"later work builds on what was rejected, and the two cannot be told apart in these files:\n{some(sorted(mixed))}\nDeliver what was rejected first, take it out of Lovable main (take-back ID), or name the commits that you want (start NAME, then accepted --only COMMIT …):\n{some(f'start {name}' for name in names)}")
        self.note(f"what was rejected is left out. To deliver it afterwards:\n{some(f'start {name}' for name in names)}")
        return rest

    def _given_up(self, delivery_id):
        """A delivery that was not merged, and whose feature is still on Lovable main."""
        delivery = next((entry for entry in self.state.data["deliveries"] if entry["id"] == delivery_id), None)
        if not delivery or delivery["state"] not in ("rejected", "abandoned") or not delivery["ranges"]:
            raise BridgeError(f"there is no rejected delivery {delivery_id} with a feature on Lovable main; `status` names them")
        if delivery.get("removed"):
            raise BridgeError("this feature was taken back from Lovable main")
        if delivery.get("again"):
            raise BridgeError(f"this feature went on as {delivery['again']}")
        return delivery

    def accepting(self, approval="", issue=""):
        """Fixes the starting point. Called right before the draft is accepted, so that a lost answer cannot hide it."""
        self.look()
        delivery = self.state.need_active("open", "accepting")
        if delivery["state"] == "accepting":
            raise Undecided(f"acceptance was already begun at Lovable main {short(delivery['lovable_before'])}. Do not accept again before you know the outcome: look at the draft in Lovable, then: accepted")
        self._need_no_import()
        production = self.tip("production")
        if self.shared("production", production) != self.state.base():
            raise Undecided(f"production has changes that Lovable does not have yet ({short(production)}); run: lovable-git-bridge import")
        approval, issue = approval or delivery["approval"], issue or delivery["issue"]
        if not approval:
            raise Undecided(f"no approval is recorded for “{delivery['name']}”. Accept only what the developer approved after a review of exactly this draft; then: accepting --approval “their words”. “Prepare”, “resume” and “go on” are no approval")
        if self.apart():
            self.note(self.apart())
        before = self.tip("lovable")
        self.state.move(delivery, "accepting", f"starting point: Lovable {short(before)}, production {short(production)}", lovable_before=before, production_before=production, approval=approval, issue=issue)
        return delivery

    def commits_since(self, since, until=None, whole=False):
        """What came to Lovable main after a revision, oldest first: [(commit, author, date, subject, by the bridge)].

        `whole` names the commits inside of merges too. Without it, a merge counts as one step."""
        until = until or self.tip("lovable")
        own = self.state.own_commits()
        lines = self.project.lovable("log", "--topo-order", "--reverse", "--format=%H%x1f%an%x1f%cs%x1f%s", *([] if whole else ["--first-parent"]), f"{since}..{until}").split("\n")
        return [(*line.split("\x1f"), line.split("\x1f")[0] in own) for line in lines if line]

    def _listed(self, since):
        steps = self._travelling(since)
        return "\n".join(f"  {short(commit)}  {day}  {who}: {subject}{'   (by the bridge)' if own else '   (inside a merge)' if commit not in steps else '' if steps[commit] else '   (nothing of it travels)'}" for commit, who, day, subject, own in self.commits_since(since, whole=True))

    def _steps(self, since, to, only):
        """The commits that are named, as steps between two states of Lovable main: (steps, commits). Those of the bridge stay out."""
        lovable, tip = self.project.lovable, self.tip("lovable")
        named = [self._known(name) for name in only] or [self._known(to)]
        for commit in named:
            if lovable.is_ancestor(commit, since):
                raise BridgeError(f"{short(commit)} was on Lovable main before {short(since)}, where this starts. If it belongs to it, name an older commit with --since")
            if not lovable.is_ancestor(commit, tip):
                raise BridgeError(f"{short(commit)} is not on Lovable main")
        everything = self.commits_since(since, whole=True)
        own = {commit for commit, *_, bridge in everything if bridge}
        line = [commit for commit, *_ in everything if commit in named] if only else [commit for commit, *_ in self.commits_since(since, named[0])]
        commits = [commit for commit in line if commit not in own]
        if not commits:
            raise BridgeError("only commits of the bridge itself are named")
        steps = []
        for commit in commits:
            before = lovable.commit(f"{commit}^1")
            if steps and steps[-1]["to"] == before:
                steps[-1]["to"] = commit
            elif before:
                steps.append({"from": before, "to": commit})
            else:
                raise BridgeError(f"{short(commit)} has no commit before it; it brings in another history")
        if not only and steps[0]["from"] != since and line[0] not in own and lovable.is_ancestor(since, named[0]):
            # Somebody merged main into work of their own. Their line does not begin at `since`, but both states are clear.
            if own & {commit for commit, *_ in self.commits_since(since, named[0], whole=True)}:
                raise BridgeError("somebody merged main into work of their own, and an import lies in between. Name the commits with --only")
            steps = [{"from": since, "to": named[0]}]
        return steps, commits

    def _tell_the_rest(self, since):
        """Names what came to Lovable main after `since` and belongs to no delivery."""
        new = {commit for commit, *_ in self.commits_since(since)}
        rest = [self.line(entry) for entry in self.unexplained() if entry[0] in new]
        if rest:
            self.note(f"{len(rest)} other commit(s) on Lovable main are not part of this. They stay for another delivery:\n{some(rest, 8)}")

    def corrections(self, delivery):
        """Newer commits on Lovable main that change files of this feature and belong to no delivery. Often one of them corrects it."""
        if not delivery["ranges"]:
            return []
        files, newer = set(self.feature(delivery)[0]), self._travelling(delivery["ranges"][-1]["to"])
        return [entry for entry in self.unexplained() if files & newer.get(entry[0], set())]

    def _tell_corrections(self, delivery):
        found = self.corrections(delivery)
        if found:
            self.note(f"newer commits on Lovable main change files of this feature, and are not part of it:\n{some([self.line(entry) for entry in found], 8)}\nIf one of them corrects this feature, add it after the commit: more --only COMMIT")

    def accepted(self, to="", only=(), since="", wait=0, by="mcp"):
        """Records which commits on Lovable main are the feature."""
        delivery = self.state.refresh(self.online).need_active("open", "accepting")
        since = since or delivery.get("lovable_before", "") or (self.state.data.get("first", "") if only else "")
        if not since:
            raise BridgeError("the starting point is not known, because acceptance did not begin here. Add --since with the last commit on Lovable main before the draft; `status` lists what no delivery covers")
        self._wait_for([since, to, *only], wait, anything_after="" if to or only else since)
        delivery, since = self.state.need_active("open", "accepting"), self._known(since)
        if not self.commits_since(since, whole=True):
            raise Undecided(f"nothing new is on Lovable main after {short(since)}. The draft is not accepted yet, or GitHub does not have it yet; look at the draft in Lovable, then try again with --wait 120")
        if not to and not only:
            raise Undecided(f"which of these commits belong to the draft? Compare them with the edits that Lovable lists for it, oldest first:\n{self._listed(since)}\nThen: accepted --to COMMIT (all up to it), or --only COMMIT COMMIT …")
        steps, commits = self._steps(since, to, only)
        self.state.move(delivery, "accepted", f"{len(commits)} commit(s) of the feature, up to {short(commits[-1])}, confirmed by {by}", ranges=steps, revision=commits[-1], confirmed_by=by)
        self._tell_the_rest(since)
        return delivery

    def _wait_for(self, names, wait, anything_after=""):
        """Lovable pushes a moment after it accepted. Waits for commits that it named, or for anything new, and reads both sides."""
        lovable, deadline = self.project.lovable, time.monotonic() + wait
        while True:
            self.look()
            tip = self.tip("lovable")
            missing = [name for name in names if name and not (lovable.commit(name) and lovable.is_ancestor(name, tip))]
            if not missing and (not anything_after or tip != lovable.commit(anything_after)):
                return
            if time.monotonic() >= deadline:
                break
            time.sleep(min(5, max(0.1, deadline - time.monotonic())))
        if missing:
            raise Undecided(f"{', '.join(short(name) for name in missing)} is not on GitHub yet, in {self.project['lovable']['branch']}. Try again with --wait 120, and compare the commit with what Lovable says")

    def _known(self, name):
        commit = self.project.lovable.commit(name)
        if not commit:
            raise BridgeError(f"Lovable's repository does not know {name}")
        return commit

    def range_files(self, step):
        """(old, new): the two sets of files that a range of the feature lies between."""
        if step["from"].startswith("tree:"):  # everything: what of production Lovable had at that moment
            return self.files.refilter(self.project.lovable.entries(step["from"][5:])), self.shared("lovable", step["to"])
        return self.shared("lovable", step["from"]), self.shared("lovable", step["to"])

    def feature(self, delivery):
        """What the feature changes: (paths that travel, paths that stay in Lovable)."""
        travels, stays = set(), set()
        for step in delivery["ranges"]:
            old, new = self.range_files(step)
            travels |= {path for paths in differences(old, new) for path in paths}
            if not step["from"].startswith("tree:"):
                names = [name for name in self.project.lovable("diff", "--name-only", "--no-renames", "-z", step["from"], step["to"]).split("\0") if name]
                stays |= self.files.stays(names)
        return sorted(travels), sorted(stays)

    def _carry(self, step):
        """Production's clone needs the files of a step. git throws them away some weeks later, so this is done each time."""
        for part in self.range_files(step):
            self.files.carry(self.project.lovable, self.project.production, part)

    def existing_branch(self, name):
        """The branch was made by hand already. From here on it is one like any other; `check` says what is different."""
        self.look()
        delivery = self.state.need_active("accepted")
        self.need_same_repositories()
        production, settings = self.project.side("production")
        self._no_private(name, "the name of the branch")
        self.need_own_branch(name)
        head, tip = production.commit(f"refs/heads/{name}"), self.tip("production")
        if not head:
            raise BridgeError(f"the production clone has no branch {name}")
        start = production.try_line("merge-base", head, tip)
        if not start:
            raise BridgeError(f"{name} does not come from production; it has another history")
        if start == head:
            raise BridgeError(f"{name} has no commit of its own. Let the bridge make a branch: branch NAME, with a new name")
        there = production.commit(f"refs/remotes/{settings['remote']}/{name}")
        if there:
            fork = production.line("merge-base", there, tip)
            changed = set(production.changes(fork, there))
            foreign = sorted(changed - set(self.feature(delivery)[0]) - self.files.stays(changed))
            if foreign or not changed:
                raise BridgeError(f"{name} is on the server, and it is no branch of this feature alone: " + (f"it holds work on\n{some(foreign)}\n" if foreign else "it holds nothing yet. ") + "What is pushed there needs no review. Let the bridge make a branch of its own: branch NAME")
        if production.branch() == name:
            raise BridgeError(f"{name} is checked out in {production.path}, and git allows that only once. Switch that clone to its main branch first, when nothing is open there")
        self._open_worktree("production", str(self.project.work / "production"), name)
        self.state.move(delivery, "on_branch", f"on {name}, made by hand from production {short(start)}", branch=name, production_start=start, applied=len(delivery["ranges"]))
        return delivery

    def branch(self, name="", go_on=False):
        """A branch from the newest production, with the feature on it and nothing else."""
        delivery = self.state.refresh(self.online).need_active(*(("resolving",) if go_on else ("accepted",)))
        production, settings = self.project.side("production")
        if not go_on:
            self.look()
            delivery = self.state.need_active("accepted")
            self.need_same_repositories()
            prefix = self.project["branch_prefix"]
            name = name or prefix + re.sub(r"^\d{8}-", "", delivery["id"])
            self._no_private(name, "the name of the branch")
            if production.run("check-ref-format", "--branch", name).returncode:
                raise BridgeError(f"{name} cannot be the name of a branch")
            mine, folder = production.commit(f"refs/heads/{name}"), self.worktree("production")
            if mine and production.is_ancestor(mine, self.tip("production")) and folder.path.exists() and folder.branch() == name:
                self._clear("production", keep=False)  # an earlier try was interrupted before there was a commit
                production("branch", "-q", "-D", name)
            if production.commit(f"refs/heads/{name}") or production.commit(f"refs/remotes/{settings['remote']}/{name}"):
                raise BridgeError(f"production already has a branch {name}; choose another name (or add --existing, if this branch was made by hand for this delivery)")
            start = self.tip("production")
            worktree = self._open_worktree("production", "-b", name, str(self.project.work / "production"), start)
            delivery.update(branch=name, production_start=start, applied=0)
        else:
            there = self.worktree("production").path.exists()
            worktree = self.production_tree(delivery)
            if there:
                self._settled(worktree, delivery.get("deciding", {}))
                delivery["applied"] += 1
        try:
            self._apply_ranges(delivery, worktree)
        except BaseException as problem:
            if not go_on and not isinstance(problem, Undecided):  # nothing is on the branch yet, so the next try can use its name
                self._clear("production")
                production.run("branch", "-q", "-D", name)
            raise
        self.state.move(delivery, "on_branch", f"on {delivery['branch']} from production {short(delivery['production_start'])}")
        self._tell_corrections(delivery)
        return delivery

    def need_own_branch(self, name):
        """The bridge never writes on a main branch of production."""
        production, settings = self.project.side("production")
        default = production.try_line("symbolic-ref", "-q", "--short", f"refs/remotes/{settings['remote']}/HEAD").split("/", 1)[-1]
        if name in (settings["branch"], default):
            raise BridgeError(f"{name} is a main branch of production; the bridge never writes on it. A delivery needs a branch of its own")

    def production_tree(self, delivery):
        """The folder with the branch. If somebody deleted it, everything that was committed is brought back."""
        worktree, production, name = self.worktree("production"), self.project.production, delivery["branch"]
        if worktree.path.exists():
            return worktree
        head = production.commit(f"refs/heads/{name}")
        if head and not production.is_ancestor(head, delivery["production_start"]):
            return self._open_worktree("production", str(worktree.path), name)
        self._clear("production")
        if head:
            production("branch", "-q", "-D", name)
        self.state.move(delivery, "accepted", "the folder of the branch was deleted before there was a commit")
        raise Undecided(f"{worktree.path} is gone, and nothing was committed there. Make the branch once more: branch {name}")

    def _apply_ranges(self, delivery, worktree):
        while delivery["applied"] < len(delivery["ranges"]):
            step = delivery["ranges"][delivery["applied"]]
            self._carry(step)
            conflicts = self.files.put_on(worktree, *self.range_files(step))
            if conflicts:
                self.state.move(delivery, "resolving", f"{len(conflicts)} file(s) to decide", deciding=self._to_decide(worktree, conflicts))
                raise Undecided(f"the feature and newer work in production touch the same places. Settle them in {worktree.path}, keep what both wanted, and production's own conventions:\n{some(conflicts, 40)}{self._advice('production', conflicts)}\nThen: lovable-git-bridge branch --continue")
            delivery["applied"] += 1

    def more(self, to="", only=(), since="", wait=0):
        """A correction that was made in Lovable after the branch exists goes onto the same branch."""
        self._wait_for([since, to, *only], wait)
        delivery = self.state.need_active("on_branch", "checked", "submitted")
        if (self.ask_host(delivery) or {}).get("state") == "merged":
            raise Undecided("the request is merged already. Run: finish. The correction then needs a delivery of its own")
        since = self._known(since or delivery["ranges"][-1]["to"])
        if not to and not only:
            if not self.commits_since(since, whole=True):
                raise Undecided(f"nothing new is on Lovable main after {short(since)}")
            raise Undecided(f"which of these commits belong to the correction? Oldest first:\n{self._listed(since)}\nThen: more --to COMMIT (all up to it), or --only COMMIT COMMIT …")
        steps, commits = self._steps(since, to, only)
        production, settings = self.project.side("production")
        worktree = self.production_tree(delivery)
        if not worktree.is_clean():
            raise Undecided(f"commit what is in {worktree.path} first")
        remote = production.commit(f"refs/remotes/{settings['remote']}/{delivery['branch']}")
        if remote and worktree.run("merge", "-q", "--ff-only", remote).returncode and not production.is_ancestor(remote, worktree.commit("HEAD")):
            raise Undecided(f"a reviewer committed on {delivery['branch']}; merge {settings['remote']}/{delivery['branch']} in {worktree.path} first")
        delivery["ranges"] += steps
        self._apply_ranges(delivery, worktree)
        self.state.move(delivery, "on_branch", f"correction up to {short(commits[-1])}", revision=commits[-1])
        self._tell_the_rest(since)
        return delivery

    def _no_private(self, text, where):
        for pattern in ["lovable-git-bridge", *self.project.private]:
            if re.search(pattern, text, re.I):
                raise BridgeError(f"{where} says something that must stay out of production (it matches “{pattern}”): {text.strip()[:200]}")

    def check(self):
        """Looks at the branch, then runs the checks of the project on it."""
        self.state.refresh(self.online)
        delivery = self.state.need_active("on_branch", "checked", "submitted")
        production = self.project.production
        worktree = self.production_tree(delivery)
        if not worktree.is_clean():
            raise Undecided(f"commit the feature in {worktree.path} first, with a message in the style of this repository")
        head, start = worktree.commit("HEAD"), delivery["production_start"]
        if head == start:
            raise Undecided(f"{delivery['branch']} has no commit yet; commit the feature in {worktree.path}")
        if not production.is_ancestor(start, head):
            raise BridgeError(f"{delivery['branch']} does not start from production {short(start)} any more")
        fork = production.line("merge-base", head, self.tip("production"))
        names = [name for name in production("diff", "--name-only", "--no-renames", "-z", fork, head).split("\0") if name]
        before, after = production.entries(fork), production.entries(head)
        stay = self.files.stays(names)
        never = sorted(path for path in stay if path not in before) or sorted(self.files.secrets(stay))
        if never:
            raise BridgeError(f"the branch holds files that never go to production this way; take them out:\n{some(never)}")
        if stay:
            self.note(f"the branch changes files that belong to production alone. The feature cannot have brought that, so it is right only if you did it on purpose:\n{some(sorted(stay))}")
        new = {path: entry for path, entry in after.items() if path in names}
        words = self.files.private_words(production, [before], new)
        if words:
            hint = "\nIf a file with a block of Lovable has another name now, the bridge has to know it: project set NAME blocks …" if any("lovable:" in word.lower() for word in words) else ""
            raise BridgeError(f"these lines must stay out of production:\n{some(words)}{hint}")
        self._no_private(production("log", "--format=%B", f"{fork}..{head}"), "a commit message")
        self._clean_history(delivery, fork)
        named = self.files.lines_with(["lovable"], production, [before], new)
        if named:
            self.note(f"these new lines name Lovable. Is that meant for production?\n{some(named, 8)}")
        travels, _ = self.feature(delivery)
        beyond = sorted(set(names) - set(travels) - stay)
        if beyond:
            self.note(f"the branch also changes files that the feature did not change in Lovable. Right after a rename, a decision or a review; explain them:\n{some(beyond)}")
        other = self._not_as_in_lovable(delivery, before, after)
        if other:
            self.note(f"these files are not as the feature has them. Right after a decision or a review; otherwise something is missing. After the merge, production's version comes back to Lovable:\n{some(other)}")
        self._tell_corrections(delivery)
        results, log = self._run_checks("production", worktree.path, delivery["id"])
        if not worktree.is_clean():
            self.say(f"Note: the checks changed files in {worktree.path}; look at them:\n{some(worktree('status', '--porcelain').splitlines())}")
        passed = all(code == 0 for _, code in results)
        record = {"when": now(), "revision": head, "results": [list(result) for result in results], "log": log.name}
        state = "on_branch" if not passed else "submitted" if delivery.get("review") and not self.unsent(delivery) else "checked"
        self.state.move(delivery, state, "checks passed" if passed else f"“{results[-1][0]}” failed", checks=record)
        if not passed:
            raise Undecided(f"“{results[-1][0]}” failed, see {log}. Correct it in {worktree.path}, commit, then: check")
        return delivery, names

    def unsent(self, delivery):
        """Commits on the branch that are only on this machine."""
        production, settings = self.project.side("production")
        branch = delivery.get("branch", "")
        head = production.commit(f"refs/heads/{branch}") if branch else ""
        sent = [production.commit(f"refs/remotes/{settings['remote']}/{branch}"), delivery.get("sent"), self.tip("production")]
        return production("rev-list", "--topo-order", "--reverse", head, *(f"^{commit}" for commit in sent if commit)).split() if head else []

    def _clean_history(self, delivery, fork):
        """What single commits add would stay in production's history, also when a later one takes it out again."""
        production, found = self.project.production, []
        for commit in self.unsent(delivery):
            olds = [production.entries(parent) for parent in production.line("rev-list", "--parents", "-n1", commit).split()[1:]]
            new = {path: entry for path, entry in production.entries(commit).items() if all(old.get(path) != entry for old in olds)}
            stay = self.files.stays(new)
            never = [f"{path}: never goes to production" for path in sorted(stay) if not any(path in old for old in olds) or path in self.files.secrets(stay)]
            found += [f"{short(commit)}  {what}" for what in [*never, *self.files.private_words(production, olds, new)]]
        if found:
            _, settings = self.project.side("production")
            start = production.commit(f"refs/remotes/{settings['remote']}/{delivery['branch']}") or fork
            raise BridgeError(f"earlier commits on this branch hold what must stay out of production, and it would stay in the history:\n{some(found)}\nNobody has these commits yet, so make them anew: git reset --soft {start} in {self.project.work / 'production'}, commit once more, then: check")

    def _not_as_in_lovable(self, delivery, before, after):
        """Files of the feature that look different on the branch, although git could merge them without a question."""
        expected, unsure = before, set()
        for step in delivery["ranges"]:
            self._carry(step)
            expected, more = self.files.combine(self.project.production, expected, *self.range_files(step))
            unsure |= more
        return [path for path in self.feature(delivery)[0] if path not in unsure and expected.get(path) != after.get(path)]

    # --- for status

    def undelivered(self):
        """Files on Lovable main that differ from what production is known to have."""
        return [path for paths in differences(self.state.base(), self.shared("lovable")) for path in paths]

    def unexplained(self):
        """Commits on Lovable main, since the project was connected, that belong to no import and no delivery."""
        first = self.state.data.get("first", "")
        line = self.commits_since(first) if first else []
        place, covered = {entry[0]: number for number, entry in enumerate(line)}, set()
        for step in (step for delivery in self.state.data["deliveries"] for step in delivery["ranges"]):
            if step["to"] not in place:
                continue  # from before that time, or inside a merge
            if step["from"] in place:
                covered |= set(range(place[step["from"]] + 1, place[step["to"]] + 1))
            elif step["from"] == first or step["from"].startswith("tree:"):  # "everything" ends the search for older ones
                covered |= set(range(place[step["to"]] + 1))
            else:
                covered |= {place[commit] for commit, *_ in self.commits_since(step["from"], step["to"]) if commit in place}
        loose = [entry for number, entry in enumerate(line) if not entry[-1] and number not in covered]
        travelling = self._travelling(first) if loose else {}
        return [entry for entry in loose if travelling[entry[0]]]

    def _travelling(self, since):
        """commit -> the files that travel, of those it changed. Lovable often commits only its own plans."""
        out = self.project.lovable("log", "--first-parent", "--diff-merges=first-parent", "--no-renames", "--name-only", "-z", "--format=%x1e%H", f"{since}..{self.tip('lovable')}")
        named = {part[:40]: {name for name in part[40:].lstrip("\0\n").split("\0") if name} for part in out.split("\x1e") if part}
        stay = self.files.stays({name for names in named.values() for name in names})
        return {commit: names - stay for commit, names in named.items()}


__all__ = ["Bridge", "GitError", "CLOSED", "short", "some"]
