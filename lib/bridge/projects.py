"""The list of connected projects. It lives outside the plugin folder, which Claude Code replaces on every update."""
import json
import os
import re
import shutil
from pathlib import Path

from . import BridgeError
from .git import Git

SCHEMA = 1
SECRETS = """
.env
.env.*
!.env.example
!.env.*.example
.envrc
.dev.vars*
.npmrc
.netrc
*.pem
*.key
*.p12
*.pfx
id_rsa*
id_ed25519*
*service-account*.json
"""
# Never carried, in either direction. The rules of a .gitignore, the last match wins.
NEVER = """
# Lovable's own settings and plans
/.lovable/

# Each side keeps its own
/.gitignore
/.github/
/.gitlab/
/.gitlab-ci.yml
/.circleci/
/Jenkinsfile
/azure-pipelines.yml
/Dockerfile
/.dockerignore

# Personal settings of editors and agents
/CLAUDE.md
*.local.md
.claude
.cursor
.codex
.gemini
.vscode
.idea
.mcp.json
.DS_Store

# Installed, generated or built
node_modules/
dist/
.output/
*.tsbuildinfo
*.log

# Secrets
""" + SECRETS.lstrip()
DEFAULTS = {
    "lovable": {"path": "", "remote": "origin", "branch": "main", "project_id": "", "url": ""},
    "production": {"path": "", "remote": "origin", "branch": "main", "host": "", "merge": "any"},
    "never": [],  # more rules, after the built-in ones
    "blocks": {"AGENTS.md": ["<!-- LOVABLE:BEGIN -->", "<!-- LOVABLE:END -->"]},  # a part that stays in Lovable, in a file that travels
    "private": [],  # regular expressions; a text that matches never reaches production
    "ask_first": [],  # files whose conflicts are never settled without the developer, as .gitignore rules
    "notes": {},  # path -> what to keep in mind when a delivery touches it
    "checks": {"lovable": [], "production": []},  # commands, run one after the other
    "branch_prefix": "feature/",
    "share": True,  # keep the delivery record on the Lovable remote too, for other machines and developers
}
GROUPS = ("lovable", "production", "checks")  # settings with settings of their own


def home():
    return Path(os.environ.get("LOVABLE_GIT_BRIDGE_HOME") or Path.home() / ".lovable-git-bridge").expanduser()


def _need_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise BridgeError(f"a project name has small letters, digits and dashes: {name}")


def _merged(defaults, given, where=""):
    unknown = set(given) - set(defaults)
    if unknown:
        raise BridgeError(f"unknown setting: {where}{sorted(unknown)[0]}")
    result = {}
    for key, default in defaults.items():
        value = given.get(key, default)
        if key in GROUPS and not where and isinstance(value, dict):
            value = _merged(default, value, f"{where}{key}.")
        elif type(value) is not type(default):
            raise BridgeError(f"{where}{key} must be a {type(default).__name__}")
        result[key] = value
    return result


class Project:
    def __init__(self, name, settings):
        self.name = name
        self.settings = _merged(DEFAULTS, settings)
        self.recorded = {}  # the settings in the record of the project; another machine may have stricter ones
        self.lovable = Git(Path(self.settings["lovable"]["path"]).expanduser())
        self.production = Git(Path(self.settings["production"]["path"]).expanduser())

    def __getitem__(self, key):
        return self.settings[key]

    def side(self, side):
        return (self.lovable, self.settings["lovable"]) if side == "lovable" else (self.production, self.settings["production"])

    def tip_name(self, side):
        _, settings = self.side(side)
        return f"refs/remotes/{settings['remote']}/{settings['branch']}"

    def rules(self):
        """Lists of rules for what never travels. A file stays when one of them names it: the stricter machine wins."""
        lists = [self.settings["never"]]
        if self.recorded.get("never", lists[0]) != lists[0]:
            lists.append(self.recorded["never"])
        return [NEVER + "\n" + "\n".join(own) + "\n" for own in lists]

    @property
    def private(self):
        return list(dict.fromkeys([*self.settings["private"], *self.recorded.get("private", [])]))

    @property
    def blocks(self):
        return {**self.recorded.get("blocks", {}), **self.settings["blocks"]}

    def common(self):
        """The settings that hold on every machine: everything but folders, names of remotes and `share`."""
        common = json.loads(json.dumps(self.settings))
        del common["lovable"]["path"], common["lovable"]["remote"], common["production"]["path"], common["production"]["remote"], common["share"]
        return common

    def differs_from(self, recorded):
        """The settings that are not as the record of the project has them."""
        names = []
        for key, value in self.common().items():
            if key in GROUPS:
                names += [f"{key}.{part}" for part in value if part in recorded.get(key, {}) and recorded[key][part] != value[part]]
            elif key in recorded and recorded[key] != value:
                names.append(key)
        return names

    @property
    def work(self):
        folder = home() / "work" / self.name
        folder.mkdir(parents=True, exist_ok=True)
        return folder


class Projects:
    def __init__(self):
        self.file = home() / "projects.json"
        self.all = {}
        if self.file.exists():
            try:
                data = json.loads(self.file.read_text(encoding="utf-8"))
            except ValueError as broken:
                raise BridgeError(f"{self.file} is not valid JSON: {broken}") from broken
            if data.get("schema") != SCHEMA:
                raise BridgeError(f"{self.file} was written by another version of the bridge (schema {data.get('schema')})")
            self.all = data["projects"]

    def save(self):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        fresh = self.file.with_suffix(".new")
        fresh.write_text(json.dumps({"schema": SCHEMA, "projects": self.all}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(fresh, self.file)

    def checked(self, name, settings):
        """The project with these settings, if everything about it is right. Nothing is saved."""
        _need_name(name)
        project = Project(name, settings)
        check(project)
        for other, theirs in self.all.items():
            if other != name and Path(theirs["lovable"]["path"]).resolve() == project.lovable.path.resolve():
                raise BridgeError(f"{project.lovable.path} already belongs to the project {other}")
        return project

    def put(self, name, settings):
        project = self.checked(name, settings)
        self.all[name] = settings
        self.save()
        return project

    def rename(self, project, name):
        """Another name, on this machine. The folder that the bridge works in moves along, with everything that is open there."""
        _need_name(name)
        if name in self.all:
            raise BridgeError(f"a project is already called {name}")
        folders = home() / "work"
        old, new = folders / project.name, folders / name
        open_ones = [side for side in ("lovable", "production") if (old / side).exists()]
        for side in open_ones:
            if not project.side(side)[0].path.is_dir():
                raise BridgeError(f"work is open in {old / side}, and {project.side(side)[0].path} is not there; correct {side}.path first")
        if new.exists() and (open_ones or (old / "logs").exists()):
            raise BridgeError(f"{new} is in the way; look at what is in it, and move or delete it first")
        if new.exists():  # it moved before, and then the machine was switched off
            shutil.rmtree(old, ignore_errors=True)
        elif old.exists():
            os.replace(old, new)
        for side in ("lovable", "production"):
            if (new / side).exists():
                project.side(side)[0]("worktree", "repair", str(new / side))
        self.all = {name if known == project.name else known: settings for known, settings in self.all.items()}
        self.save()

    def get(self, name=None, folder=None):
        """By name, or by the repository that the command is started in."""
        if name:
            if name not in self.all:
                raise BridgeError(f"there is no project {name}; known: {', '.join(self.all) or 'none'}")
            return Project(name, self.all[name])
        here = Git(folder or Path.cwd())
        work, inside = (home() / "work").resolve(), here.path.resolve()
        if work in inside.parents and inside.relative_to(work).parts[0] in self.all:
            return self.get(inside.relative_to(work).parts[0])
        if here.try_line("rev-parse", "--show-toplevel"):
            common = here.folder().resolve()
            urls = {here.remote_url(remote) for remote in here("remote").split()} - {""}
            projects = [Project(*pair) for pair in self.all.items()]
            sides = [(project, side, *project.side(side)) for side in ("lovable", "production") for project in projects if project.side(side)[0].path.is_dir()]
            same = [(side, project) for project, side, git, _ in sides if git.folder().resolve() == common]
            alike = [(side, project) for project, side, git, mine in sides if git.remote_url(mine["remote"]) in urls]  # another clone of it
            for matches in (same, alike):
                found = [project for side, project in matches if side == matches[0][0]]
                if len(found) > 1:
                    raise BridgeError(f"this folder belongs to more than one project; add --project with one of: {', '.join(project.name for project in found)}")
                if found:
                    return found[0]
        if len(self.all) == 1:
            return Project(*next(iter(self.all.items())))
        if not self.all:
            raise BridgeError("no project is connected yet; start with: lovable-git-bridge project add")
        raise BridgeError(f"this folder belongs to no connected project; add --project with one of: {', '.join(self.all)}")


def check(project):
    """What can be checked without the network: both clones, their remotes and branches."""
    for side in ("lovable", "production"):
        git, settings = project.side(side)
        if not str(settings["path"]):
            raise BridgeError(f"the path of the {side} clone is missing")
        if not git.path.is_dir() or not git.is_root():
            raise BridgeError(f"{git.path} is not the top folder of a git repository")
        if git.line("rev-parse", "--is-shallow-repository") != "false":
            raise BridgeError(f"{git.path} is a shallow clone; the full history is needed (git fetch --unshallow)")
        if git.try_line("config", "--get", f"remote.{settings['remote']}.promisor") == "true":
            raise BridgeError(f"{git.path} is a partial clone (--filter); all files are needed, so clone it again without that")
        if not git.remote_url(settings["remote"]):
            raise BridgeError(f"{git.path} has no remote named {settings['remote']}")
        if not git.commit(project.tip_name(side)):
            raise BridgeError(f"{git.path} does not know {settings['remote']}/{settings['branch']}; fetch it, or correct the branch")
    if project.lovable.path.resolve() == project.production.path.resolve() or project.lovable.folder().resolve() == project.production.folder().resolve():
        raise BridgeError("both sides are the same repository")
    for pattern in project["private"]:
        try:
            re.compile(pattern)
        except re.error as wrong:
            raise BridgeError(f"this is no regular expression: {pattern} ({wrong})") from wrong
    if project["production"]["merge"] not in ("any", "merge", "squash", "rebase"):
        raise BridgeError("production.merge is one of: any, merge, squash, rebase")
