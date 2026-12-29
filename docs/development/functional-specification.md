# Lovable Git Bridge
## Functional specification and real-world use cases

**Version 1.0 · 27 December 2026 · For the Claude Code skill developer**

### 1. What I want as a developer

> I develop several features in parallel using Lovable Drafts. My colleagues work in the production repository using Git, Claude Code, Codex, Cursor, Antigravity or their preferred IDE. They should receive an ordinary, reviewable change through their existing workflow.
>
> When I finish reviewing a draft, I want to open Claude Code in my local clone of the Lovable repository, name the draft and explicitly approve its delivery. Claude should bring the latest production code into Lovable, have Lovable integrate that draft, and deliver the resulting feature through a production pull request. I want to stay in Claude Code unless an action genuinely needs my attention.
>
> When I deliver the next draft, I want it to build on everything the production team has accepted since I started working on it.

**Success means one request for one reviewed feature, one production review, and no manual file copying.** In the normal case I should not need to select commits, manage branches, switch between tools or tell Claude that an automated step has finished.

### 2. The problem

Lovable has its own project settings, generated edits and Git history. The production team has its own repository, coding standards, release process and access policies. Connecting both environments to the same branch would expose each team to changes made solely for the other environment.

There is also a timing problem. A draft might be several days old when it is ready. During those days the production team may fix a bug, remove a component or change an API. Copying the entire Lovable application back could undo that work. Delivering every change on Lovable main could also accidentally include another developer's feature.

The bridge must answer two separate questions reliably.

1. What accepted production changes does Lovable need before integrating this draft?
2. Which changes belong to this specific acceptance and should go back to production?

### 3. Operating model

| Participant or location | Responsibility |
|---|---|
| Lovable developer | Builds and reviews drafts, chooses one for delivery, approves its acceptance and resolves genuine product decisions. |
| Local Claude Code skill | Coordinates the complete operation from the local Lovable clone, remembers progress across sessions and reports verified outcomes. |
| Lovable through MCP | Identifies the project and drafts, provides review information, integrates the selected draft and reports acceptance status. |
| Lovable GitHub repository | Holds Lovable main, its independent history, shared application files and Lovable-specific configuration. |
| Production repository | Holds the authoritative accepted application code and the team's independent history, review rules and release process. |
| Production reviewers and automated checks | Apply the same standards as for any other feature. They may require changes, approve, merge or reject it. |

The default is **main on both sides**. A project may use a different production integration branch, such as develop. “Production” in this document means the team's authoritative Git repository. Merging a change does not by itself prove that a live application was deployed.

#### Rules that apply to every delivery

- **Develop in parallel, deliver one at a time.** Multiple drafts can stay open. Only one acceptance and delivery may be in progress for a given Lovable project and production target. This applies across developers and machines. Other developers remain free to change production.
- **Keep unrelated histories.** Each repository retains its own commits. The production feature branch starts from the production target and contains only the intended contribution. No Lovable commit becomes its ancestor.
- **Keep the production workflow intact.** No required Lovable folders, bridge configuration, agent instructions or new CI jobs in production. Follow existing attribution, disclosure, approval and branch protection rules.
- **Use authorized projects only.** Repository separation does not grant permission to send company code to Lovable. If external use is prohibited, stop before transferring content and identify the missing authorization.
- **Preserve work.** Never overwrite an unexplained edit, reset the developer's working files, discard another draft or bypass a failed review to complete a sync.

### 4. What gets synchronized

Production supplies the complete current state of approved shared files before acceptance. The return trip carries only the selected feature's contribution. This difference is essential.

| File category | Production to Lovable | Lovable to production |
|---|---|---|
| Shared application source, tests and assets | Include approved additions, edits, renames and deletions. | Include only changes attributable to the selected draft, with the files that it adds, renames or deletes. |
| Lovable settings such as `.lovable/` | Preserve the existing Lovable version. | Exclude completely. |
| Production infrastructure, CI, release configuration | Keep in production unless explicitly approved for sharing. | Preserve production's version. |
| Environment-specific agent instructions | Keep the local version in each environment. | Keep the local version in each environment. |
| Shared manifests and build settings with environment-specific entries | Bring in required application changes while retaining Lovable compatibility. | Transfer necessary application changes, preserve production conventions and exclude Lovable-only tooling. |
| Secrets, credentials and private environment values | Never transfer. | Never transfer. |

Each project can define exceptions for paths and individual settings. A new application file within an approved shared area follows that area's rules. If an excluded file is necessary for the feature to work, explain the dependency and resolve it under the destination's rules. Do not silently deliver an incomplete feature.

### 5. First use from the local Lovable clone

**Example request**

> Set up Lovable Git Bridge for this clone. It belongs to the Acme Lovable project. Our production repository is on GitLab and we deliver to main.

1. Identify the local repository and its remote. Discover available project settings before asking the developer for missing information.
2. Connect Claude Code to Lovable through MCP. Guide the developer through sign-in when needed. Verify the account, workspace, project, connected GitHub repository and active branch. If two projects have similar names, use their actual identities and links to distinguish them.
3. Confirm the production repository, target branch, access rights, approved sharing scope, file exceptions, validation requirements and permitted merge method.
4. Compare the two existing applications. Show shared differences separately from expected environment differences. Identify existing work on Lovable main that has never reached production.
5. Save the verified relationship and operating rules outside production. Show a short summary with project links, branch names and any unresolved differences.

**Expected result** — Setup leaves both main branches unchanged and accepts no draft. The first delivery can import production immediately if existing differences are understood. If a pre-existing Lovable prototype contains unique work, preserve it and determine its disposition before replacing anything.

### 6. Primary use case — Deliver one reviewed draft

**Starting conditions** — The project is connected. The developer has reviewed the selected draft. Other drafts may be open. The skill is invoked inside the local Lovable clone.

**Example request**

> I reviewed and approve accepting the “Customer filters” draft for ACME-142. Sync the latest production changes, accept this draft and deliver it through a production PR. Merge it as soon as the repository allows.

| Step | What the skill does | Expected result |
|---|---|---|
| 1. Identify | Resolve the exact draft and its current reviewed version. Check whether the same feature or another delivery is already in progress. | One unambiguous draft and one delivery. |
| 2. Inspect | Check both repositories, Lovable sync status and existing main changes. Preserve uncommitted local work. | No unknown work will be overwritten. |
| 3. Import | Bring all approved production changes into Lovable main. Validate, commit and push only if needed. Verify Lovable has received the update. | The shared application on Lovable main matches the chosen production revision. |
| 4. Record the starting point | Remember the production revision imported and the exact Lovable main revision immediately before acceptance. | The incoming production changes are outside the feature's delivery scope. |
| 5. Integrate | Have Lovable bring newer main changes into the selected draft. When permitted, ask Lovable to test the affected flow. Check the result against the approved feature. | The skill reports what was tested, what passed and what remains unverified. A failed required check blocks acceptance. |
| 6. Accept | Use MCP to accept the explicitly approved draft once. Monitor the outcome until Lovable reports a result. Leave all other drafts alone. | The selected draft is accepted into Lovable main. No separate publishing action occurs. |
| 7. Verify | Fetch Lovable main locally. Match the accepted revision to Lovable's result and inspect what changed since step 4. Exclude unrelated changes, including later commits. | The skill can explain which changes belong to this feature and why. |
| 8. Deliver | Fetch the latest production target again. Create a new production feature branch from that revision. Apply only the verified feature, preserving concurrent fixes. | An ordinary production branch with independent ancestry and a feature-only diff. |
| 9. Validate and review | Run required production checks, inspect the final diff and push the branch. Open one PR or GitLab MR with the issue reference, feature summary, tests and relevant limitations. | Reviewers see the same kind of contribution they receive from other developers. |
| 10. Merge | Request immediate merge when authorized and permitted. Otherwise enable approved auto-merge or use the team's merge queue. Track outstanding reviews and CI. | The skill distinguishes submitted, waiting, rejected and actually merged. |
| 11. Reconcile | After verified merge, compare accepted production content with Lovable main. Bring back reviewer adjustments and other accepted changes if safe. | Equal content produces no extra commit. Otherwise refresh now or record what must be refreshed before the next acceptance. |

**Normal interaction** — The original request supplies explicit approval for that reviewed draft. No additional “Draft accepted” message is needed when MCP confirms completion. A request to “prepare” or “show me what's ready” never authorizes acceptance.

**Approval boundary** — If integrating current production code materially changes the reviewed behavior, or introduces newly discovered live backend consequences, show the difference and request a decision. Routine unrelated upstream edits should not cause another approval prompt.

**Scope of automation** — GitHub receiving a push, Lovable accepting a draft, production merging a PR and deploying an application are separate events. Report only the events verified. Lovable acceptance can make backend changes live before publication. The skill must disclose those effects before acceptance and must not assume a Git revert will reverse them.

### 7. Real-world scenarios

The following are illustrative Acme examples. Each describes an observable acceptance test.

#### UC-01 · Three drafts developed in parallel

**Situation.** Dana has Customer filters, CSV export and Dashboard layout open. Another developer changed the customer API while all three drafts were in progress.

**Action.** Dana approves Customer filters. The bridge imports the API change, integrates Customer filters and delivers it. The other drafts stay open. Two days later Dana approves CSV export.

**Expected.** The first PR contains only filters. The second integrates against the accepted filters and current API. It contains only export functionality. Dashboard layout remains untouched. No previous feature is delivered twice.

#### UC-02 · Production changes during acceptance

**Situation.** While Lovable integrates filters, a production developer fixes a pagination bug in the same table component.

**Expected.** The bridge starts the delivery branch from the new production revision. If the edits are compatible, Claude preserves both and tests filtering together with pagination. If the combined behavior is ambiguous, Claude asks a concrete question such as “Should applying a filter reset the page to 1 or keep the current page?” The PR does not reverse the bug fix.

#### UC-03 · Lovable changes project configuration

**Situation.** CSV export adds a required export library, changes a Lovable preview plugin and modifies a project plan under `.lovable/`.

**Expected.** Production receives the export library, compatible dependency records and export code. Its existing build setup stays intact. The preview plugin and project plan remain in Lovable. A clean production build verifies that the feature has no hidden dependency on the Lovable environment.

#### UC-04 · The developer accepts too early

**Situation.** The developer clicks Accept in Lovable before starting the bridge. Production has changed since the last sync.

**Expected.** Claude detects an accepted draft or unexplained edits on Lovable main before importing. It uses the previous verified state and Lovable activity to recover the feature. If the boundary is clear, it delivers the feature against current production without accepting it again. If unclear, it preserves the changes and asks which edits belong together.

#### UC-05 · A teammate accepts a second draft

**Situation.** A teammate accepts Dashboard layout immediately after Customer filters. Both are visible when Claude fetches Lovable main.

**Expected.** Claude uses the verified acceptance boundary for Customer filters. It excludes the later layout changes and preserves them for separate delivery. It postpones any refresh that could overwrite them. If the changes cannot be separated reliably, no combined PR is created automatically.

#### UC-06 · Acceptance times out

**Situation.** Lovable starts accepting a draft, but the connection drops. The developer closes Claude Code and returns the next morning.

**Expected.** On “Resume my delivery,” Claude checks the recorded draft and remote state. It never repeats acceptance simply because a response was lost. If accepted, it continues from the verified result. If pending, it reports that state. If Lovable reports partial backend changes, it explains what succeeded and what remains unresolved before continuing.

#### UC-07 · Review changes the delivered feature

**Situation.** A reviewer updates the export date format and the team squash-merges the MR. The final production commit has a different identity from every Lovable commit.

**Expected.** Claude recognizes the merged result, brings the approved date format back to Lovable and marks the feature complete. Running synchronization twice produces no duplicate PR, commit or request to restore the old date format.

#### UC-08 · The feature is rejected after Lovable acceptance

**Situation.** Security review rejects an export because it exposes a private column. The feature already exists on Lovable main. A different draft is ready.

**Expected.** Claude records the rejected delivery, keeps the feature recoverable and prevents it from leaking into the next PR. The developer can request a correction or authorize removal from Lovable main. Claude reconciles the result before resuming normal delivery. It never silently treats rejection as approval.

#### UC-09 · MCP is unavailable

**Situation.** Authentication expires before acceptance and cannot be restored immediately.

**Expected.** Claude first offers reconnection. If manual acceptance is needed, it names the exact draft, confirms the sync point and asks the developer to accept only that draft and reply “Draft accepted.” Claude verifies the result before delivery. If an acceptance request may already have started, it checks the outcome before suggesting another action.

#### UC-10 · A production approval is still required

**Situation.** All tests pass, but the repository requires a team lead's approval.

**Expected.** Claude opens the PR, enables permitted auto-merge if available and returns the link with the outstanding requirement. “Status” checks current progress. “Resume” continues the same delivery after approval. No duplicate PR is created and no direct push to production main occurs.

#### UC-11 · Production removes a file that Lovable created

**Situation.** Lovable created `calls/proposed-api.yaml`, and it was delivered. The backend team publishes the endpoint and removes the proposal in production. Lovable still has the file.

**Expected.** The next import, or the next delivery, removes the file in Lovable together with the other additions and edits of production. No later delivery restores it. If Lovable changed the file in the meantime, Claude asks whether it is still needed. A developer who wants the file back delivers it again as a draft.

### 8. Interaction and recovery rules

| Developer intent | Required behavior |
|---|---|
| “Which drafts are ready?” | Show draft names, status, previews and known blockers. Make no changes. |
| “Prepare Customer filters for review.” | Refresh Lovable main, identify the feature and present the integrated review information. Stop before acceptance. |
| “I reviewed and approve Customer filters. Accept and deliver it.” | Execute the full workflow for that exact reviewed feature. |
| “Sync the latest production changes into Lovable.” | Perform the inbound refresh only, protecting pending work. Accept no draft and create no production PR. |
| “Where did we stop?” | Report the last verified step and any pending action without changing anything. |
| “Resume the delivery.” | Recheck actual remote state and continue from the first unfinished step. Never infer a new approval. |

Claude should independently resolve routine delays, duplicate requests, harmless differences and conflicts where both intentions can be preserved and verified. For a genuine decision, explain the specific consequence, recommend an option and ask only for the missing information. Never ask the developer to locate a commit or inspect a log that Claude can access directly.

Every delivery must remain identifiable after a restart. Remember the project, selected draft, approved scope, before-and-after revisions, validation results, production branch, PR link and last verified outcome. If a review requests changes, keep the delivery open. Verify the correction against the same feature and update the existing review when possible. If the user must approve a new corrective draft, associate it with that delivery and keep unrelated drafts out. A failed operation must not erase the evidence needed to recover it.

### 9. What a successful handoff looks like

**Illustrative completed response**

> Customer filters was accepted in Lovable and merged through production MR #142. Filtering and pagination tests passed. The reviewer’s date-format change is back in Lovable. CSV export and Dashboard layout remain open. You can deliver the next draft.

**Illustrative pending response**

> Lovable accepted Customer filters. Production MR #142 is waiting for one reviewer. Auto-merge is enabled. You can keep developing other drafts. I’ll verify the merge and refresh Lovable when you resume.

The actual response must link to the real review, identify any checks that could not run and state whether another delivery can start. Do not promise unattended monitoring unless it is available.

### 10. Acceptance criteria for the skill developer

Demonstrate the primary flow and the eleven scenarios above with two authorized test repositories whose histories are unrelated. Start at least two drafts before the first delivery and complete two consecutive delivery cycles. Verify the resulting application contents, production review scope and Git ancestry. Include a restart during acceptance and a repeated request after merge.

The skill is ready when a developer can perform the normal case from the local Lovable clone with a single explicit delivery request, and a production reviewer can process the contribution without learning anything about Lovable's tooling. Any dependence on manual editor actions, external access, paid testing or provider-specific permissions must be documented.

**Implementation freedom.** This specification defines observable behavior. It leaves the choice of synchronization engine, programming language, state storage and command syntax to the implementer. Publishing, production deployment, changing repository protections and managing unrelated drafts are outside the delivery request.

### Official integration references

- [Lovable Drafts](https://docs.lovable.dev/features/drafts) — updates, acceptance, parallel drafts and backend effects.
- [Lovable MCP server](https://docs.lovable.dev/integrations/lovable-mcp-server) — Claude Code connection, draft approval and progress checks.
- [Lovable GitHub integration](https://docs.lovable.dev/integrations/github) — active branch, synchronization status and divergence.
