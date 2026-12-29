# Changelog

## 0.3.0

- Changed: `lovable-git-bridge engine` carries out deletions. A file that one side deleted, and that the other did not change, is deleted there too and staged, like a copied file. Before, it was only listed, and stayed until somebody deleted it by hand. `--decided FILE` before the run keeps a file, and `--take FILE` now also takes a deletion. `import` and deliveries always did this
- Fixed: when production deleted `AGENTS.md`, the engine procedure deleted the block of Lovable as well
- New in the user manual: [new and deleted files](docs/user-manual/new-and-deleted-files.md), with how to keep a file and how to get one back
- The documentation is now split into a user manual and development docs

## 0.2.0

- New: `lovable-git-bridge project rename OLD NEW` gives a connected project another name. Settings, delivery record and open work are kept, also in the middle of a delivery. In Claude Code: "Rename the project my-app to shop"
- Fixed: `project add` with a settings file stopped with `TypeError: 'list' object is not a mapping` when the project had been connected before
- Fixed: when `project add` fails, no half-connected project is left behind

## 0.1.0

First version.

- Skills `setup`, `deliver`, `sync` and `status`, and the command `lovable-git-bridge`
- Delivery of one reviewed Lovable draft as one pull or merge request, on GitHub, GitLab or by hand
- Import of production into Lovable main, with recorded starting points
- Any number of projects
- A practice project to try it all without risk: `tests/practice.py`
- The history-based engine for repositories without a known starting point
