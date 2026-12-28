"""The delivery record of a project.

It is kept as git objects in the Lovable repository, under a name that belongs to no branch, so it survives a restart, a
new machine and the plugin itself. Every change is a commit on top of the one before: nothing is overwritten, and when two
machines write at the same time, the second push is refused instead of winning.
"""
import contextlib
import json
import time

from . import BridgeError
from .git import GitError

try:
    import fcntl
except ImportError:  # Windows without WSL
    fcntl = None

REF = "refs/lovable-git-bridge/state"
SEEN = "refs/lovable-git-bridge/origin"
OPEN = ("open", "accepting", "accepted", "resolving", "on_branch", "checked", "submitted", "merged")
CLOSED = ("done", "rejected", "abandoned")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class State:
    def __init__(self, project, files, note):
        self.project, self.git, self.files, self.note = project, project.lovable, files, note
        self.commit, self.data, self.online, self.split = "", None, True, ""

    @contextlib.contextmanager
    def only_me(self):
        """One command at a time that changes this project on this machine."""
        with open(self.project.work / "lock", "w") as handle:
            if fcntl:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as busy:
                    raise BridgeError(f"another lovable-git-bridge command is working on {self.project.name}; wait for it") from busy
            self.files.tidy()
            yield

    def read(self, commit=None):
        self.commit = commit or self.git.commit(REF)
        if not self.commit:
            self.data = {"schema": 1, "project": self.project.name, "base": None, "imports": [], "deliveries": []}
        else:
            self.data = json.loads(self.git("show", f"{self.commit}:state.json"))
            if self.data["schema"] != 1:
                raise BridgeError("the delivery record was written by a newer version of the bridge; update the plugin")
        self.project.recorded = self.data.get("settings") or {}
        return self

    def refresh(self, online=True):
        """Reads the record, together with what another machine wrote."""
        self.online = online
        self.read()
        if not (self.project["share"] and online):
            return self
        remote = self.project["lovable"]["remote"]
        listed = self.git.run("ls-remote", remote, REF, timeout=60)
        if listed.returncode:
            self.note("the shared delivery record cannot be read now; this is the state known on this machine")
            return self
        if not listed.stdout.strip():
            return self
        self.git("fetch", "-q", "--no-tags", "--no-write-fetch-head", remote, f"+{REF}:{SEEN}")
        theirs = self.git.commit(SEEN)
        if theirs == self.commit:
            return self
        if not self.commit or self.git.is_ancestor(self.commit, theirs):
            self.git("update-ref", REF, theirs, self.commit or "0" * 40)
            return self.read(theirs)
        if self.git.is_ancestor(theirs, self.commit):
            self._send()  # the last push from here did not arrive
            return self
        self.split = theirs
        raise BridgeError(f"two machines changed the delivery record of {self.project.name} without knowing of each other. Compare `git log {REF}` (this machine) and `git log {SEEN}` (the shared one) in {self.git.path}, then keep one of them: lovable-git-bridge record mine, or: record theirs. Tell the other developer")

    def keep(self, which):
        """Two records that do not know of each other become one again. The other one stays in its history."""
        self.split = ""
        try:
            self.refresh()
        except BridgeError:
            if not self.split:
                raise
        if not self.split:
            raise BridgeError("there is only one record, nothing has to be decided")
        mine = self.git.commit(REF)
        commit = self.split if which == "theirs" else self.git.line("commit-tree", self.git.tree(mine), "-p", mine, "-p", self.split, "-m", "Keep the record of this machine", env=_author(self.git))
        self.git("update-ref", REF, commit, mine)
        self.read(commit)
        self._send()

    def _send(self):
        if not self.project["share"]:
            return
        later = "it is kept on this machine, and sent with the next command that reaches the remote"
        if not self.online:
            self.note(f"the delivery record is not shared while --offline is used; {later}")
            return
        remote = self.project["lovable"]["remote"]
        result = self.git.run("push", "-q", "--no-verify", remote, f"{REF}:{REF}")
        if result.returncode:  # servers word it differently when another one was faster, so what is there now decides
            there = self.git.try_line("ls-remote", remote, REF).split("\t")[0]
            if there and not (self.git.commit(there) and self.git.is_ancestor(there, self.git.commit(REF))):
                raise BridgeError("another machine changed the delivery record in this moment; run the command again")
        if "[remote rejected]" in result.stderr:
            self.note(f"the server does not take the delivery record, so it stays on this machine:\n{result.stderr.strip()[:300]}\nIf that is how it should be: lovable-git-bridge project set {self.project.name} share false")
        elif result.returncode:
            self.note(f"the delivery record could not be shared now; {later}")

    def save(self, message, base=None, start=""):
        """`base` is a new set of files that Lovable main is known to have from production. `start` is a tree that a delivery
        begins with; it stays reachable through this commit."""
        self.data["project"] = self.project.name  # it can have another name now
        self._keep_small()
        blob = self.git.write_blob((json.dumps(self.data, indent=1, ensure_ascii=False) + "\n").encode("utf-8", "surrogateescape"))
        tree = self.git.write_tree(base, self.files.scratch) if base is not None else self.base_tree()
        if self.data["base"] is not None and not tree:
            raise BridgeError(f"the starting point cannot be read in {self.git.path} at this moment; nothing is written. Run the command again")
        lines = f"100644 blob {blob}\tstate.json\n" + (f"040000 tree {tree}\tbase\n" if tree else "") + (f"040000 tree {start}\tstart\n" if start else "")
        whole = self.git.line("mktree", input=lines)
        commit = self.git.line("commit-tree", whole, *(("-p", self.commit) if self.commit else ()), "-m", message, env=_author(self.git))
        before = self.commit
        self.git("update-ref", "-m", message, REF, commit, before or "0" * 40)
        self.commit = commit
        try:
            self._send()
        except BridgeError:
            self.git("update-ref", REF, before, commit) if before else self.git("update-ref", "-d", REF, commit)
            raise

    def _keep_small(self):
        """The record is written with every step. Details of old work are in the commits of the record, `git log` finds them."""
        older, self.data["imports"] = self.data["imports"][:-50], self.data["imports"][-50:]
        if older:
            self.data["older"] = [*self.data.get("older", []), *(commit for entry in older for commit in entry["commits"])]
        for delivery in [delivery for delivery in self.data["deliveries"] if delivery["state"] in CLOSED][:-20]:
            for detail in ("steps", "checks", "pushes"):
                delivery.pop(detail, None)

    def own_commits(self):
        """Every commit that the bridge itself made on Lovable main."""
        return {commit for entry in self.data["imports"] for commit in entry["commits"]} | set(self.data.get("older", [])) | {delivery["removed"] for delivery in self.data["deliveries"] if delivery.get("removed")}

    # --- the base: what of production Lovable main is known to contain

    def base_tree(self):
        return self.git.try_line("rev-parse", "-q", "--verify", f"{self.commit}:base") if self.commit else ""

    def base(self):
        if self.data["base"] is None:
            raise BridgeError(f"no common starting point is recorded for {self.project.name} yet; run: lovable-git-bridge compare, then adopt")
        tree = self.base_tree()
        return self.files.refilter(self.git.entries(tree)) if tree else {}

    # --- deliveries

    def active(self):
        """The one delivery that is in progress, or None."""
        found = [delivery for delivery in self.data["deliveries"] if delivery["state"] in OPEN]
        return found[-1] if found else None

    def need_active(self, *states):
        delivery = self.active()
        if not delivery:
            raise BridgeError("no delivery is in progress")
        if states and delivery["state"] not in states:
            raise BridgeError(f"the delivery “{delivery['name']}” is in the state {delivery['state']}, and this needs: {' or '.join(states)}")
        return delivery

    def move(self, delivery, state, message, base=None, start="", **facts):
        if not any(entry is delivery for entry in self.data["deliveries"]):
            raise AssertionError("this delivery was read before the record was read again")  # its changes would be lost
        delivery.update(facts)
        delivery["state"] = state
        delivery.setdefault("steps", []).append({"when": now(), "state": state, "what": message})
        self.save(f"{delivery['name']}: {message}", base, start)


def _author(git):
    """The record names who worked. A machine without a git identity still gets a record."""
    try:
        git.line("var", "GIT_AUTHOR_IDENT")
        return {}
    except GitError:
        return {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER") for field, value in (("NAME", "lovable-git-bridge"), ("EMAIL", "bridge@localhost"))}


__all__ = ["State", "REF", "OPEN", "CLOSED", "now"]
