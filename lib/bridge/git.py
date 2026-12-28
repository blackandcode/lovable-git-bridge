"""Runs git. Every call is independent of the caller's environment and of settings that change the output."""
import os
import re
import subprocess
from pathlib import Path

from . import BridgeError

# Inside a hook or an alias git points these at another repository, and "git -C" would follow them.
_FOREIGN = [name for name in os.environ if name.startswith("GIT_") and name not in ("GIT_SSH", "GIT_SSH_COMMAND", "GIT_ASKPASS", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "GIT_EXEC_PATH", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE")]
_SETTINGS = [part for setting in (
    "core.quotePath=false", "color.ui=false", "log.showSignature=false", "log.showRoot=true", "log.diffMerges=separate", "advice.detachedHead=false",
    "merge.renames=true", "merge.directoryRenames=false", "merge.conflictStyle=merge", "rerere.enabled=false",
    "push.followTags=false", "push.recurseSubmodules=no", "fetch.recurseSubmodules=false", "submodule.recurse=false",
) for part in ("-c", setting)]
GONE = "gone"


class GitError(BridgeError):
    def __init__(self, args, result):
        self.result = result
        text = (result.stderr or result.stdout or "").strip()
        super().__init__(f"git {' '.join(args[:4])} failed: {text}")


class Git:
    """One repository, or one of its worktrees."""

    def __init__(self, path):
        self.path = Path(path)

    def run(self, *args, input=None, env=None, timeout=300):
        environment = {name: value for name, value in os.environ.items() if name not in _FOREIGN}
        environment.update({"LC_ALL": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", **(env or {})})
        try:
            return subprocess.run(["git", *_SETTINGS, *args], cwd=self.path, env=environment, input=input, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", timeout=timeout)
        except subprocess.TimeoutExpired as late:
            raise BridgeError(f"git {' '.join(args[:3])} did not answer within {timeout} seconds") from late
        except FileNotFoundError as missing:
            raise BridgeError(f"{self.path} does not exist" if not self.path.exists() else "git is not installed") from missing

    def __call__(self, *args, input=None, env=None, ok=(0,), timeout=300):
        result = self.run(*args, input=input, env=env, timeout=timeout)
        if result.returncode not in ok:
            raise GitError(args, result)
        return result.stdout

    def line(self, *args, **options):
        return self(*args, **options).strip()

    def try_line(self, *args):
        result = self.run(*args)
        return result.stdout.strip() if result.returncode == 0 else ""

    # --- facts

    def is_root(self):
        top = self.try_line("rev-parse", "--show-toplevel")
        return bool(top) and Path(top).resolve() == self.path.resolve()

    def commit(self, name):
        """The full id of a commit, or "" when the repository does not know it."""
        return self.try_line("rev-parse", "-q", "--verify", f"{name}^{{commit}}")

    def tree(self, name):
        return self.line("rev-parse", f"{name}^{{tree}}")

    def is_ancestor(self, older, newer):
        return self.run("merge-base", "--is-ancestor", older, newer).returncode == 0

    def branch(self):
        return self.try_line("branch", "--show-current")

    def is_clean(self):
        return not self("status", "--porcelain", "--untracked-files=all")

    def remote_url(self, remote):
        """As it is written in the configuration, before git replaces parts of it (url.<x>.insteadOf)."""
        return self.try_line("config", "--get", f"remote.{remote}.url")

    def folder(self):
        return Path(self.line("rev-parse", "--path-format=absolute", "--git-common-dir"))

    def entries(self, tree):
        """path -> (mode, blob) of every file in a tree. Submodules are left out, they do not travel."""
        found = {}
        for item in self("ls-tree", "-r", "-z", "--full-tree", tree).split("\0"):
            if item:
                meta, path = item.split("\t", 1)
                mode, kind, blob = meta.split()
                if kind == "blob":
                    found[path] = (mode, blob)
        return found

    def renames(self, old, new, scratch):
        """New name -> older name, between two sets of files. As git sees it when it merges: half of the text is the same."""
        trees = (self.write_tree(files, scratch) for files in (old, new))
        parts = self("diff-tree", "-r", "-M", "--diff-filter=R", "--name-status", "-z", *trees).split("\0")
        return {parts[at + 2]: parts[at + 1] for at in range(0, len(parts) - 2, 3)}

    def hunks(self, old, new):
        """Where two blobs differ: [(from, to, from, to)], in lines counted from 0, each `to` not included."""
        found = []
        for match in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", self("diff", "-U0", "--text", "--no-ext-diff", "--no-textconv", old, new), re.M):
            start, count, there, many = (int(match[1]), int(match[2] or 1), int(match[3]), int(match[4] or 1))
            start, there = start - (count > 0), there - (many > 0)
            found.append((start, start + count, there, there + many))
        return found

    def changes(self, old, new):
        """path -> (entry before, entry after) of every file that differs between two commits. None: it is not there."""
        parts, found = self("diff-tree", "-r", "--raw", "--no-renames", "--no-abbrev", "-z", old, new).split("\0"), {}
        for meta, path in zip(parts[::2], parts[1::2]):
            mode, after, blob, there, _ = meta[1:].split()
            found[path] = (None if mode == "000000" else (mode, blob)), (None if after == "000000" else (after, there))
        return found

    def unmerged(self):
        return sorted({item.split("\t", 1)[1] for item in self("ls-files", "--unmerged", "-z").split("\0") if item})

    # --- objects

    def blob(self, blob):
        result = subprocess.run(["git", "cat-file", "blob", blob], cwd=self.path, capture_output=True)
        if result.returncode:
            raise BridgeError(f"{self.path} does not hold the object {blob}")
        return result.stdout

    def write_blob(self, data):
        result = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.path, input=data, capture_output=True)
        if result.returncode:
            raise BridgeError(f"git cannot write into {self.path}: {result.stderr.decode(errors='replace').strip()}")
        return result.stdout.decode().strip()

    def write_tree(self, entries, scratch):
        """A tree from path -> (mode, blob), made in an index of its own."""
        index = Path(scratch) / f"index-{os.getpid()}-{abs(hash(frozenset(entries.items())))}"
        env = {"GIT_INDEX_FILE": str(index)}
        try:
            self("read-tree", "--empty", env=env)
            self("update-index", "-z", "--index-info", input="".join(f"{mode} {blob}\t{path}\0" for path, (mode, blob) in entries.items()), env=env)
            return self.line("write-tree", env=env)
        finally:
            index.unlink(missing_ok=True)

    def bare_commit(self, tree, *parents, message="lovable-git-bridge: shared files"):
        """A commit that belongs to no branch. It carries files between repositories without any history."""
        who = {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER") for field, value in (("NAME", "lovable-git-bridge"), ("EMAIL", "bridge@localhost"), ("DATE", "1700000000 +0000"))}
        return self.line("commit-tree", tree, *(part for parent in parents for part in ("-p", parent)), "-m", message, env=who)


def version():
    found = re.search(r"(\d+)\.(\d+)", Git(".").line("--version"))
    return (int(found[1]), int(found[2])) if found else (0, 0)
