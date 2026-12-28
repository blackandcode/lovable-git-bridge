# Changelog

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
