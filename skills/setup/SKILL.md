---
name: setup
description: Connects a Lovable project with a production repository, once per project, and changes or removes such a connection later. Use when the developer wants to set up Lovable Git Bridge, add another project, rename one, change its target branch, checks or rules for what is never shared, or when a command says that no project or no starting point is known.
argument-hint: "[project name]"
---

# Connect a project

The bridge can hold any number of projects. Each connects one clone of the repository that Lovable syncs with one clone of the production repository. Setup changes neither main branch, accepts no draft and opens no request.

The connections are kept in `~/.lovable-git-bridge/projects.json`, outside the plugin, because Claude Code replaces the plugin folder with every update. Progress is kept in the Lovable repository itself, so another machine or developer sees it.

## 1. Find out, then ask only for what is missing

```sh
lovable-git-bridge doctor
lovable-git-bridge project list
git remote -v; git branch --show-current; git status -sb        # in the folder the developer is in
```

- Which clone is Lovable's? It usually has a folder `.lovable`, and commits by `lovable-dev[bot]` or `gpt-engineer-app[bot]`.
- With the Lovable tools: `list_workspaces`, then `list_projects` with a `query` in each, then `get_project`. It is the project of this clone if its `latest_commit_sha` is on the clone's `origin/main`: `git fetch && git branch -r --contains SHA`. Names can be alike, this is not. Record the id and the link, so that no later session takes another project. Tools missing or signed out: [connection](${CLAUDE_PLUGIN_ROOT}/skills/deliver/references/lovable.md#connection). Setup works without them too.
- Production: its folder on this machine. If there is no clone yet, ask for its address and where to clone it.
- Is the Lovable repository public? Then add `--set share=false` in step 2. Otherwise the delivery record, with your rules, the names of drafts and the words of approvals, would be there for everybody.
- Ask what you cannot see: the target branch if it is not main, how requests are merged, which commands must pass, and **whether this code may be shared with Lovable at all**. If a company rule forbids that, stop here and name the missing permission.

## 2. Connect

```sh
lovable-git-bridge project add acme --lovable ~/code/acme-lovable --production ~/code/acme \
  --set lovable.project_id=PROJECT_ID --set lovable.url=EDITOR_LINK \
  --set production.merge=squash --set 'checks.production=["npm ci", "npm test"]'
```

With a prepared settings file: `--profile FILE`. If the project was connected before, on this machine or another one, its rules and checks come from its record, and `status` is the next step. All settings: [settings](references/settings.md). Look at the rules for what is never shared, and read the CI and contribution files of production for its checks, branch names and commit style.

## 3. Compare, and record the common starting point

```sh
lovable-git-bridge compare
lovable-git-bridge adopt
```

`compare` reads from both histories who has the newer version of each file. Go through it with the developer:

- **Same**: nothing to do.
- **Newer or only in production**: comes into Lovable with the first import.
- **Newer or only in Lovable**: work that never reached production. It stays, and no later request contains it by accident. Ask what should become of it.
- **Both changed it**: is merged with the first import.
- **Unclear**: the histories do not tell. Look at both versions, recommend, ask, then `adopt --newer production FILE --newer lovable FILE`.
- **Files that should differ** for good, such as agent instructions or a deployment file: add them to `never`, and compare again.

`adopt` records the starting point. Both main branches stay as they are.

## 4. Tell the developer

Both clones and branches, the target, what is never shared, the checks, how requests are merged, unresolved differences, and that the delivery record is shared through the Lovable repository (a hidden ref, no branch), unless `share` is false. Then: "Say *deliver NAME OF DRAFT* when you reviewed one."

Offer one thing more: Claude Code asks before it runs a new command or edits a file outside this folder, and the bridge works in `~/.lovable-git-bridge/work`. If the developer does not want to be asked for each step, add this to `.claude/settings.local.json` in this clone, with the full path of the home folder, and keep what is there:

```json
{ "permissions": { "allow": ["Bash(lovable-git-bridge:*)"], "additionalDirectories": ["/home/dana/.lovable-git-bridge/work"] } }
```

## Later

- Another project: the same steps with another name. The folder you are in decides which project a command is about; `--project NAME` says it explicitly.
- Change something: `lovable-git-bridge project set acme production.merge squash`. It holds for every machine that uses the record; a machine with other settings is told so.
- Another target branch, or a repository that moved: `project set`, then `compare` and `adopt --again`, if the bridge says that the last common commit is not there.
- Another name: `lovable-git-bridge project rename acme shop`. Settings, record and open work stay, also during a delivery. Do not remove and add a project for that. The name belongs to this machine; another one can use its own.
- Forget a project: `lovable-git-bridge project remove acme`. Repositories and record stay. Connected again, it goes on where it was.
