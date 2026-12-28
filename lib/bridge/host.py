"""Pull requests on GitHub (gh) and merge requests on GitLab (glab)."""
import json
import re
import shutil
import subprocess
from urllib.parse import quote

from . import BridgeError


def parse(url):
    """(host, path) of a remote address, or None for a folder on this machine."""
    found = re.fullmatch(r"(?:https?|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?", url)
    if found:
        return found[1], found[2]
    found = re.fullmatch(r"ssh://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?", url) or re.fullmatch(r"(?:[^@/]+@)?([^/:]+):(?!//)(.+?)(?:\.git)?/?", url)
    return (_real_name(found[1]), found[2]) if found else None


def _real_name(name):
    """People with several accounts give a server other names in ~/.ssh/config."""
    if not shutil.which("ssh"):
        return name
    known = subprocess.run(["ssh", "-G", "--", name], capture_output=True, text=True).stdout
    found = re.search(r"^hostname (\S+)$", known, re.M)
    return found[1] if found else name


def of(project):
    """The host of the production repository, or None when requests are opened by hand."""
    git, settings = project.side("production")
    address = parse(git.remote_url(settings["remote"]))
    kind = settings["host"] or ("github" if address and "github" in address[0] else "gitlab" if address and "gitlab" in address[0] else "")
    if not address or kind not in ("github", "gitlab"):
        return None
    tool = {"github": "gh", "gitlab": "glab"}[kind]
    if not shutil.which(tool):
        return None
    return {"github": GitHub, "gitlab": GitLab}[kind](project, *address)


class Host:
    """find() returns every request of a branch, newest first: url, state (open, merged, closed) and head, its newest commit."""

    tool, word, heads = "", "request", ""

    def __init__(self, project, server, path):
        self.project, self.server, self.path = project, server, path
        self.method = project["production"]["merge"]

    def call(self, *args, input=None):
        try:
            result = subprocess.run([self.tool, *args], input=input, capture_output=True, text=True, timeout=120, cwd=self.project.production.path)
        except subprocess.TimeoutExpired as late:
            raise BridgeError(f"{self.server} did not answer") from late
        if result.returncode:
            raise BridgeError(f"{self.tool} {' '.join(args[:3])}: {(result.stderr or result.stdout).strip()[:600]}")
        return result.stdout

    def signed_in(self):
        try:
            return subprocess.run([self.tool, "auth", "status", "--hostname", self.server], capture_output=True, timeout=30).returncode == 0
        except subprocess.TimeoutExpired:
            return False


class GitHub(Host):
    tool, word, heads = "gh", "pull request", "refs/pull/{}/head"
    FIELDS = "url,number,state,isDraft,mergeCommit,mergeStateStatus,reviewDecision,statusCheckRollup,autoMergeRequest,headRefOid"

    @property
    def repo(self):
        return self.path if self.server == "github.com" else f"{self.server}/{self.path}"

    def find(self, branch):
        found = json.loads(self.call("pr", "list", "--repo", self.repo, "--head", branch, "--state", "all", "--json", "url,number,state,headRefOid"))
        return [{"url": one["url"], "number": one["number"], "state": one["state"].lower(), "head": one["headRefOid"]} for one in found]

    def create(self, branch, target, title, body, draft):
        said = self.call("pr", "create", "--repo", self.repo, "--head", branch, "--base", target, "--title", title, "--body-file", "-", *(["--draft"] if draft else []), input=body)
        address = re.search(r"https?://\S+/pull/\d+", said)
        return self.view(address[0] if address else self.find(branch)[0]["url"])

    def update(self, review, title, body):
        self.call("pr", "edit", review["url"], *(["--title", title] if title else []), *(["--body-file", "-"] if body else []), input=body)

    def close(self, review):
        self.call("pr", "close", review["url"])

    def view(self, url):
        data = json.loads(self.call("pr", "view", url, "--json", self.FIELDS))
        waiting = []
        if data["isDraft"]:
            waiting.append("it is a draft")
        if data["reviewDecision"] in ("REVIEW_REQUIRED", "CHANGES_REQUESTED"):
            waiting.append({"REVIEW_REQUIRED": "a review is required", "CHANGES_REQUESTED": "a reviewer requested changes"}[data["reviewDecision"]])
        checks = data["statusCheckRollup"] or []
        failed = [check.get("name") or check.get("context") for check in checks if (check.get("conclusion") or check.get("state")) in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED")]
        running = [check.get("name") or check.get("context") for check in checks if (check.get("status") or check.get("state")) in ("QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "EXPECTED")]
        waiting += [f"failed: {', '.join(failed)}"] if failed else []
        waiting += [f"running: {', '.join(running)}"] if running else []
        if data["mergeStateStatus"] == "DIRTY":
            waiting.append("it has conflicts with the target branch")
        if data["mergeStateStatus"] == "BEHIND":
            waiting.append("the branch must be brought up to date first")
        clean = data["mergeStateStatus"] in ("CLEAN", "HAS_HOOKS", "UNSTABLE")
        if not clean and not waiting:
            waiting.append(f"GitHub says {data['mergeStateStatus'].lower()}")
        waiting = waiting if data["state"] == "OPEN" else []
        return {"url": data["url"], "number": data["number"], "state": data["state"].lower(), "revision": (data["mergeCommit"] or {}).get("oid", ""), "waiting": waiting, "auto": bool(data["autoMergeRequest"]), "head": data["headRefOid"], "clean": clean}

    def merge(self, review, when_ready):
        method = self.method
        if method == "any":
            allowed = json.loads(self.call("api", f"repos/{self.path}", *(["--hostname", self.server] if self.server != "github.com" else [])))
            method = next((name for name, key in (("merge", "allow_merge_commit"), ("squash", "allow_squash_merge"), ("rebase", "allow_rebase_merge")) if allowed.get(key)), "merge")
        if when_ready and review["clean"] and review["waiting"]:
            raise BridgeError(f"nothing that is required is missing, but {'; '.join(review['waiting'])}. Try again later, or merge without waiting: --merge now")
        auto = [] if review["clean"] or not when_ready else ["--auto"]
        self.call("pr", "merge", review["url"], f"--{method}", "--match-head-commit", review["head"], *auto)


class GitLab(Host):
    tool, word, heads = "glab", "merge request", "refs/merge-requests/{}/head"
    STATES = {"opened": "open", "locked": "open"}

    def api(self, method, rest, **fields):
        typed = [part for key, value in fields.items() for part in (("-F" if isinstance(value, bool) else "-f"), f"{key}={str(value).lower() if isinstance(value, bool) else value}")]
        return json.loads(self.call("api", "--hostname", self.server, "--method", method, f"projects/{quote(self.path, safe='')}/merge_requests{rest}", *typed) or "null")

    def find(self, branch):
        found = self.api("GET", f"?source_branch={quote(branch, safe='')}&order_by=created_at&sort=desc")
        return [{"url": one["web_url"], "number": one["iid"], "state": self.STATES.get(one["state"], one["state"]), "head": one.get("sha") or ""} for one in found]

    def create(self, branch, target, title, body, draft):
        made = self.api("POST", "", source_branch=branch, target_branch=target, title=f"Draft: {title}" if draft else title, description=body)
        return self.view(made["iid"])

    def update(self, review, title, body):
        self.api("PUT", f"/{review['number']}", **({"title": title} if title else {}), **({"description": body} if body else {}))

    def close(self, review):
        self.api("PUT", f"/{review['number']}", state_event="close")

    def view(self, which):
        number = str(which).rstrip("/").rsplit("/", 1)[-1]
        data = self.api("GET", f"/{number}")
        status = data.get("detailed_merge_status") or data.get("merge_status") or ""
        words = {"not_approved": "an approval is required", "draft_status": "it is a draft", "discussions_not_resolved": "discussions are open", "ci_must_pass": "the pipeline must pass", "ci_still_running": "the pipeline is running", "conflict": "it has conflicts with the target branch", "broken_status": "it has conflicts with the target branch", "need_rebase": "the branch must be brought up to date first", "requested_changes": "a reviewer requested changes", "external_status_checks": "external checks must pass", "checking": "GitLab is still checking it", "unchecked": "GitLab has not checked it yet", "preparing": "GitLab is still preparing it"}
        clean = status in ("mergeable", "can_be_merged")
        waiting = [] if clean else [words.get(status, f"GitLab says {status}")]
        pipeline = (data.get("head_pipeline") or {}).get("status")
        if pipeline == "failed":
            waiting.append("the pipeline failed")
        state = self.STATES.get(data["state"], data["state"])
        merged = data.get("merge_commit_sha") or data.get("squash_commit_sha") or data.get("sha") or ""  # the last one after a fast-forward
        return {"url": data["web_url"], "number": data["iid"], "state": state, "revision": merged if state == "merged" else "", "waiting": waiting if state == "open" else [], "auto": bool(data.get("merge_when_pipeline_succeeds")), "head": data.get("sha", ""), "clean": clean}

    def merge(self, review, when_ready):
        fields = {"sha": review["head"]}
        if self.method in ("merge", "squash"):
            fields["squash"] = self.method == "squash"
        if when_ready and not review["clean"]:
            fields["merge_when_pipeline_succeeds"] = fields["auto_merge"] = True  # its name before and after GitLab 17.11
        self.api("PUT", f"/{review['number']}/merge", **fields)
