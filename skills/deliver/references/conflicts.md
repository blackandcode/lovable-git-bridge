# Settling a conflict

The tool stops with exit code 1 and names the files and the folder. Git has merged everything else. In the folder, the files in conflict hold the usual markers: first what is there, then what comes.

| Command | The folder shows | First side | Second side |
| --- | --- | --- | --- |
| `import`, `finish` | Lovable main | Lovable | Production |
| `branch`, `more` | The new production branch | Production | The feature |

1. Read what both sides wanted: `git diff` in the folder, and the history of the file in the clone it comes from: `git log -p -3 origin/main -- FILE`, because the clone's own main can be old.
2. Write the result that keeps both. Production's bug fixes and conventions stay, the feature stays complete.
3. Read the whole file once more, not only the marked place. Text that merges can still be wrong: a renamed function, a second import, a changed meaning of a parameter. When you merged more than a few lines by hand, let a fresh agent compare the result with both versions. Give it the three texts, not your reasoning, and ask what was lost, doubled or changed in meaning.
4. Only then `lovable-git-bridge import --continue`, which pushes to Lovable main, or `branch --continue`. It refuses while markers are left, and for files without markers until `git add` or `git rm` says what is right.

## Special files

- **Lockfiles** are never merged. Settle `package.json`, take production's lockfile, run the install command of the project, stage the result.
- **Manifests and build settings with entries of one side** (a preview plugin, a tagger): the feature's own dependencies go to production, Lovable's tools stay in Lovable, production's setup stays as it is. The project can have a note about such a file; `accepted` prints it.
- **Generated files**: take one side, then run the command that generates them.
- **Pictures, fonts and other binary files**: choose one, with `git checkout --ours FILE` or `--theirs FILE`, then `git add FILE`.
- **Deleted on one side, changed on the other**: find out why it was deleted. Keep it (`git add FILE`) or delete it (`git rm FILE`). If the reason is not clear, ask.
- **Files that the project lists under `ask_first`**: never without the developer.

## When to ask

When both sides decided the same question differently: which page comes first after a filter, which date format is right, whether a removed option should stay. Name the consequence, recommend, ask once. "Should applying a filter go back to page 1, or keep the page? Production just made the page remember itself; I would go back to page 1."
