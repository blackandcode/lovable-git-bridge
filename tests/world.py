"""Two practice repositories with unrelated histories, a Lovable that accepts drafts, colleagues, and stand-ins for the
tools of GitHub and GitLab that really merge. Nothing outside a temporary folder is touched."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOCK = "<!-- LOVABLE:BEGIN -->\nmanaged by Lovable\n<!-- LOVABLE:END -->\n\n"
APP = {
    "src/customers.tsx": "\n".join(["export function Customers() {", "  const page = 0;", "  // rows", "  const rows = load(page);", "  // view", "  return table(rows);", "}", ""]),
    "src/api.ts": "export const load = (page) => fetchRows(page);\n",
    "src/layout.tsx": "\n".join(f"// layout line {number}" for number in range(1, 13)) + "\n",
    "package.json": '{\n  "name": "acme-app",\n  "dependencies": {\n    "react": "19.0.0"\n  },\n  "scripts": {\n    "test": "true"\n  }\n}\n',
    "docs/guide.md": "\n".join(["# Guide", "", "First part.", "", "Second part.", "", "Third part.", ""]),
    "AGENTS.md": "# Rules\n\nrule 1\n\nrule 2\n\nrule 3\n",
}

FAKE_GH = r'''#!/usr/bin/env python3
"""gh for one practice repository: keeps its pull requests in a file, and merges for real."""
import json, os, subprocess, sys, tempfile
store, args = os.environ["FAKE_STORE"], sys.argv[1:]
data = json.load(open(store)) if os.path.exists(store) else {"requests": [], "rules": {"approvals": 0}}
option = lambda name, default="": args[args.index(name) + 1] if name in args else default
def git(*parts, cwd=None): return subprocess.run(["git", *parts], cwd=cwd or os.environ["FAKE_BARE"], check=True, capture_output=True, text=True).stdout.strip()
def view(r):
    r["headRefOid"] = git("rev-parse", "refs/heads/" + r["head"]) if r["state"] == "OPEN" else r["headRefOid"]
    blocked = data["rules"]["approvals"] and not r["approved"]
    if r["state"] == "OPEN": git("update-ref", f"refs/pull/{r['number']}/head", r["headRefOid"])
    if r["state"] == "OPEN" and r["auto"] and not blocked: merge(r, r["auto"]); blocked = False
    return {"url": r["url"], "number": r["number"], "state": r["state"], "isDraft": r["draft"], "mergeCommit": {"oid": r["merged"]} if r["merged"] else None, "mergeStateStatus": "BLOCKED" if blocked else "UNSTABLE" if data["rules"].get("running") else "CLEAN", "reviewDecision": "REVIEW_REQUIRED" if blocked else "", "statusCheckRollup": [{"name": name, "status": "IN_PROGRESS"} for name in data["rules"].get("running", [])], "autoMergeRequest": {"m": r["auto"]} if r["auto"] and r["state"] == "OPEN" else None, "headRefOid": r["headRefOid"]}
def merge(r, method):
    with tempfile.TemporaryDirectory() as folder:
        git("clone", "-q", os.environ["FAKE_BARE"], folder); git("checkout", "-q", r["base"], cwd=folder)
        if method == "squash": git("merge", "-q", "--squash", "origin/" + r["head"], cwd=folder); git("commit", "-q", "--allow-empty", "-m", r["title"], cwd=folder)
        else: git("merge", "-q", "--no-ff", "-m", "Merge " + r["head"], "origin/" + r["head"], cwd=folder)
        git("push", "-q", "origin", r["base"], cwd=folder); r["merged"] = git("rev-parse", "HEAD", cwd=folder)
    r["state"] = "MERGED"; git("update-ref", "-d", "refs/heads/" + r["head"])
find = lambda url: next(r for r in data["requests"] if r["url"] == url)
if args[:2] == ["auth", "status"]: sys.exit("not logged in" if data["rules"].get("signed out") else 0)
elif args[:2] == ["pr", "list"]: print(json.dumps([{key: view(r)[key] for key in ("url", "number", "state", "headRefOid")} for r in reversed(data["requests"]) if r["head"] == option("--head")]))
elif args[:2] == ["pr", "create"]:
    number = len(data["requests"]) + 1
    data["requests"].append({"url": f"https://github.com/acme/app/pull/{number}", "number": number, "state": "OPEN", "head": option("--head"), "base": option("--base"), "title": option("--title"), "body": sys.stdin.read(), "draft": "--draft" in args, "approved": False, "auto": "", "merged": "", "headRefOid": ""})
    print(data["requests"][-1]["url"])
elif args[:2] == ["pr", "edit"]:
    r = find(args[2]); r["title"] = option("--title", r["title"]); r["body"] = sys.stdin.read() if "--body-file" in args else r["body"]
elif args[:2] == ["pr", "view"]: print(json.dumps(view(find(args[2]))))
elif args[:2] == ["pr", "close"]: find(args[2])["state"] = "CLOSED"
elif args[:2] == ["pr", "merge"]:
    r = find(args[2]); method = "squash" if "--squash" in args else "merge"
    if "--auto" in args: r["auto"] = method
    elif data["rules"]["approvals"] and not r["approved"]: sys.exit("the base branch policy prohibits the merge")
    else: merge(r, method)
elif args[0] == "api": print(json.dumps({"allow_merge_commit": data["rules"].get("merge", True), "allow_squash_merge": True, "allow_rebase_merge": False}))
else: sys.exit("fake gh does not know: " + " ".join(args))
json.dump(data, open(store, "w"), indent=1)
'''
FAKE_GLAB = r'''#!/usr/bin/env python3
"""glab api for one practice repository."""
import json, os, re, subprocess, sys, tempfile
from urllib.parse import unquote
store, args = os.environ["FAKE_STORE"], sys.argv[1:]
data = json.load(open(store)) if os.path.exists(store) else {"requests": [], "rules": {"approvals": 0}}
assert args[args.index("--hostname") + 1] == "gitlab.example.com", args
if args[:2] == ["auth", "status"]: sys.exit(0)
assert args[0] == "api", args
def git(*parts, cwd=None): return subprocess.run(["git", *parts], cwd=cwd or os.environ["FAKE_BARE"], check=True, capture_output=True, text=True).stdout.strip()
method, path = args[args.index("--method") + 1], next(a for a in args if a.startswith("projects/"))
fields = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a in ("-f", "-F"))
rest = path.split("/merge_requests", 1)[1]; assert path.startswith("projects/acme%2Fapp/"), path
def view(r):
    blocked = data["rules"]["approvals"] and not r["approved"]
    if r["state"] == "opened": r["sha"] = git("rev-parse", "refs/heads/" + r["source"]); git("update-ref", f"refs/merge-requests/{r['iid']}/head", r["sha"])
    if r["state"] == "opened" and r["auto"] and not blocked: merge(r)
    return {"iid": r["iid"], "web_url": r["url"], "state": r["state"], "detailed_merge_status": "not_approved" if blocked else "mergeable", "merge_commit_sha": r["merged"] if not r["squash"] else None, "squash_commit_sha": r["merged"] if r["squash"] else None, "sha": r["sha"], "merge_when_pipeline_succeeds": bool(r["auto"]), "head_pipeline": None}
def merge(r):
    with tempfile.TemporaryDirectory() as folder:
        git("clone", "-q", os.environ["FAKE_BARE"], folder); git("checkout", "-q", r["target"], cwd=folder)
        if r["squash"]: git("merge", "-q", "--squash", "origin/" + r["source"], cwd=folder); git("commit", "-q", "--allow-empty", "-m", r["title"], cwd=folder)
        else: git("merge", "-q", "--no-ff", "-m", "Merge", "origin/" + r["source"], cwd=folder)
        git("push", "-q", "origin", r["target"], cwd=folder); r["merged"] = git("rev-parse", "HEAD", cwd=folder)
    r["state"] = "merged"; git("update-ref", "-d", "refs/heads/" + r["source"])
if method == "GET" and rest.startswith("?"):
    source = unquote(re.search("source_branch=([^&]+)", rest)[1]); out = [view(r) for r in reversed(data["requests"]) if r["source"] == source]
elif method == "GET": out = view(data["requests"][int(rest[1:]) - 1])
elif method == "POST":
    number = len(data["requests"]) + 1
    r = {"iid": number, "url": f"https://gitlab.example.com/acme/app/-/merge_requests/{number}", "state": "opened", "source": fields["source_branch"], "target": fields["target_branch"], "title": fields["title"], "body": fields["description"], "approved": False, "auto": False, "merged": "", "squash": False, "sha": ""}
    data["requests"].append(r); out = view(r)
elif method == "PUT" and not rest.endswith("/merge"):
    r = data["requests"][int(rest[1:]) - 1]; r["state"] = "closed" if fields.get("state_event") == "close" else r["state"]; r["title"] = fields.get("title", r["title"]); r["body"] = fields.get("description", r["body"]); out = view(r)
elif method == "PUT":
    r = data["requests"][int(rest.split("/")[1]) - 1]; r["squash"] = fields.get("squash") == "true"
    if fields.get("merge_when_pipeline_succeeds") == "true": r["auto"] = True
    elif data["rules"]["approvals"] and not r["approved"]: sys.exit("405 Method Not Allowed")
    else: merge(r)
    out = view(r)
print(json.dumps(out)); json.dump(data, open(store, "w"), indent=1)
'''


class World:
    """acme: a Lovable project on GitHub, and a production repository on GitHub or GitLab."""

    def __init__(self, host="github", share=True, root=None, connect=True):
        """`root` is a folder that stays; if it holds such a world already, it is opened again."""
        self.root, self.host, self.drafts = Path(root or tempfile.mkdtemp(prefix="bridge-test-")).resolve(), host, {}
        self.home, self.tools, self.config = self.root / "home", self.root / "tools", self.root / "gitconfig"
        self.env = {**{key: value for key, value in os.environ.items() if not key.startswith("GIT_")}, "GIT_CONFIG_GLOBAL": str(self.config), "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_TERMINAL_PROMPT": "0", "LOVABLE_GIT_BRIDGE_HOME": str(self.home / "bridge"), "HOME": str(self.home), "PATH": f"{self.tools}:{os.environ['PATH']}", "FAKE_STORE": str(self.root / "requests.json"), "FAKE_BARE": str(self.root / "production.git")}
        if self.home.exists():
            return
        self.home.mkdir(parents=True), self.tools.mkdir()
        for name, text in (("gh", FAKE_GH), ("glab", FAKE_GLAB)):
            (self.tools / name).write_text(text)
            (self.tools / name).chmod(0o755)
        address = {"github": "https://github.com/acme/app.git", "gitlab": "https://gitlab.example.com/acme/app.git", "none": "https://code.example.org/acme/app.git"}[host]
        self.config.write_text(f'[user]\n name = Dana\n email = dana@example.com\n[init]\n defaultBranch = main\n[url "{self.root}/production.git"]\n insteadOf = {address}\n[url "{self.root}/github.git"]\n insteadOf = https://github.com/acme/lovable-app.git\n')
        for bare in ("production.git", "github.git"):
            self.git(self.root, "init", "-q", "--bare", bare)
        # two histories that have nothing in common
        for name, bare, extra in (("colleague", address, {".github/workflows/ci.yml": "on: push\n", "Dockerfile": "FROM node\n", ".gitignore": "node_modules\n"}), ("cloud", "https://github.com/acme/lovable-app.git", {".lovable/plan.md": "plan\n", ".gitignore": "node_modules\ndist\n"})):
            self.git(self.root, "init", "-q", name)
            self.git(self.root / name, "remote", "add", "origin", bare)
            files = {**APP, **extra}
            if name == "cloud":
                files["AGENTS.md"] = BLOCK + files["AGENTS.md"]
            self.write(name, files)
            self.commit(name, f"{name}: first version")
            self.git(self.root / name, "push", "-q", "-u", "origin", "main")
        self.git(self.root / "cloud", "config", "user.name", "lovable-dev[bot]")
        self.git(self.root / "colleague", "config", "user.name", "Colleague")
        self.git(self.root, "clone", "-q", "https://github.com/acme/lovable-app.git", "lovable")
        self.git(self.root, "clone", "-q", address, "production")
        self.first = {"lovable": self.head("github.git"), "production": self.head("production.git")}
        if connect:
            self.bridge("project", "add", "acme", "--lovable", self.root / "lovable", "--production", self.root / "production", "--set", f"share={'true' if share else 'false'}", "--set", 'checks.production=["test -f src/customers.tsx"]')
            self.bridge("adopt")

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # --- plain tools

    def git(self, folder, *args, ok=(0,)):
        result = subprocess.run(["git", *map(str, args)], cwd=folder, env=self.env, capture_output=True, text=True)
        if result.returncode not in ok:
            raise AssertionError(f"git {' '.join(map(str, args))} in {folder}: {result.stdout}{result.stderr}")
        return result.stdout.strip()

    def write(self, name, files):
        for path, text in files.items():
            file = self.root / name / path
            if text is None:
                file.unlink()
            else:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)

    def commit(self, name, message):
        self.git(self.root / name, "add", "-A")
        self.git(self.root / name, "commit", "-q", "--allow-empty", "-m", message)

    def head(self, bare, branch="main"):
        return self.git(self.root / bare, "rev-parse", f"refs/heads/{branch}")

    def read(self, bare, path, branch="main"):
        result = subprocess.run(["git", "show", f"refs/heads/{branch}:{path}"], cwd=self.root / bare, env=self.env, capture_output=True, text=True)
        return result.stdout if result.returncode == 0 else None

    def bridge(self, *args, code=0, folder="lovable", input=None, env=None):
        result = subprocess.run([str(ROOT / "bin/lovable-git-bridge"), *map(str, args)], cwd=self.root / folder, env={**self.env, **(env or {})}, capture_output=True, text=True, errors="surrogateescape", input=input)
        out = result.stdout + result.stderr
        if code is not None and result.returncode != code:
            raise AssertionError(f"lovable-git-bridge {' '.join(map(str, args))}: exit {result.returncode} instead of {code}\n{out}")
        return out

    def python(self, code):
        """Runs code with the library of the bridge, in the world's own environment."""
        result = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT / 'lib')!r}); sys.dont_write_bytecode = True\n{textwrap.dedent(code)}"], cwd=self.root / "lovable", env=self.env, capture_output=True, text=True)
        return result.stdout + result.stderr

    @property
    def work(self):
        return self.home / "bridge/work/acme"

    # --- people

    def production_changes(self, files, message="Colleague: work"):
        """A colleague's own merged request."""
        folder = self.root / "colleague"
        self.git(folder, "pull", "-q", "--ff-only")
        self.write("colleague", files)
        self.commit("colleague", message)
        self.git(folder, "push", "-q")

    def edit(self, side, path, old, new):
        """Production or Lovable text with one replacement."""
        text = self.read({"production": "production.git", "lovable": "github.git"}[side], path)
        assert old in text, f"{old!r} is not in {path} of {side}"
        return {path: text.replace(old, new)}

    def draft(self, name, files):
        """Built in Lovable on the main of now. It is not in git before it is accepted."""
        cloud = self.root / "cloud"
        self.git(cloud, "fetch", "-q")
        self.git(cloud, "checkout", "-q", "--detach", "origin/main")
        self.write("cloud", files)
        self.commit("cloud", f"{name}")
        self.drafts[name] = self.git(cloud, "rev-parse", "HEAD")

    def accept(self, name):
        """Lovable brings the draft up to date with main and adds its edits, as its own commits."""
        cloud = self.root / "cloud"
        self.git(cloud, "fetch", "-q")
        self.git(cloud, "checkout", "-q", "-B", "main", "origin/main")
        self.git(cloud, "cherry-pick", self.drafts.pop(name))
        self.git(cloud, "push", "-q", "origin", "main")
        return self.head("github.git")

    def accept_with_a_merge(self, name, *more):
        """Lovable could also merge the draft: its edits stay commits of their own, on a line beside main. Returns all of them."""
        cloud, edits = self.root / "cloud", [self.drafts.pop(name)]
        self.git(cloud, "checkout", "-q", "--detach", edits[0])
        for files in more:
            self.write("cloud", files)
            self.commit("cloud", f"{name}, one more edit")
            edits.append(self.git(cloud, "rev-parse", "HEAD"))
        self.git(cloud, "fetch", "-q")
        self.git(cloud, "checkout", "-q", "-B", "main", "origin/main")
        self.git(cloud, "merge", "-q", "--no-ff", "-m", f"Accept {name}", edits[-1])
        self.git(cloud, "push", "-q", "origin", "main")
        return [*edits, self.head("github.git")]

    def teammate_pulls_and_pushes(self, files, before):
        """Work that started at an older commit, a "git pull" that merges, a push: main is now the second parent."""
        folder = self.root / "teammate"
        self.git(self.root, "clone", "-q", "https://github.com/acme/lovable-app.git", "teammate")
        self.git(folder, "checkout", "-q", "-B", "main", before)
        self.write("teammate", files)
        self.commit("teammate", "Teammate: work of my own")
        self.git(folder, "merge", "-q", "--no-ff", "-m", "Merge branch main of github.com", "origin/main")
        self.git(folder, "push", "-q", "origin", "main")

    def lovable_push(self, files, message="Developer: a push"):
        self.draft(message, files)
        return self.accept(message)

    def reviewer(self, branch, files, message="Review"):
        folder = self.root / "colleague"
        self.git(folder, "fetch", "-q")
        self.git(folder, "checkout", "-q", "-B", branch, f"origin/{branch}")
        self.write("colleague", files)
        self.commit("colleague", message)
        self.git(folder, "push", "-q", "origin", branch)
        self.git(folder, "checkout", "-q", "main")

    def requests(self):
        store = self.root / "requests.json"
        return json.loads(store.read_text())["requests"] if store.exists() else []

    def rules(self, **rules):
        store = self.root / "requests.json"
        data = json.loads(store.read_text()) if store.exists() else {"requests": [], "rules": {"approvals": 0}}
        data["rules"].update(rules)
        store.write_text(json.dumps(data))

    def merge_request(self, squash=False):
        """Somebody else merges the newest request on GitHub."""
        subprocess.run([str(self.tools / "gh"), "pr", "merge", self.requests()[-1]["url"], "--squash" if squash else "--merge"], env=self.env, check=True, capture_output=True)

    def approve(self, number):
        store = self.root / "requests.json"
        data = json.loads(store.read_text())
        data["requests"][number - 1]["approved"] = True
        store.write_text(json.dumps(data))

    # --- the usual way through

    def commit_feature(self, message="Add the feature"):
        self.git(self.work / "production", "commit", "-q", "-m", message)

    def deliver(self, name, branch, merge="now"):
        """Everything from the start to the open or merged request, without a surprise on the way."""
        self.bridge("start", name, "--draft", f"id-{name}", "--approval", "I reviewed it, accept it")
        self.bridge("import")
        self.bridge("accepting")
        self.accept(name)
        revision = self.head("github.git")
        self.bridge("accepted", "--to", revision)
        self.bridge("branch", branch)
        self.commit_feature(name)
        self.bridge("check")
        return self.bridge("submit", "--title", name, "--body-file", "-", "--merge", merge, input="What it does.\n")

    def request_files(self, number):
        """Files that a request changed in production."""
        merged = self.requests()[number - 1]["merged"]
        return sorted(self.git(self.root / "production.git", "diff", "--name-only", "--no-renames", f"{merged}^1", merged).splitlines())


def text(value):
    return textwrap.dedent(value).lstrip("\n")
