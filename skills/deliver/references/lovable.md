# Lovable: tools and facts

From the tools themselves and the Lovable documentation, December 2026: [MCP server](https://docs.lovable.dev/integrations/lovable-mcp-server), [drafts](https://docs.lovable.dev/features/drafts), [GitHub integration](https://docs.lovable.dev/integrations/github), [Git sync](https://docs.lovable.dev/integrations/git-sync-overview). When a tool behaves differently, believe the tool and tell the developer.

## Connection

The tools come from the Lovable MCP server. The official plugin brings it: `claude plugin install lovable@claude-plugins-official`. Another way is `claude mcp add --transport http lovable "https://mcp.lovable.dev"`. The first use opens a browser to sign in; `/mcp` shows the state. A connection acts for the whole Lovable account, so always name the project by its id.

## Tools you need

| Tool | For |
| --- | --- |
| `list_workspaces`, then `list_projects` with a `query` | Find the project |
| `get_project` | Links, and `latest_commit_sha`: the newest commit on main that Lovable has |
| `list_drafts` | Drafts with `label` and `status`: creating, ready, merging, merged (this means accepted), rejected. Accepted ones only with `include_closed: true` |
| `get_draft` | One draft with links. After the acceptance, `base_sha` and `merged_commit_sha` are the two ends of its commits on main |
| `get_diff` with `draft_id` | What a draft changes. First `files_only: true`, then one `path` after the other |
| `list_edits` | The commits on main, or of a draft with `draft_id` |
| `accept_draft` | Accepts a draft into main, once |
| `send_message` with `draft_id` | Ask Lovable for something in the draft. **Costs credits** |

Not for a delivery: `deploy_project`, `reject_draft`, `query_database`, and every tool that changes another draft.

## What accepting does

`accept_draft` waits up to 55 seconds and returns an outcome:

| Outcome | What to do |
| --- | --- |
| `merged` | It is accepted. `get_draft` names the commits |
| `merged_with_warning` | It is accepted. Tell the developer the `accept_failure_reason` |
| `pending`, or no answer at all | `get_draft` with `wait_seconds: 55`, as often as needed. **Never accept again** |
| `failed` | Tell the developer the `accept_failure_reason`. With `update_required`, the draft needs an update from main first. Accept again only if `can_retry_accept` says so, and with their word |
| `needs_attention` | The developer has to finish something in the editor |
| `rejected` | The draft was discarded, not accepted |

- If main is newer than the draft, Lovable first reworks the draft on the newest main; all its edits can become one commit then. Main moves on to it in a straight line. Draft code reaches GitHub only now.
- **Database structure, storage settings and backend functions become live at once**, before the app is published. Lovable makes no backup, and taking the code back does not undo them.
- Other open drafts stay as they are and show "Updates available".
- Everybody with edit access can accept any draft. So somebody else may have done it.

## Has Lovable received a push

The bridge pushes to the branch that Lovable syncs, and Lovable takes it over within seconds. `get_project` shows it: `latest_commit_sha` is the commit that the bridge named. If it stays older for some minutes, the developer looks in the editor under More → Developer → Git → GitHub, "In sync with GitHub".

Do not accept a draft before Lovable has the push. If both sides moved apart, Lovable writes to a branch `lovable-sync` instead of main.

Migrations and functions that arrive by git are not run or deployed by Lovable. When an import brings some, tell the developer.

## Without the Lovable tools

1. Offer to sign in again (`/mcp`). If that is not possible, the developer accepts by hand.
2. If an acceptance may already have begun, look first: `lovable-git-bridge status`, and the draft in the editor. Do not suggest a second one.
3. Ask whether the draft changes the database, storage or backend functions, because that becomes live at once. Then run `lovable-git-bridge accepting`, and tell the developer the exact name of the draft, that it is only this one, and to answer "Draft accepted".
4. Then `lovable-git-bridge accepted --wait 120`, which lists what arrived. Ask which of the listed commits belong to the draft if it is not clear, and `accepted --to COMMIT --by developer`.
