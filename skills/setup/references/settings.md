# Settings of a project

`lovable-git-bridge project show` prints them, `project set NAME KEY VALUE` changes one. A value that is a list or an object is written as JSON. A file for `--profile` has the same shape. Paths, names of remotes and `share` belong to this machine; everything else is also kept in the record of the project.

```json
{
  "lovable": { "path": "~/code/acme-lovable", "remote": "origin", "branch": "main", "project_id": "1a2b…", "url": "https://lovable.dev/projects/1a2b…" },
  "production": { "path": "~/code/acme", "remote": "origin", "branch": "main", "host": "", "merge": "any" },
  "never": ["/docs/internal/", "/deploy/"],
  "blocks": { "AGENTS.md": ["<!-- LOVABLE:BEGIN -->", "<!-- LOVABLE:END -->"] },
  "private": ["internal/tooling", "project-x"],
  "ask_first": ["/CHANGELOG.md", "/db/migrations/"],
  "notes": { "package.json": "The preview plugin stays in Lovable" },
  "checks": { "lovable": [], "production": ["npm ci", "npm test", "npm run build"] },
  "branch_prefix": "feature/",
  "share": true
}
```

| Key | Meaning |
| --- | --- |
| `lovable.branch` | The branch that Lovable syncs, "active branch" in its GitHub settings |
| `lovable.project_id`, `lovable.url` | The project in Lovable and the link to its editor. `status` names them, so that later sessions cannot mix projects up |
| `production.branch` | Where requests go: main, develop, … |
| `production.host` | `github` or `gitlab` when it cannot be seen from the address, for example on an own domain. Empty: recognised, or requests are opened by hand |
| `production.merge` | `merge`, `squash` or `rebase`; `any` takes what the repository allows |
| `never` | More files that never travel, in either direction. Rules of a `.gitignore`. Always included: secrets, `.lovable/`, CI and container files, `.gitignore`, personal settings of editors and agents, build output |
| `blocks` | A part of a shared file that stays in Lovable, between two lines |
| `private` | Regular expressions. Text that matches never reaches production: not in files, their names, the branch, commit messages or the request |
| `ask_first` | Files whose conflicts are never settled without the developer |
| `notes` | What to keep in mind when a delivery touches a file |
| `checks.production` | Commands that must pass on the branch before a request is opened. They run in a fresh folder, so installing comes first |
| `checks.lovable` | The same, before production is pushed into Lovable main |
| `share` | `true` keeps the delivery record on Lovable's remote too, so that other machines and developers see it and only one delivery runs at a time |
