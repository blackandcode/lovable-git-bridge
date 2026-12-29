# Lovable Git Bridge

A Claude Code plugin for teams that build features in [Lovable](https://lovable.dev), but keep their production code in **another** Git repository.

You review a draft in Lovable and tell Claude Code to deliver it. Claude opens one normal pull or merge request with only this feature. After the merge, it brings production's newest code back into Lovable.

## The two repositories

You need both on your computer. This README calls them:

| Name here | What it is | Where it comes from |
| --- | --- | --- |
| `my-app-lovable` | **The Lovable repository.** Lovable writes your app into it | The GitHub repository that you connected in Lovable |
| `my-app-production` | **The production repository.** Your team works, reviews and releases here | Your GitHub or GitLab |

> **Always open Claude Code in `my-app-lovable`**, for the setup and for daily work. You never have to open it in the production repository. Nothing of this plugin is added there.

## Before you start

- Git 2.38 or newer and Python 3.9 or newer, on Linux, macOS or Windows with WSL
- `gh` for GitHub or `glab` for GitLab, signed in. Without them the plugin pushes the branch, and you open the request yourself
- Your Lovable project is connected to GitHub (in Lovable, in the Git settings of the project)
- You are allowed to share your production code with Lovable

## Setup

You do this once for each app.

### 1. Install the plugin

In a terminal, in any folder:

```sh
claude plugin marketplace add blackandcode/lovable-git-bridge
claude plugin install lovable-git-bridge@lovable-git-bridge
claude plugin install lovable@claude-plugins-official
```

The third one is Lovable's own plugin. Claude uses it to see and accept your drafts.

### 2. Have both repositories on your computer

Skip this if you have them already. Use your own addresses:

```sh
cd ~/projects
git clone https://github.com/YOUR-NAME/my-app-lovable.git
git clone https://github.com/YOUR-TEAM/my-app-production.git
```

### 3. Open Claude Code in the Lovable repository

```sh
cd ~/projects/my-app-lovable
claude
```

Type `/mcp` and sign in to Lovable.

### 4. Connect the two

Type this in Claude Code, with your own name and folder:

```
/lovable-git-bridge:setup my-app. The production repository is in ~/projects/my-app-production
```

`my-app` is a name that you choose for this connection: small letters, digits and dashes.

Claude looks at both repositories, asks what it cannot find out, for example which checks must pass, and shows you where they differ. The setup changes no code and opens no request.

### 5. Check that it works

Ask in the same place:

> Where did we stop?

Claude names your project and says that no delivery is in progress. You are ready.

## Daily use

Open Claude Code in `my-app-lovable` and say what you want. "Customer filters" stands for the name of your draft in Lovable.

| You say | What happens |
| --- | --- |
| "I reviewed Customer filters. Accept and deliver it" | Lovable accepts the draft, and a request with only this feature is opened in production |
| "… and merge it as soon as you can" | The same, and it merges when all required approvals and checks are there |
| "Prepare Customer filters for review" | Lovable gets the newest production code, and you see the draft on it. Nothing is accepted |
| "Where did we stop?" | Shows the last step and what it waits for |
| "Resume the delivery" | Goes on. **Say this after the request was merged**, so that Lovable gets the result |
| "Bring the newest production code into Lovable" | Only that. No draft is accepted |
| "Deliver everything on Lovable main" | For work that was made without a draft |

[All commands](docs/user-manual/commands.md) has more to say, for example when a request was rejected.

A usual day:

1. You build and review a draft in Lovable.
2. You say: "I reviewed Customer filters. Accept and deliver it."
3. Your team reviews and merges the request in production, as always.
4. You say: "Resume the delivery." Lovable now has what production accepted.
5. You deliver the next draft.

You can work on many drafts at the same time. They are delivered one after the other.

## More than one app

Do steps 2 to 4 again for the next app, in **its** Lovable repository and with another name:

```
cd ~/projects/other-app-lovable
claude
/lovable-git-bridge:setup other-app. The production repository is in ~/projects/other-app-production
```

The folder in which you open Claude Code decides which app is meant. "How are all my projects doing?" shows all of them.

## Questions

**Where are my settings?** In `~/.lovable-git-bridge/projects.json`, not in your repositories. To change something, tell Claude, for example: "Never share the folder docs/internal for my-app." [All settings](skills/setup/references/settings.md)

**Why is there a copy of my production repository in `~/.lovable-git-bridge/work`?** The bridge prepares each delivery there, so that it never touches the files you have open. It is removed when the delivery is finished. [The work folder](docs/user-manual/work-folder.md)

**Can I rename a project?** Yes. Tell Claude: "Rename the project my-app to shop." Nothing else changes, and open work stays.

**How do I get a new version?** In a terminal, then restart Claude Code:

```sh
claude plugin marketplace update lovable-git-bridge
claude plugin update lovable-git-bridge@lovable-git-bridge
```

**Is something stored in my repositories?** Not in production. The Lovable repository gets a hidden record of the deliveries, which is no branch and no file. So you can go on from another computer. If your Lovable repository is public, tell Claude during the setup to keep the record on your computer.

**What is never copied?** Secrets such as `.env`, CI files, `.lovable/` and personal settings of editors. You can add more.

**What happens to a file that production deleted?** It is deleted in Lovable too, and no later delivery brings it back. If Lovable changed it in the meantime, Claude asks you. [New and deleted files](docs/user-manual/new-and-deleted-files.md)

**What if both sides changed the same place?** Claude shows it and asks when it matters. Nothing is overwritten silently.

**Can it break production?** It never pushes to the main branch of production and never forces a push. Your team's reviews and rules stay as they are.

**Does it accept drafts by itself?** No. Only after you approved exactly this draft. Lovable makes database changes live at that moment, so Claude tells you about them before.

**Does it watch my request?** No. Say "resume" or "where did we stop?".

**Can I try it without risk?** Yes, with an invented project and a simulated Lovable:

```sh
git clone https://github.com/blackandcode/lovable-git-bridge.git
python3 lovable-git-bridge/tests/practice.py ~/practice
```

It prints how to go on.

## Good to know

- Lovable does not run database migrations that arrive by Git. Claude tells you when production brings some.
- Git submodules are not copied, and Git LFS files only as pointers.

## Read more

To use the plugin:

- [All commands](docs/user-manual/commands.md), what they do, and what to say to Claude for each
- [New and deleted files](docs/user-manual/new-and-deleted-files.md)
- [All settings](skills/setup/references/settings.md)
- [The work folder](docs/user-manual/work-folder.md)

To change the plugin: [Development](docs/development/README.md)
