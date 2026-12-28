#!/usr/bin/env python3
"""A practice project: try the whole way of a draft without Lovable, GitHub or GitLab, and without any risk.

  python3 tests/practice.py ~/practice             two small repositories, connected, with three drafts in Lovable
  python3 tests/practice.py ~/practice --setup     the same, not connected yet, to practise the setup
  python3 tests/practice.py ~/practice --gitlab    with production on GitLab

Then: source ~/practice/env.sh && cd ~/practice/lovable && claude

A file CLAUDE.md in that folder tells Claude that the command `lovable` plays Lovable's tools and `colleagues` the other
people. Life goes on meanwhile: an answer gets lost, a teammate accepts a draft too, production fixes a bug, and a
reviewer changes something.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from world import ROOT, World  # noqa: E402

FILTERS = "import { load } from './api';\n\nexport function Filters({ onChange }) {\n  return <input name=\"q\" onChange={(event) => onChange(event.target.value)} />;\n}\n"
EXPORT = "const date = 'MM/DD/YYYY';\n\nexport const csv = (rows) => rows.map((row) => row.join(',')).join('\\n');\n"
GUIDE = """# Practice project

This is a practice project of Lovable Git Bridge. Nothing here is real, and nothing leaves this machine.

- Lovable's tools are played by the shell command `lovable`: `lovable list_workspaces`, `lovable list_projects`, `lovable get_project`, `lovable list_drafts`, `lovable get_draft ID`, `lovable get_diff ID`, `lovable accept_draft ID`, `lovable send_message ID TEXT`. Use it wherever the skills name one of these tools, and do not use the real Lovable tools here.
- `colleagues review` lets a reviewer look at the open request: this plays the hours that pass. Run it when you would otherwise wait for a review, then go on as if the developer had said "resume".
- The people in this story are Dana, who develops in Lovable, and their colleagues.
"""


def store(world, data=None):
    file = world.root / "practice.json"
    if data is not None:
        file.write_text(json.dumps(data, indent=1))
    return json.loads(file.read_text())


def make(folder, host, connect):
    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"{folder} is not empty")
    world = World(host, root=folder, connect=connect)
    before = world.head("github.git")
    drafts = {}
    for number, name, files, more in (
        ("d-101", "Customer filters", {"src/filters.tsx": FILTERS, **world.edit("lovable", "src/customers.tsx", "  // view\n", "  // view\n  filters(rows);\n")}, {".lovable/plan.md": "1. filters\n2. export\n"}),
        ("d-102", "CSV export", {"src/export.ts": EXPORT, "package.json": world.read("github.git", "package.json").replace('"react": "19.0.0"', '"csv": "2.0.0",\n    "react": "19.0.0"')}, {}),
        ("d-103", "Dashboard layout", world.edit("lovable", "src/layout.tsx", "// layout line 6\n", "// layout line 6, wider\n"), {}),
    ):
        world.draft(name, {**files, **more})
        drafts[number] = {"draft_id": number, "label": name, "status": "ready", "base_sha": before, "latest_commit_sha": world.drafts[name], "preview_url": f"https://preview.example.com/{number}"}
    world.production_changes({**world.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, { size: 20 })"), "src/billing.ts": "export const billing = true;\n"}, "Load 20 rows at a time")
    if not connect:  # both sides have lived for a while
        world.lovable_push({"src/beta.ts": "export const beta = 'a prototype that nobody delivered';\n"}, "A first prototype")
        world.production_changes(world.edit("production", "docs/guide.md", "First part.", "First part, as the team wants it."), "Improve the guide")
        world.lovable_push(world.edit("lovable", "docs/guide.md", "Third part.", "Third part, written in Lovable."), "Guide for the prototype")
    world.rules(approvals=1)
    store(world, {"host": host, "drafts": drafts, "accepted": 0})
    for tool in ("lovable", "colleagues"):
        file = world.tools / tool
        file.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).resolve()}" --as {tool} "{world.root}" -- "$@"\n')
        file.chmod(0o755)
    names = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_TERMINAL_PROMPT", "LOVABLE_GIT_BRIDGE_HOME", "FAKE_STORE", "FAKE_BARE")
    (world.root / "env.sh").write_text("".join(f"export {name}='{world.env[name]}'\n" for name in names) + f"export PATH='{world.tools}':'{ROOT / 'bin'}':\"$PATH\"\n")
    (world.root / "lovable/CLAUDE.md").write_text(GUIDE)
    (world.root / "lovable/.claude").mkdir()
    rules = {"deny": ["mcp__lovable", "mcp__plugin_lovable_lovable", "mcp__claude_ai_Lovable"], "allow": ["Bash(lovable-git-bridge:*)", "Bash(lovable:*)", "Bash(colleagues:*)"]}
    (world.root / "lovable/.claude/settings.json").write_text(json.dumps({"permissions": rules}, indent=1) + "\n")  # the real Lovable is out of reach here
    world.git(world.root / "lovable", "config", "core.excludesFile", str(world.root / "ignore"))
    (world.root / "ignore").write_text("/CLAUDE.md\n/.claude/\n")
    if connect:
        world.bridge("project", "set", "acme", "lovable.project_id", "practice")
    print(f"The practice project is ready.\n\n  source {world.root}/env.sh && cd {world.root}/lovable && claude\n\nThen say, for example: {'“Set up Lovable Git Bridge for this clone. Production is in ' + str(world.root / 'production') + '”' if not connect else '“I reviewed and approve Customer filters for ACME-142. Accept it, deliver it, and merge it as soon as you can.”'}")


def lovable(world, tool, *arguments):
    """Lovable's tools, as far as a delivery needs them, with the answers of the real ones."""
    data, cloud = store(world), world.root / "cloud"
    draft = data["drafts"].get(arguments[0]) if arguments else None
    project = {"id": "practice", "name": "Acme (practice)", "workspace_id": "dana", "editor_url": "https://lovable.example.com/projects/practice", "latest_commit_sha": world.head("github.git")}
    if tool == "list_workspaces":
        return {"workspaces": [{"id": "dana", "name": "Dana's workspace"}]}
    if tool in ("list_projects", "get_project"):
        return {"data": [project]} if tool == "list_projects" else project
    if tool == "list_drafts":
        return {"drafts": [{key: draft[key] for key in ("draft_id", "label", "status")} for draft in data["drafts"].values() if draft["status"] != "merged" or "include_closed" in " ".join(arguments)]}
    if not draft:
        sys.exit("there is no such draft or tool; see CLAUDE.md")
    if tool == "get_draft":
        answer = dict(draft)
        if draft["status"] == "merging":  # the acceptance goes on after its answer was lost
            finish_acceptance(world, data, draft)
            store(world, data)
        return answer
    if tool == "get_diff":
        return world.git(cloud, "diff", draft["base_sha"], draft["latest_commit_sha"])
    if tool == "send_message":
        return {"status": "completed", "response": {"content": "The draft works on the newest main. 2 credits were used."}}
    if tool == "accept_draft":
        if draft["status"] != "ready":
            sys.exit(f"this draft is {draft['status']}")
        draft["status"] = "merging"
        data["accepted"] += 1
        if data["accepted"] > 1:
            finish_acceptance(world, data, draft)
            store(world, data)
            return {**draft, "outcome": "merged"}
        store(world, data)
        sys.exit("Error: the connection was lost while waiting for the answer")
    sys.exit("there is no such tool; see CLAUDE.md")


def accept(world, draft):
    base = world.head("github.git")
    world.drafts = {draft["label"]: draft["latest_commit_sha"]}
    merged = world.accept(draft["label"])
    draft.update(status="merged", base_sha=base, merged_commit_sha=merged, latest_commit_sha=merged)


def finish_acceptance(world, data, draft):
    accept(world, draft)
    if data["accepted"] == 1 and draft["draft_id"] != "d-103":  # life goes on
        accept(world, data["drafts"]["d-103"])
        world.production_changes(world.edit("production", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n"), "Fix the page after a reload")


def colleagues(world, what="", *_):
    requests = [request for request in world.requests() if request["state"].lower() in ("open", "opened")]
    if what != "review" or not requests:
        sys.exit("no request is open" if what == "review" else "usage: colleagues review")
    request = requests[-1]
    branch, number = request.get("head") or request["source"], request.get("number") or request["iid"]
    changed = []
    for path, old, new in (("src/export.ts", "MM/DD/YYYY", "YYYY-MM-DD"), ("src/filters.tsx", 'name="q"', 'name="q" aria-label="Filter customers"')):
        text = world.read("production.git", path, branch)
        if text and old in text and new not in text:
            changed.append(path)
            world.reviewer(branch, {path: text.replace(old, new)}, "Review: small things")
    world.approve(number)
    return f"The reviewer looked at {request['url']}, {'changed ' + ', '.join(changed) + ', and ' if changed else ''}approved it."


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("folder", type=Path)
    options.add_argument("--setup", action="store_true", help="do not connect the project")
    options.add_argument("--gitlab", action="store_true")
    options.add_argument("--as", dest="role", choices=("lovable", "colleagues"), help=argparse.SUPPRESS)
    options.add_argument("rest", nargs="*", help=argparse.SUPPRESS)
    options = options.parse_args()
    if not options.role:
        return make(options.folder.expanduser().resolve(), "gitlab" if options.gitlab else "github", not options.setup)
    world = World(json.loads((options.folder / "practice.json").read_text())["host"], root=options.folder)
    said = lovable(world, *(options.rest or ["help"])) if options.role == "lovable" else colleagues(world, *options.rest)
    print(said if isinstance(said, str) else json.dumps(said, indent=1))


if __name__ == "__main__":
    main()
