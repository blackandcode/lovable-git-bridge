---
name: status
description: Shows where deliveries between Lovable and production stand, without changing anything. Use when the developer asks "where did we stop", which drafts are ready or open, whether a pull or merge request is merged or what it waits for, what is on Lovable main but not in production, or how all connected projects are doing.
argument-hint: "[project | all]"
allowed-tools: Bash(lovable-git-bridge status:*), Bash(lovable-git-bridge project list:*), Bash(lovable-git-bridge project show:*), Bash(lovable-git-bridge doctor:*)
---

# Status

Change nothing here: no import, no acceptance, no push.

- One project: `lovable-git-bridge status`. In any other folder add `--project NAME`.
- All of them: `lovable-git-bridge status --all`.
- Drafts: `list_drafts` of the Lovable tools, with status and preview links. Say which one is ready only if Lovable or the developer said so.
- An open request: `status` asks GitHub or GitLab at this moment. "As it was known last" means that they did not answer.

Answer in a few lines: the last step that is certain, what it waits for and for whom, the link, and what the developer can say next ("resume", "deliver CSV export"). Name work on Lovable main that no delivery covers; it is easily forgotten.
