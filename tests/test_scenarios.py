"""The ten scenarios of the functional specification, and what else has to hold. Each test is a world of its own.

    python3 tests/run.py            all of them, side by side
    python3 tests/run.py UC_07      only those with this in their name
"""
import json
import threading
import unittest

from world import BLOCK, World

FILTERS = {"src/filters.tsx": "export const filters = [];\n"}
EXPORT = {"src/export.ts": "export const csv = (rows) => rows.join();\n"}


class Case(unittest.TestCase):
    host, share = "github", True

    def setUp(self):
        self.w = World(self.host, self.share)
        self.addCleanup(self.w.close)

    def view(self, extra):
        return self.w.edit("lovable", "src/customers.tsx", "  // view\n", f"  // view\n{extra}")

    def same(self):
        """Everything that travels is equal on both sides."""
        out = self.w.bridge("compare")
        for words in ("newer", "only in Lovable", "only in production", "both changed", "unclear"):
            self.assertNotIn(words, out)


class Specification(Case):
    def test_UC_01_three_drafts_in_parallel(self):
        w = self.w
        w.draft("Customer filters", {**FILTERS, **self.view("  filter(rows);\n")})
        w.draft("CSV export", EXPORT)
        w.draft("Dashboard layout", w.edit("lovable", "src/layout.tsx", "// layout line 6\n", "// layout line 6, wider\n"))
        w.production_changes(w.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, { size: 20 })"))
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/customers.tsx", "src/filters.tsx"])
        self.assertIn("size: 20", w.read("github.git", "src/api.ts"))
        w.production_changes({"src/billing.ts": "export const billing = 1;\n"})
        w.deliver("CSV export", "feature/export")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(2), ["src/export.ts"])
        self.assertIn("Dashboard layout", w.drafts)
        self.assertNotIn("wider", w.read("production.git", "src/layout.tsx") + w.read("github.git", "src/layout.tsx"))
        self.assertIn("already delivered", w.bridge("start", "Again", "--draft", "id-CSV export", code=2))
        self.same()

    def test_UC_02_production_changes_during_acceptance(self):
        w = self.w
        w.draft("Customer filters", {**FILTERS, **self.view("  filter(rows);\n")})
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.production_changes(w.edit("production", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n"), "Fix pagination")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Customer filters", "--merge", "now")
        w.bridge("review")
        text = w.read("production.git", "src/customers.tsx")
        self.assertIn("usePage()", text)
        self.assertIn("filter(rows)", text)
        w.bridge("finish")
        self.assertIn("usePage()", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_UC_02_the_same_line_is_a_question(self):
        w = self.w
        w.draft("Customer filters", w.edit("lovable", "src/customers.tsx", "  const page = 0;\n", "  const page = filtered ? 1 : 0;\n"))
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.production_changes(w.edit("production", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n"))
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        self.assertIn("src/customers.tsx", w.bridge("branch", "feature/filters", code=1))
        self.assertIn("<<<<<<<", w.bridge("branch", "--continue", code=1))
        file = w.work / "production/src/customers.tsx"
        lines = [line for line in file.read_text().splitlines(keepends=True) if not line.startswith(("<<<<<<<", "=======", ">>>>>>>"))]
        file.write_text("".join(line for line in lines if "filtered ?" not in line).replace("usePage()", "filtered ? 1 : usePage()"))
        w.bridge("branch", "--continue")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Customer filters", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertIn("filtered ? 1 : usePage()", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_UC_03_project_configuration_stays(self):
        w = self.w
        # Lovable needs a plugin of its own in package.json, which production does not have
        w.lovable_push(w.edit("lovable", "package.json", '    "react": "19.0.0"\n', '    "react": "19.0.0"\n  },\n  "devDependencies": {\n    "preview-plugin": "1.0.0"\n'), "Lovable: preview plugin")
        w.bridge("project", "set", "acme", "notes", json.dumps({"package.json": "preview-plugin stays in Lovable"}))
        w.draft("CSV export", {**EXPORT, ".lovable/plan.md": "a new plan\n", "package.json": w.read("github.git", "package.json").replace('"react": "19.0.0"', '"csv": "2.0.0",\n    "react": "19.0.0"').replace('"preview-plugin": "1.0.0"', '"preview-plugin": "1.1.0"')})
        w.bridge("start", "CSV export", "--approval", "yes")
        w.bridge("accepting")
        w.accept("CSV export")
        out = w.bridge("accepted", "--to", w.head("github.git"))
        self.assertIn("stay in Lovable:\n  .lovable/plan.md", out)
        self.assertIn("preview-plugin stays in Lovable", out)
        self.assertIn("package.json", w.bridge("branch", "feature/export", code=1))
        (w.work / "production/package.json").write_text(w.read("production.git", "package.json").replace('"react": "19.0.0"', '"csv": "2.0.0",\n    "react": "19.0.0"'))
        w.bridge("branch", "--continue")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "CSV export", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["package.json", "src/export.ts"])
        self.assertNotIn("preview-plugin", w.read("production.git", "package.json"))
        self.assertIn('"csv": "2.0.0"', w.read("github.git", "package.json"))
        self.assertIn('"preview-plugin": "1.1.0"', w.read("github.git", "package.json"))
        self.assertIsNone(w.read("production.git", ".lovable/plan.md"))

    def test_UC_04_accepted_too_early(self):
        w = self.w
        before = w.head("github.git")
        w.draft("Customer filters", {**FILTERS, **self.view("  filter(rows);\n")})
        w.production_changes(w.edit("production", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n"))
        w.accept("Customer filters")
        self.assertIn("Customer filters", w.bridge("status"))  # as a commit that no delivery covers
        w.bridge("start", "Customer filters")
        self.assertIn("starting point is not known", w.bridge("accepted", "--to", w.head("github.git"), code=2))
        w.bridge("accepted", "--since", before, "--to", w.head("github.git"), "--by", "developer")
        w.bridge("import")
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Customer filters", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/customers.tsx", "src/filters.tsx"])
        self.assertIn("usePage()", w.read("production.git", "src/customers.tsx"))
        self.same()

    def test_UC_05_a_teammate_accepts_a_second_draft(self):
        w = self.w
        w.draft("Customer filters", {**FILTERS, **self.view("  filter(rows);\n")})
        w.draft("Dashboard layout", w.edit("lovable", "src/layout.tsx", "// layout line 6\n", "// layout line 6, wider\n"))
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        filters = w.accept("Customer filters")
        w.accept("Dashboard layout")
        out = w.bridge("accepted", code=1)
        self.assertIn("Customer filters", out)
        self.assertIn("Dashboard layout", out)
        self.assertIn("1 other commit", w.bridge("accepted", "--to", filters))
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Customer filters", "--merge", "now")
        w.production_changes({"src/billing.ts": "export const billing = 1;\n"})
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/customers.tsx", "src/filters.tsx"])
        self.assertIn("wider", w.read("github.git", "src/layout.tsx"))  # kept, for a delivery of its own
        self.assertNotIn("wider", w.read("production.git", "src/layout.tsx"))
        self.assertIn("src/layout.tsx", w.bridge("status"))

    def test_UC_06_acceptance_times_out(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes", "--draft", "d1")
        w.bridge("accepting")
        self.assertIn("Do not accept again", w.bridge("accepting", code=1))
        self.assertIn("nothing new is on Lovable main", w.bridge("accepted", "--to", w.head("github.git"), code=1))
        w.accept("Customer filters")
        # the next morning, on another machine: the record is on the remote of Lovable
        w.git(w.root, "clone", "-q", "https://github.com/acme/lovable-app.git", "lovable2")
        w.git(w.root, "clone", "-q", "https://github.com/acme/app.git", "production2")
        other = {"LOVABLE_GIT_BRIDGE_HOME": str(w.home / "bridge2")}
        w.bridge("project", "add", "acme", "--lovable", w.root / "lovable2", "--production", w.root / "production2", folder="lovable2", env=other)
        self.assertIn("“Customer filters” (accepting)", w.bridge("status", folder="lovable2", env=other))
        self.assertIn("still in progress", w.bridge("start", "Something else", "--approval", "yes", folder="lovable2", env=other, code=2))
        w.bridge("accepted", "--to", w.head("github.git"), folder="lovable2", env=other)
        self.assertIn("(accepted)", w.bridge("status"))  # and the first machine knows it

    def test_UC_07_review_changes_the_feature_and_squashes_it(self):
        w = self.w
        w.bridge("project", "set", "acme", "production.merge", "squash")
        w.draft("CSV export", {"src/export.ts": "const date = 'MM/DD/YYYY';\nexport const csv = (rows) => rows.join();\n"})
        w.deliver("CSV export", "feature/export", merge="none")
        w.reviewer("feature/export", {"src/export.ts": "const date = 'YYYY-MM-DD';\nexport const csv = (rows) => rows.join();\n"})
        self.assertIn("merged", w.bridge("submit", "--merge", "now"))
        w.bridge("review")
        w.bridge("finish")
        self.assertIn("YYYY-MM-DD", w.read("github.git", "src/export.ts"))
        before = w.head("github.git"), w.head("production.git"), len(w.requests())
        self.assertIn("Lovable has everything", w.bridge("import"))
        w.bridge("finish", code=2)
        self.assertEqual(before, (w.head("github.git"), w.head("production.git"), len(w.requests())))
        self.same()

    def test_UC_08_rejected_after_acceptance(self):
        w = self.w
        w.draft("CSV export", {**EXPORT, **self.view("  exportButton();\n")})
        w.draft("Customer filters", FILTERS)
        w.deliver("CSV export", "feature/export", merge="none")
        w.bridge("close", "rejected", "it exposes a private column")
        w.production_changes(w.edit("production", "docs/guide.md", "First part.", "First part, corrected."))
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(2) if len(w.requests()) > 1 and w.requests()[1]["merged"] else [], ["src/filters.tsx"])
        self.assertIsNone(w.read("production.git", "src/export.ts"))
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))  # recoverable
        out = w.bridge("status")
        self.assertIn("CSV export (rejected", out)
        delivery = next(line for line in out.splitlines() if "CSV export (rejected" in line).split("rejected, ")[1].split(")")[0]
        w.bridge("take-back", delivery)
        self.assertIsNone(w.read("github.git", "src/export.ts"))
        self.assertNotIn("exportButton", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_UC_08_corrected_and_delivered_again(self):
        w = self.w
        w.draft("CSV export", {**EXPORT, **self.view("  exportButton();\n")})
        w.deliver("CSV export", "feature/export", merge="none")
        w.bridge("close", "rejected", "it exposes a private column")
        w.lovable_push({"src/other.ts": "other\n"}, "Another draft")
        corrected = w.lovable_push({"src/export.ts": "export const csv = (rows) => rows.map(visible).join();\n"}, "Hide the private column")
        delivery = w.bridge("status").split("(rejected, ")[1].split(")")[0]
        self.assertIn(f"--again {delivery}", w.bridge("start", "CSV export", "--draft", "id-CSV export", code=2))
        out = w.bridge("start", "CSV export", "--again", delivery, "--approval", "with the correction, please")
        self.assertIn("src/customers.tsx", out)
        w.bridge("import")
        w.bridge("branch", "feature/export-2")
        w.commit_feature("Add the export")
        w.bridge("more", "--only", corrected)
        w.commit_feature("Hide the private column")
        w.bridge("check")
        w.bridge("submit", "--title", "CSV export", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(2), ["src/customers.tsx", "src/export.ts"])
        self.assertIn("visible", w.read("production.git", "src/export.ts"))
        out = w.bridge("status")
        self.assertIn("src/other.ts", out)
        self.assertNotIn("CSV export (rejected, ", out)  # nothing of it is waiting any more
        self.assertIn("went on as", w.bridge("take-back", delivery, code=2))

    def test_UC_09_accepted_by_hand(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        self.assertIn("accept exactly this draft, once", w.bridge("accepting"))
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"), "--by", "developer")
        self.assertIn("confirmed by developer", w.bridge("status"))

    def test_UC_10_an_approval_is_still_required(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        out = w.deliver("Customer filters", "feature/filters", merge="when-ready")
        self.assertIn("a review is required", out)
        self.assertIn("merges by itself when ready", out)
        self.assertIn("a review is required", w.bridge("status"))
        w.bridge("submit", "--title", "Customer filters")  # asked twice: still one request
        self.assertEqual(len(w.requests()), 1)
        self.assertIn("a review is required", w.bridge("finish", code=1))
        self.assertIn("not merged", w.bridge("submit", "--merge", "now", code=1))
        w.approve(1)
        self.assertIn("merged", w.bridge("review"))
        w.bridge("finish")
        self.same()

    def test_UC_11_production_removes_a_file_that_lovable_created(self):
        """Lovable proposes an endpoint, the backend publishes it and removes the proposal."""
        w, proposal = self.w, "calls/proposed-api.yaml"
        for name, imported in (("One", True), ("Two", False)):  # with an import of its own, and as part of the next delivery
            w.draft(f"Propose {name}", {proposal: f"openapi: 3\ntitle: {name}\n"})
            w.deliver(f"Propose {name}", f"feature/propose-{name.lower()}")
            w.bridge("review")
            w.bridge("finish")
            self.assertIsNotNone(w.read("production.git", proposal))
            w.production_changes({proposal: None, f"src/published{name}.ts": "x\n", "src/api.ts": w.read("production.git", "src/api.ts") + f"// published {name}\n"}, "The endpoint is published")
            if imported:
                self.assertIn("1 new, 1 changed, 1 deleted", w.bridge("import"))
                self.assertIsNone(w.read("github.git", proposal))
                w.lovable_push(FILTERS)
                w.bridge("start", "The week", "--everything")
                w.bridge("branch", "feature/week")
                w.commit_feature()
                w.bridge("check")
                w.bridge("submit", "--title", "The week", "--merge", "now")
            else:
                w.draft("Export", EXPORT)
                w.deliver("Export", "feature/export")
            w.bridge("review")
            w.bridge("finish")
            self.assertEqual(w.request_files(len(w.requests())), ["src/filters.tsx"] if imported else ["src/export.ts"])
            self.assertIsNone(w.read("production.git", proposal))
            self.assertIsNone(w.read("github.git", proposal))
            self.assertIsNotNone(w.read("github.git", f"src/published{name}.ts"))
            self.same()


class OnGitLab(Case):
    host = "gitlab"

    def test_squashed_and_the_same_name_of_a_branch_again(self):
        w = self.w
        w.bridge("project", "set", "acme", "production.merge", "squash")
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.bridge("submit", "--title", "Filters", "--body-file", "-", input="Better.\n")
        self.assertEqual((w.requests()[0]["title"], w.requests()[0]["body"]), ("Filters", "Better.\n"))
        w.reviewer("feature/filters", {"src/filters.tsx": "export const filters = ['name'];\n"})  # nothing of what was sent is left
        w.bridge("submit", "--merge", "now")
        self.assertIn("Run: finish", w.bridge("import", code=1))
        w.bridge("finish")
        w.git(w.root / "production", "remote", "prune", "origin")
        w.draft("CSV export", EXPORT)
        w.deliver("CSV export", "feature/filters")
        self.assertIn("/merge_requests/2: merged", w.bridge("review"))
        w.bridge("finish")
        self.same()

    def test_a_merge_request_with_approval_and_a_reviewer(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        self.assertIn("an approval is required", w.deliver("Customer filters", "feature/filters", merge="when-ready"))
        w.reviewer("feature/filters", {"src/filters.tsx": "export const filters = ['name'];\n"})
        w.approve(1)
        self.assertIn("/merge_requests/1: merged", w.bridge("review"))
        w.bridge("finish")
        self.assertIn("['name']", w.read("github.git", "src/filters.tsx"))
        self.same()


class ByHand(Case):
    host = "none"

    def test_a_host_without_a_tool(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        self.assertIn("Open the request by hand", w.deliver("Customer filters", "feature/filters", merge="none"))
        w.bridge("submit", "--url", "https://code.example.org/acme/app/changes/7")
        self.assertIn("not merged as far as the files show", w.bridge("review", "--merged", code=2))
        w.git(w.root / "colleague", "fetch", "-q")
        w.git(w.root / "colleague", "merge", "-q", "--squash", "origin/feature/filters")
        w.git(w.root / "colleague", "commit", "-q", "-m", "Customer filters")
        w.git(w.root / "colleague", "push", "-q")
        self.assertIn("review --merged", w.bridge("import"))
        w.bridge("review", "--merged")
        w.production_changes({"src/billing.ts": "x\n"})
        self.assertIn("Run: finish", w.bridge("import", code=1))
        w.bridge("finish")
        self.same()


class Rules(Case):
    """The rules that apply to every delivery."""

    def test_histories_stay_apart_and_production_sees_nothing_of_the_bridge(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        branch = w.head("production.git", "feature/filters")
        self.assertEqual(w.git(w.root / "production.git", "rev-list", "--count", f"{w.head('production.git')}..{branch}"), "1")
        for commit in w.git(w.root / "github.git", "rev-list", "--all").split():
            self.assertNotEqual(w.git(w.root / "production.git", "cat-file", "-e", f"{commit}^{{commit}}", ok=(0, 1, 128)) or "missing", commit)
            self.assertEqual(w.git(w.root / "production", "merge-base", "--is-ancestor", commit, branch, ok=(0, 1, 128)), "")
        refs = w.git(w.root / "production.git", "for-each-ref", "--format=%(refname)").split()
        self.assertEqual(refs, ["refs/heads/feature/filters", "refs/heads/main", "refs/pull/1/head"])  # the last one is made by GitHub
        self.assertEqual(w.git(w.root / "production", "for-each-ref", "refs/lovable-git-bridge"), "")
        self.assertNotIn("bridge", (w.git(w.root / "production.git", "log", "--format=%B%an%ae%cn", branch) + w.requests()[0]["body"]).lower())

    def test_setup_changes_no_branch(self):
        w = self.w
        self.assertEqual(w.first, {"lovable": w.head("github.git"), "production": w.head("production.git")})
        self.assertEqual(w.git(w.root / "github.git", "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags"), "refs/heads/main")

    def test_open_work_in_both_clones_is_left_alone(self):
        w = self.w
        for side in ("lovable", "production"):
            w.write(side, {"src/api.ts": "half finished\n", "notes.txt": "mine\n"})
            w.git(w.root / side, "checkout", "-q", "-b", "my-own-work")
        w.draft("Customer filters", FILTERS)
        w.production_changes({"src/billing.ts": "export const billing = 1;\n"})
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        for side in ("lovable", "production"):
            self.assertEqual((w.root / side / "src/api.ts").read_text(), "half finished\n")
            self.assertEqual(w.git(w.root / side, "branch", "--show-current"), "my-own-work")
            self.assertEqual(len(w.git(w.root / side, "worktree", "list").splitlines()), 1)

    def test_the_developers_clone_follows_when_it_is_clean(self):
        w = self.w
        w.production_changes({"src/billing.ts": "export const billing = 1;\n"})
        w.bridge("import")
        self.assertTrue((w.root / "lovable/src/billing.ts").exists())

    def test_what_never_travels(self):
        w = self.w
        secret = {".env": "KEY=1\n", ".env.production": "KEY=1\n", "server.pem": "key\n", ".claude/settings.json": "{}\n", "CLAUDE.md": "mine\n"}
        w.draft("Customer filters", {**FILTERS, **secret, ".env.example": "KEY=\n", ".lovable/plan.md": "new plan\n"})
        w.production_changes({"Dockerfile": "FROM node:24\n", ".gitlab-ci.yml": "stages: []\n", ".env.staging": "KEY=2\n"})
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), [".env.example", "src/filters.tsx"])
        for path in ("Dockerfile", ".gitlab-ci.yml", ".github/workflows/ci.yml", ".env.staging"):
            self.assertIsNone(w.read("github.git", path))

    def test_the_block_of_lovable_stays_in_lovable(self):
        w = self.w
        w.draft("Rules", {"AGENTS.md": w.read("github.git", "AGENTS.md").replace("managed by Lovable", "managed differently").replace("rule 2", "rule 2, sharper")})
        w.production_changes(w.edit("production", "AGENTS.md", "rule 3", "rule 3, and more"))
        w.deliver("Rules", "feature/rules")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.read("production.git", "AGENTS.md"), "# Rules\n\nrule 1\n\nrule 2, sharper\n\nrule 3, and more\n")
        self.assertEqual(w.read("github.git", "AGENTS.md"), BLOCK.replace("by Lovable", "differently") + "# Rules\n\nrule 1\n\nrule 2, sharper\n\nrule 3, and more\n")

    def test_a_damaged_block_stops_everything(self):
        w = self.w
        w.lovable_push({"AGENTS.md": w.read("github.git", "AGENTS.md").replace("<!-- LOVABLE:END -->\n", "")})
        self.assertIn("does not look as expected", w.bridge("start", "Everything", "--everything", code=2))
        self.assertIn("does not look as expected", w.bridge("compare", code=2))

    def test_words_that_must_stay_out_of_production(self):
        w = self.w
        w.bridge("project", "set", "acme", "private", '["internal/tooling", "project-x"]')
        w.draft("Customer filters", {"src/filters.tsx": "// see internal/tooling/run.sh\nexport const filters = [];\n"})
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        self.assertIn("must stay out of production", w.bridge("branch", "feature/project-x", code=2))
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        self.assertIn("src/filters.tsx:1", w.bridge("check", code=2))
        (w.work / "production/src/filters.tsx").write_text("export const filters = [];\n")
        w.git(w.work / "production", "commit", "-qam", "Add filters for Project-X")
        self.assertIn("a commit message", w.bridge("check", code=2))

    def test_what_an_earlier_commit_on_the_branch_holds(self):
        """Taken out again in a later commit, it would still be in production's history."""
        w = self.w
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        w.draft("Customer filters", {"src/filters.tsx": "export const label = 'Project-X';\n"})
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        tree = w.work / "production"
        w.commit_feature()
        w.write(tree, {"src/filters.tsx": "export const label = 'Customers';\n", ".env": "KEY=1\n"})
        w.git(tree, "add", "-f", ".env")
        w.git(tree, "commit", "-qam", "Another name")
        w.git(tree, "rm", "-q", ".env")
        w.git(tree, "commit", "-qm", "No keys here")
        out = w.bridge("check", code=2)
        self.assertIn("src/filters.tsx", out)
        self.assertIn(".env", out)
        self.assertIn("git reset --soft", out)
        w.git(tree, "reset", "-q", "--soft", out.split("git reset --soft ")[1].split()[0])
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Filters")
        self.assertNotIn("Project-X", w.git(w.root / "production.git", "log", "-p", "main..feature/filters"))
        # with main merged into the branch, main's own lines are nobody's mistake
        w.production_changes({"docs/names.md": "project-x was our first name\n"})
        w.git(tree, "fetch", "-q")
        w.git(tree, "merge", "-q", "--no-edit", "origin/main")
        w.bridge("check")

    def test_lines_that_name_lovable_are_shown(self):
        w = self.w
        w.draft("Customer filters", {"src/filters.tsx": "import 'lovable-tagger';\n"})
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        self.assertIn("src/filters.tsx:1: import 'lovable-tagger';", w.bridge("check"))

    def test_a_failed_check_blocks_the_request(self):
        w = self.w
        w.bridge("project", "set", "acme", "checks.production", '["test ! -e src/filters.tsx"]')
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        self.assertIn("commit the feature", w.bridge("check", code=1))
        w.commit_feature()
        self.assertIn("failed, see", w.bridge("check", code=1))
        self.assertIn("this needs: checked", w.bridge("submit", "--title", "x", code=2))
        w.bridge("project", "set", "acme", "checks.production", '["true"]')
        w.bridge("check")
        w.git(w.work / "production", "commit", "-q", "--allow-empty", "-m", "One more")
        self.assertIn("changed after the last successful check", w.bridge("submit", "--title", "x", code=1))

    def test_one_delivery_at_a_time(self):
        w = self.w
        w.bridge("start", "One")
        self.assertIn("still in progress", w.bridge("start", "Two", code=2))
        w.bridge("close", "abandoned", "not now")
        w.bridge("start", "Two")

    def test_two_projects_side_by_side(self):
        w, other = self.w, World()
        self.addCleanup(other.close)
        env = {"GIT_CONFIG_GLOBAL": str(other.config)}
        w.bridge("project", "add", "second", "--lovable", other.root / "lovable", "--production", other.root / "production", env=env)
        w.bridge("start", "In the first")  # the folder decides, although both have the same address
        w.bridge("start", "In the second", "--project", "second", env=env)
        self.assertIn("In the first", w.bridge("status"))
        self.assertIn("acme\n", w.bridge("project", "list"))
        self.assertIn("second\n", w.bridge("project", "list"))


class Setup(Case):
    """Two repositories that already differ get a common starting point, read from their histories."""

    def diverge(self):
        w = self.w
        w.production_changes({**w.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, 20)"), "src/billing.ts": "production\n"})
        w.lovable_push({**w.edit("lovable", "src/layout.tsx", "line 3\n", "line 3, from Lovable\n"), "src/beta.ts": "beta\n"})
        w.production_changes(w.edit("production", "docs/guide.md", "First part.", "First part, production."))
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Third part.", "Third part, Lovable."))

    def test_existing_differences_are_told_apart(self):
        w = self.w
        self.diverge()
        heads = w.head("github.git"), w.head("production.git")
        out = w.bridge("compare")
        for words in ("production is newer (1):\n  src/api.ts", "Lovable is newer (1):\n  src/layout.tsx", "only in production (1):\n  src/billing.ts", "only in Lovable (1):\n  src/beta.ts", "both changed it (1):\n  docs/guide.md"):
            self.assertIn(words, out)
        self.assertIn("--again", w.bridge("adopt", code=2))
        self.assertIn("No branch was changed", w.bridge("adopt", "--again"))
        self.assertEqual(heads, (w.head("github.git"), w.head("production.git")))
        w.bridge("import")
        self.assertIn("fetchRows(page, 20)", w.read("github.git", "src/api.ts"))
        guide = w.read("github.git", "docs/guide.md")
        self.assertIn("First part, production.", guide)
        self.assertIn("Third part, Lovable.", guide)
        self.assertIn("from Lovable", w.read("github.git", "src/layout.tsx"))  # work that never reached production stays
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])  # and it does not slip into a request

    def test_a_file_that_went_back_is_a_question(self):
        w = self.w
        first = w.read("github.git", "src/layout.tsx")
        w.lovable_push(w.edit("lovable", "src/layout.tsx", "line 3\n", "line 3, tried\n"))
        w.production_changes({"src/layout.tsx": w.read("github.git", "src/layout.tsx")})
        w.lovable_push({"src/layout.tsx": first}, "Go back")
        self.assertIn("unclear: one side went back", w.bridge("compare", code=1))
        self.assertIn("src/layout.tsx", w.bridge("adopt", "--again", code=1))
        w.bridge("adopt", "--again", "--newer", "lovable", "src/layout.tsx")
        w.bridge("import")
        self.assertEqual(w.read("github.git", "src/layout.tsx"), first)
        w.bridge("adopt", "--again", "--newer", "production", "src/layout.tsx")
        w.bridge("import")
        self.assertIn("tried", w.read("github.git", "src/layout.tsx"))

    def test_the_engine_agrees_with_the_comparison(self):
        w = self.w
        self.diverge()
        for side in ("lovable", "production"):
            w.git(w.root / side, "pull", "-q", "--ff-only")
        out = w.bridge("engine", "from", "--dry-run", code=1)
        for words in ("update    src/api.ts", "add       src/billing.ts", "keep      src/layout.tsx (newer in Lovable)", "keep      src/beta.ts (only in Lovable)", "CONFLICT  docs/guide.md (changed in both)"):
            self.assertIn(words, out)

    def test_what_setup_refuses(self):
        w = self.w
        w.git(w.root, "clone", "-q", "--depth", "1", f"file://{w.root}/github.git", "shallow")
        w.git(w.root / "github.git", "config", "uploadpack.allowFilter", "true")
        w.git(w.root, "clone", "-q", "--filter=blob:none", f"file://{w.root}/github.git", "partial")
        for arguments, words in (
            (("--lovable", w.root / "lovable", "--production", w.root / "production"), "already belongs to the project acme"),
            (("--lovable", w.root / "nowhere", "--production", w.root / "production"), "is not the top folder"),
            (("--lovable", w.root / "shallow", "--production", w.root / "production"), "shallow clone"),
            (("--lovable", w.root / "partial", "--production", w.root / "production"), "partial clone"),
            (("--lovable", w.root / "cloud", "--production", w.root / "production", "--set", "checks=fast"), "checks must be"),
            (("--lovable", w.root / "cloud", "--production", w.root / "cloud"), "the same repository"),
            (("--lovable", w.root / "cloud", "--production", w.root / "production", "--set", "production.branch=develop"), "does not know origin/develop"),
            (("--lovable", w.root / "cloud", "--production", w.root / "production", "--set", "nonsense=1"), "unknown setting"),
            (("--profile", "nowhere.json"), "cannot be read"),
            (("--lovable", w.root / "cloud", "--production", w.root / "production", "--set", 'private=["("]'), "no regular expression"),
        ):
            self.assertIn(words, w.bridge("project", "add", "other", *arguments, code=2))
        self.assertIn("ok      project acme", w.bridge("doctor"))

    def test_the_wrong_production_repository(self):
        w = self.w
        w.git(w.root, "init", "-q", "--bare", "stranger.git")
        w.git(w.root, "init", "-q", "stranger")
        w.write("stranger", {"src/other-app.ts": "another application\n"})
        w.commit("stranger", "Another application")
        w.git(w.root / "stranger", "remote", "add", "origin", w.root / "stranger.git")
        w.git(w.root / "stranger", "push", "-q", "-u", "origin", "main")
        before = w.head("github.git")
        w.bridge("project", "set", "acme", "production.path", w.root / "stranger")
        self.assertIn("another repository or branch", w.bridge("import", code=2))
        self.assertIn("another repository or branch", w.bridge("start", "Customer filters", code=2))
        self.assertIn("Attention: production", w.bridge("status"))
        self.assertEqual(before, w.head("github.git"))

    def test_the_worktrees_belong_to_their_project(self):
        w = self.w
        w.git(w.root, "clone", "-q", w.root / "github.git", "other")
        w.bridge("project", "add", "other", "--lovable", w.root / "other", "--production", w.root / "production")
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        self.assertIn("acme: Lovable", w.bridge("status", folder=w.work / "production"))

    def test_a_project_whose_clones_are_gone(self):
        w = self.w
        (w.root / "lovable").rename(w.root / "moved")
        self.assertIn("missing project acme", w.bridge("doctor", folder="moved", code=1))
        w.bridge("project", "set", "acme", "lovable.path", w.root / "moved", folder="moved")
        w.bridge("status", folder="moved")
        (w.root / "moved").rename(w.root / "gone")
        w.bridge("project", "remove", "acme", folder="gone")

    def test_a_production_repository_of_two_projects(self):
        w = self.w
        w.git(w.root, "clone", "-q", w.root / "github.git", "other")
        w.bridge("project", "add", "other", "--lovable", w.root / "other", "--production", w.root / "production")
        self.assertIn("acme: Lovable", w.bridge("status"))  # the folder of Lovable is clear
        self.assertIn("more than one project", w.bridge("status", folder="production", code=2))

    def test_status_leaves_nothing_open(self):
        w = self.w
        out = w.bridge("status")
        self.assertIn("Lovable main has nothing that production does not have", out)
        self.assertIn("lovable.project_id", out)
        w.bridge("project", "set", "acme", "lovable.project_id", "p-1")
        w.lovable_push(FILTERS)
        out = w.bridge("status")
        self.assertIn("In Lovable: p-1", out)
        self.assertNotIn("has nothing that production", out)

    def test_it_says_where_requests_go(self):
        w = self.w
        w.bridge("project", "remove", "acme")
        self.assertIn("pull requests on github.com", w.bridge("project", "add", "acme", "--lovable", w.root / "lovable", "--production", w.root / "production"))

    def test_a_record_that_is_not_shared_any_more(self):
        w = self.w
        self.assertIn("git push origin :refs/lovable-git-bridge/state", w.bridge("project", "set", "acme", "share", "false"))
        w.git(w.root / "lovable", "push", "-q", "origin", ":refs/lovable-git-bridge/state")
        w.bridge("start", "Customer filters")
        self.assertEqual(w.git(w.root / "github.git", "for-each-ref", "refs/lovable-git-bridge"), "")

    def test_doctor_sees_who_is_signed_out(self):
        w = self.w
        self.assertNotIn("sign in", w.bridge("doctor"))
        w.rules(**{"signed out": True})
        self.assertIn("sign in", w.bridge("doctor"))

    def test_nothing_is_left_of_a_forgotten_project(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "L"))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "P"))
        w.bridge("import", code=1)
        self.assertIn("import", w.bridge("project", "remove", "acme", code=2))
        w.bridge("import", "--abort")
        w.bridge("project", "remove", "acme")
        self.assertFalse(w.work.exists())
        self.assertEqual(len(w.git(w.root / "lovable", "worktree", "list").splitlines()), 1)

    def test_a_project_can_be_forgotten_and_connected_again(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        self.assertIn("still in progress", w.bridge("project", "remove", "acme", code=2))
        w.bridge("submit", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        w.bridge("project", "remove", "acme")
        self.assertIn("no project is connected yet", w.bridge("status", code=2))
        w.bridge("project", "add", "acme", "--lovable", w.root / "lovable", "--production", w.root / "production")
        self.assertIn("Customer filters (done)", w.bridge("status"))  # the record is in the repository, not in the plugin

    def test_a_project_is_connected_again_with_a_settings_file(self):
        w = self.w
        w.bridge("project", "set", "acme", "checks.lovable", '["true"]')
        w.bridge("project", "set", "acme", "checks.production", '["true"]')
        w.bridge("project", "remove", "acme")
        profile = w.root / "profile.json"
        profile.write_text(json.dumps({"production": {"merge": "squash"}, "checks": {"production": ["true", "echo again"]}}), encoding="utf-8")
        w.bridge("project", "add", "renamed", "--lovable", w.root / "lovable", "--production", w.root / "production", "--profile", profile)
        out = w.bridge("project", "show", "renamed")
        settings = json.loads(out[:out.index("\nNever carried")])["renamed"]
        self.assertEqual(settings["checks"], {"lovable": ["true"], "production": ["true", "echo again"]})  # given goes first, the rest is from the record
        self.assertEqual(settings["production"]["merge"], "squash")

    def test_a_failed_connection_leaves_nothing_behind(self):
        w = self.w
        w.bridge("project", "remove", "acme")
        out = w.python("""
            from bridge.state import State
            from bridge import BridgeError
            from bridge.cli import main
            def broken(*_, **__): raise BridgeError("the record cannot be read")
            State.refresh = broken
            main(["project", "add", "acme", "--lovable", "../lovable", "--production", "../production"])
        """)
        self.assertIn("the record cannot be read", out)
        self.assertIn("No project is connected yet", w.bridge("project", "list"))

    def test_a_project_gets_another_name(self):
        w = self.w
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        before = json.loads(w.bridge("project", "show").split("\nNever carried")[0])["acme"]
        self.assertIn("is now called shop", w.bridge("project", "rename", "acme", "shop"))
        self.assertEqual(json.loads(w.bridge("project", "show").split("\nNever carried")[0]), {"shop": before})
        self.assertFalse(w.work.exists())
        self.assertIn("shop: Lovable", w.bridge("status"))
        self.assertIn("there is no project acme", w.bridge("status", "--project", "acme", code=2))

    def test_another_name_in_the_middle_of_a_delivery(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."))
        w.bridge("import", code=1)
        w.write(w.work / "lovable", {"docs/guide.md": "decided\n"})
        w.bridge("project", "rename", "acme", "shop")
        work = w.home / "bridge/work/shop"
        self.assertEqual(w.git(work / "production", "diff", "--staged", "--name-only"), "src/filters.tsx")  # nothing is lost
        for side in ("lovable", "production"):
            self.assertIn(str(work / side), w.git(w.root / side, "worktree", "list"))
            self.assertNotIn(str(w.work), w.git(w.root / side, "worktree", "list"))
        self.assertIn(str(work / "production"), w.bridge("status"))
        w.bridge("import", "--continue")
        self.assertEqual(w.read("github.git", "docs/guide.md"), "decided\n")
        w.git(work / "production", "commit", "-q", "-m", "Add filters")
        w.bridge("check")
        w.bridge("submit", "--title", "Filters", "--merge", "now")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])

    def test_another_name_after_an_interruption(self):
        """The folder has the new name already, the list of projects not yet."""
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.work.rename(w.home / "bridge/work/shop")
        w.bridge("project", "rename", "acme", "shop")
        self.assertEqual(w.git(w.home / "bridge/work/shop/production", "status", "--short"), "")
        w.bridge("submit", "--merge", "now")
        w.bridge("finish")
        self.same()

    def test_names_that_are_refused(self):
        w = self.w
        w.git(w.root, "clone", "-q", w.root / "github.git", "other")
        w.bridge("project", "add", "other", "--lovable", w.root / "other", "--production", w.root / "production")
        for names, words in ((("acme", "other"), "already"), (("acme", "acme"), "already"), (("acme", "My App"), "small letters"), (("nobody", "shop"), "no project nobody")):
            self.assertIn(words, w.bridge("project", "rename", *names, code=2))
        logs = w.home / "bridge/work/shop/logs"
        logs.mkdir(parents=True)
        (logs / "kept.patch").write_text("somebody's work")
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.bridge("accepted", "--to", w.accept("Customer filters"))
        w.bridge("branch", "feature/filters")
        self.assertIn("in the way", w.bridge("project", "rename", "acme", "shop", code=2))
        self.assertTrue((logs / "kept.patch").exists())
        self.assertIn("acme: Lovable", w.bridge("status"))

    def test_another_name_while_a_clone_is_gone(self):
        w = self.w
        (w.root / "production").rename(w.root / "moved")
        w.bridge("project", "rename", "acme", "shop")
        w.bridge("project", "set", "shop", "production.path", w.root / "moved")
        self.assertIn("shop: Lovable", w.bridge("status"))

    def test_another_target_branch(self):
        w = self.w
        w.git(w.root / "colleague", "push", "-q", "origin", "main:develop")
        w.git(w.root / "production", "fetch", "-q")
        w.bridge("project", "set", "acme", "production.branch", "develop")
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertIsNotNone(w.read("production.git", "src/filters.tsx", "develop"))
        self.assertIsNone(w.read("production.git", "src/filters.tsx", "main"))


class Mergers(Case):
    """Merging in both directions."""

    def test_import_with_a_conflict(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes({**w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."), "src/billing.ts": "x\n"})
        self.assertIn("docs/guide.md", w.bridge("import", code=1))
        self.assertIn("not finished", w.bridge("import", code=1))
        self.assertIn("waits in", w.bridge("status"))
        (w.work / "lovable/docs/guide.md").write_text(w.read("production.git", "docs/guide.md").replace("from production.", "from both."))
        w.bridge("import", "--continue")
        self.assertIn("from both", w.read("github.git", "docs/guide.md"))
        self.assertIsNotNone(w.read("github.git", "src/billing.ts"))
        w.production_changes(w.edit("production", "docs/guide.md", "Third part.", "Third part, longer."))
        w.bridge("import")  # the decision is not asked again
        self.assertIn("from both", w.read("github.git", "docs/guide.md"))
        self.assertIn("longer", w.read("github.git", "docs/guide.md"))

    def test_marks_of_a_conflict_that_were_staged(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "L"))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "P"))
        w.bridge("import", code=1)
        w.git(w.work / "lovable", "add", "-A")
        self.assertIn("places to decide", w.bridge("import", "--continue", code=1))
        self.assertNotIn("<<<<", w.read("github.git", "docs/guide.md"))
        w.git(w.work / "lovable", "commit", "-qam", "Settled, or so I thought")
        self.assertIn("places to decide", w.bridge("import", "--continue", code=1))

    def test_a_file_that_one_side_deleted_needs_a_word(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, better."))
        w.production_changes({"docs/guide.md": None})
        w.bridge("import", code=1)
        self.assertIn("git rm", w.bridge("import", "--continue", code=1))  # there are no marks, so silence is no answer
        w.git(w.work / "lovable", "rm", "-q", "docs/guide.md")
        w.bridge("import", "--continue")
        self.assertIsNone(w.read("github.git", "docs/guide.md"))

    def test_a_picture_that_both_changed_needs_a_word(self):
        w = self.w
        for side, commit in ((w.lovable_push, "one"), (w.production_changes, "one"), (w.lovable_push, "two"), (w.production_changes, "three")):
            side({"public/logo.png": f"\0picture {commit}\0"})
        w.bridge("adopt", "--again")
        w.bridge("import", code=1)
        self.assertIn("public/logo.png", w.bridge("import", "--continue", code=1))
        w.git(w.work / "lovable", "checkout", "--theirs", "public/logo.png")
        w.git(w.work / "lovable", "add", "public/logo.png")
        w.bridge("import", "--continue")
        self.assertIn("three", w.read("github.git", "public/logo.png"))

    def test_settings_of_git_do_not_change_the_result(self):
        w = self.w
        w.config.write_text(w.config.read_text() + "[merge]\n renames = false\n conflictStyle = zdiff3\n[diff]\n renames = false\n noprefix = true\n[push]\n followTags = true\n[submodule]\n recurse = true\n[log]\n showSignature = true\n[color]\n ui = always\n[core]\n quotePath = true\n[status]\n showUntrackedFiles = no\n")
        w.git(w.root / "production", "tag", "-a", "-m", "mine", "my-own-tag")
        w.git(w.root / "lovable", "tag", "-a", "-m", "mine", "my-own-tag")
        w.bridge("project", "set", "acme", "checks.production", '["test -f src/pages/customers.tsx"]')
        w.draft("Customer filters", self.view("  filter(rows);\n"))
        w.production_changes({"src/customers.tsx": None, "src/pages/customers.tsx": w.read("production.git", "src/customers.tsx")})
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertIn("filter(rows)", w.read("production.git", "src/pages/customers.tsx"))
        self.assertEqual(w.git(w.root / "production.git", "tag") + w.git(w.root / "github.git", "tag"), "")
        self.same()

    def test_import_given_up(self):
        w = self.w
        before = w.head("github.git")
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "L"))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "P"))
        w.bridge("import", code=1)
        w.bridge("import", "--abort")
        self.assertNotIn("<<<<", w.read("github.git", "docs/guide.md"))
        self.assertNotEqual(before, w.head("github.git"))
        w.bridge("import", code=1)

    def test_renamed_in_production_changed_in_the_draft(self):
        w = self.w
        w.bridge("project", "set", "acme", "checks.production", '["test -f src/pages/customers.tsx"]')
        w.draft("Customer filters", self.view("  filter(rows);\n"))
        w.production_changes({"src/customers.tsx": None, "src/pages/customers.tsx": w.read("production.git", "src/customers.tsx")})
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertIsNone(w.read("production.git", "src/customers.tsx"))
        self.assertIn("filter(rows)", w.read("production.git", "src/pages/customers.tsx"))
        self.same()

    def test_deleted_in_the_draft(self):
        w = self.w
        w.draft("Drop the layout", {"src/layout.tsx": None})
        w.deliver("Drop the layout", "feature/drop")
        w.bridge("review")
        w.bridge("finish")
        self.assertIsNone(w.read("production.git", "src/layout.tsx"))
        self.same()

    def test_deleted_in_production_and_kept_away(self):
        w = self.w
        w.production_changes({"src/layout.tsx": None})
        w.bridge("import")
        self.assertIsNone(w.read("github.git", "src/layout.tsx"))

    def test_files_that_were_deleted_before_the_project_was_connected(self):
        w = self.w
        w.production_changes({"src/layout.tsx": None})
        w.lovable_push({"docs/guide.md": None})
        w.bridge("adopt", "--again")
        for side in ("lovable", "production"):
            w.git(w.root / side, "pull", "-q", "--ff-only")
        out = w.bridge("engine", "from", "--dry-run")  # the engine reads the same from the histories
        self.assertIn("delete    src/layout.tsx (deleted in production)", out)
        self.assertIn("keep      docs/guide.md (deleted in Lovable)", out)
        w.bridge("import")
        self.assertIsNone(w.read("github.git", "src/layout.tsx"))
        self.assertIsNone(w.read("github.git", "docs/guide.md"))
        w.bridge("start", "The week", "--everything")
        w.bridge("branch", "feature/week")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "The week", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["docs/guide.md"])
        self.same()

    def test_main_moves_while_the_request_is_open(self):
        w = self.w
        w.draft("Customer filters", self.view("  filter(rows);\n"))
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.production_changes(w.edit("production", "src/customers.tsx", "  // view\n", "  // view, sorted\n"))
        tree = w.work / "production"
        w.git(tree, "fetch", "-q")
        w.git(tree, "merge", "-q", "origin/main", ok=(0, 1))
        text = (tree / "src/customers.tsx").read_text()
        if "<<<<<<<" in text:
            text = "".join(line for line in text.splitlines(keepends=True) if not line.startswith(("<<<<<<<", "=======", ">>>>>>>")) and line != "  // view\n")
            (tree / "src/customers.tsx").write_text(text)
        w.git(tree, "add", "-A")
        w.git(tree, "commit", "-q", "--no-edit")
        w.bridge("check")
        w.bridge("submit", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertIn("view, sorted", w.read("github.git", "src/customers.tsx"))
        self.assertIn("filter(rows)", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_nothing_of_the_feature_is_left(self):
        w = self.w
        w.draft("Customer filters", w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from the draft."))
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."))
        tree = w.work / "production"
        w.git(tree, "fetch", "-q")
        w.git(tree, "merge", "-q", "origin/main", ok=(0, 1))
        w.git(tree, "checkout", "--theirs", "docs/guide.md")
        w.git(tree, "add", "docs/guide.md")
        w.git(tree, "commit", "-q", "--no-edit")
        self.assertIn("nothing of the feature is left", w.bridge("check"))
        w.bridge("close", "abandoned", "production has a better one")

    def test_a_correction_from_lovable_during_the_review(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.reviewer("feature/filters", {"docs/filters.md": "# Filters\n"})
        fixed = w.lovable_push({"src/filters.tsx": "export const filters = ['fixed'];\n"}, "Correct the filters")
        w.bridge("more", "--to", fixed)
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.bridge("submit", "--merge", "now")
        self.assertEqual(len(w.requests()), 1)
        w.bridge("review")
        w.bridge("finish")
        self.assertIn("fixed", w.read("production.git", "src/filters.tsx"))
        self.assertIsNotNone(w.read("github.git", "docs/filters.md"))
        self.same()

    def test_lovable_main_moves_while_an_import_waits(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "L"))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "P"))
        w.bridge("import", code=1)
        w.lovable_push({"src/other.ts": "meanwhile\n"})
        (w.work / "lovable/docs/guide.md").write_text(w.read("production.git", "docs/guide.md"))
        w.bridge("import", "--continue")
        self.assertIsNotNone(w.read("github.git", "src/other.ts"))
        self.assertIn("P", w.read("github.git", "docs/guide.md"))

    def test_everything_on_lovable_main_without_a_draft(self):
        w = self.w
        w.lovable_push(FILTERS)
        w.lovable_push(EXPORT)
        w.production_changes({"src/billing.ts": "x\n"})
        self.assertIn("run: import", w.bridge("start", "Work of the week", "--everything", code=1))
        w.bridge("import")
        w.bridge("start", "Work of the week", "--everything")
        w.production_changes({"src/payment.ts": "x\n"})
        w.bridge("import")  # one more in between must not turn into a deletion
        w.bridge("branch", "feature/week")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Work of the week", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/export.ts", "src/filters.tsx"])
        self.same()

    def reject(self, name, files):
        w = self.w
        w.draft(name, files)
        w.deliver(name, f"feature/{name.lower().replace(' ', '-')}", merge="none")
        w.bridge("close", "rejected", "not like this", "--request")
        return w.bridge("status").split(f"{name} (rejected, ")[1].split(")")[0]

    def test_everything_leaves_out_what_was_rejected(self):
        w = self.w
        rejected = self.reject("CSV export", {**EXPORT, **self.view("  exportButton();\n")})
        w.lovable_push({**FILTERS, **w.edit("lovable", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n")}, "Work of the week")
        out = w.bridge("start", "Work of the week", "--everything")
        self.assertIn("CSV export", out)
        self.assertIn(f"--again {rejected}", out)
        w.bridge("branch", "feature/week")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Work of the week", "--merge", "now")
        w.bridge("finish")
        self.assertEqual(w.request_files(2), ["src/customers.tsx", "src/filters.tsx"])
        self.assertNotIn("exportButton", w.read("production.git", "src/customers.tsx"))
        self.assertIn("exportButton", w.read("github.git", "src/customers.tsx"))
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))
        w.bridge("start", "CSV export", "--again", rejected)
        w.bridge("branch", "feature/export-2")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "CSV export", "--merge", "now")
        w.bridge("finish")
        self.assertEqual(w.request_files(3), ["src/customers.tsx", "src/export.ts"])
        self.same()

    def test_everything_when_rejected_work_cannot_be_told_apart(self):
        w = self.w
        self.reject("Paging", w.edit("lovable", "src/customers.tsx", "  const page = 0;\n", "  const page = usePage();\n"))
        w.lovable_push(w.edit("lovable", "src/customers.tsx", "usePage()", "usePage(rows)"), "Page by rows")
        out = w.bridge("start", "Work of the week", "--everything", code=1)
        self.assertIn("src/customers.tsx", out)
        self.assertIn("Paging", out)
        self.assertIn("No delivery is in progress", w.bridge("status"))

    def test_everything_after_a_delivery_was_given_up(self):
        w = self.w
        w.lovable_push(FILTERS)
        w.bridge("start", "Work of the week", "--everything")
        w.bridge("close", "abandoned", "not today")
        self.assertIn("Work of the week (abandoned", w.bridge("status"))
        self.assertIn("src/filters.tsx", w.bridge("start", "Work of the week", "--everything"))  # given up is not rejected

    def test_a_correction_is_not_forgotten(self):
        w = self.w
        rejected = self.reject("CSV export", EXPORT)
        corrected = w.lovable_push({"src/export.ts": "export const csv = (rows) => rows.map(visible).join();\n"}, "Hide the private column")
        w.lovable_push({"src/other.ts": "other\n"}, "Another draft")
        w.bridge("start", "CSV export", "--again", rejected)
        out = w.bridge("branch", "feature/export-2")
        self.assertIn("Hide the private column", out)
        self.assertIn("more --only", out)
        self.assertNotIn("Another draft", out)
        w.commit_feature()
        self.assertIn("Hide the private column", w.bridge("check"))
        self.assertIn("Hide the private column", w.bridge("status"))
        w.bridge("more", "--only", corrected)
        w.commit_feature("Hide the private column")
        self.assertNotIn("Hide the private column", w.bridge("check"))

    def test_status_names_all_that_waits(self):
        w = self.w
        rejected = self.reject("CSV export", EXPORT)
        w.bridge("start", "CSV export 2", "--again", rejected)
        w.bridge("close", "abandoned", "not today")
        self.assertIn("CSV export 2 (abandoned", w.bridge("status"))

    def test_status_does_not_count_what_lovable_has(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        self.assertIn("Lovable has everything from production", w.bridge("status"))
        w.production_changes({"src/billing.ts": "x\n"})
        self.assertIn("1 changed file(s) that Lovable does not have", w.bridge("status"))

    def test_only_some_commits_belong_to_the_feature(self):
        w = self.w
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        first = w.lovable_push(FILTERS)
        w.lovable_push(EXPORT)
        third = w.lovable_push({"src/filters.tsx": "export const filters = [1];\n"})
        w.bridge("accepted", "--only", first, third)
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Filters", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))


class Requests(Case):
    """Which request belongs to a delivery, and what is in it."""

    def test_an_older_request_with_the_same_name_of_a_branch(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        w.git(w.root / "production", "remote", "prune", "origin")  # the merged branch is gone, its name is free again
        w.draft("Customer filters 2", {"src/filters2.tsx": "export const more = [];\n"})
        w.deliver("Customer filters 2", "feature/filters", merge="none")
        self.assertEqual([request["state"] for request in w.requests()], ["MERGED", "OPEN"])
        self.assertIn("pull/2: open", w.bridge("review"))
        w.bridge("submit", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertIsNotNone(w.read("github.git", "src/filters2.tsx"))  # taken for merged, it would be deleted here
        self.assertEqual(w.request_files(2), ["src/filters2.tsx"])
        self.same()

    def test_the_address_of_somebody_elses_request(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        w.draft("CSV export", EXPORT)
        w.deliver("CSV export", "feature/export", merge="none")
        self.assertIn("does not hold", w.bridge("submit", "--url", "https://github.com/acme/app/pull/1", code=2))
        self.assertIn("pull/2: open", w.bridge("review"))

    def test_title_and_description_can_be_corrected(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.bridge("submit", "--title", "Add filters for customers", "--body-file", "-", input="A better text.\n")
        self.assertEqual([(request["title"], request["body"]) for request in w.requests()], [("Add filters for customers", "A better text.\n")])
        w.bridge("submit")
        self.assertEqual(w.requests()[0]["title"], "Add filters for customers")

    def test_import_instead_of_finish(self):
        w = self.w
        w.draft("CSV export", {"src/export.ts": "const date = 'MM/DD/YYYY';\nexport const csv = (rows) => rows.join();\n"})
        w.deliver("CSV export", "feature/export", merge="none")
        w.reviewer("feature/export", {"src/export.ts": "const date = 'YYYY-MM-DD';\nexport const csv = (rows) => rows.join();\n"})
        w.bridge("submit", "--merge", "now")
        out = w.bridge("import", code=1)
        self.assertIn("Run: finish", out)
        w.bridge("finish")  # without a question, although a reviewer changed the feature
        self.same()

    def test_a_reviewer_commits_and_the_clone_knows_only_main(self):
        w = self.w
        w.git(w.root / "production", "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")  # git clone --single-branch
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.reviewer("feature/filters", {"docs/filters.md": "# Filters\n"})
        fixed = w.lovable_push({"src/filters.tsx": "export const filters = ['fixed'];\n"}, "Correct the filters")
        w.bridge("more", "--to", fixed)
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.bridge("submit", "--merge", "now")
        self.assertEqual(w.request_files(1), ["docs/filters.md", "src/filters.tsx"])


    def test_a_branch_that_was_made_by_hand(self):
        w = self.w
        w.lovable_push({**FILTERS, **EXPORT, **self.view("  filter(rows);\n")})
        mine = w.root / "production"
        w.git(mine, "checkout", "-q", "-b", "feature/week")
        w.write("production", {".gitignore": "node_modules\n.cache\n"})
        w.commit("production", "Ignore the cache")
        w.write("production", {**FILTERS, "src/customers.tsx": w.read("github.git", "src/customers.tsx"), "src/export.ts": "export const csv = 'half of it';\n"})
        w.commit("production", "Work of the week")
        w.bridge("start", "Work of the week", "--everything")
        self.assertIn("choose another name", w.bridge("branch", "feature/week", code=2))
        self.assertIn("checked out", w.bridge("branch", "feature/week", "--existing", code=2))
        w.git(mine, "checkout", "-q", "main")
        w.bridge("branch", "feature/week", "--existing")
        out = w.bridge("check")
        self.assertIn("not as the feature has them", out)
        self.assertIn("  src/export.ts", out)
        self.assertNotIn("  src/filters.tsx", out)
        self.assertIn("belong to production alone", out)
        w.write(w.work / "production", EXPORT)
        w.git(w.work / "production", "commit", "-qam", "All of it")
        self.assertNotIn("not as the feature has them", w.bridge("check"))
        w.bridge("submit", "--title", "Work of the week", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), [".gitignore", "src/customers.tsx", "src/export.ts", "src/filters.tsx"])
        self.assertIn(".cache", w.read("production.git", ".gitignore"))
        self.assertNotIn(".cache", w.read("github.git", ".gitignore"))
        self.same()

    def test_a_branch_by_hand_that_does_not_come_from_production(self):
        w = self.w
        w.lovable_push(FILTERS)
        w.git(w.root / "production", "fetch", "-q", w.root / "github.git", "main:from-lovable")
        w.bridge("start", "Filters", "--everything")
        self.assertIn("does not come from production", w.bridge("branch", "from-lovable", "--existing", code=2))

    def test_files_of_production_alone_on_the_branch(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        w.write(w.work / "production", {"Dockerfile": "FROM node:24\n"})
        w.git(w.work / "production", "commit", "-qam", "Filters need a newer Node")
        self.assertIn("belong to production alone", w.bridge("check"))
        w.write(w.work / "production", {".env": "KEY=1\n"})
        w.git(w.work / "production", "add", "-f", ".env")
        w.git(w.work / "production", "commit", "-qm", "Oops")
        self.assertIn(".env", w.bridge("check", code=2))

    def test_an_address_with_a_name_from_the_ssh_settings(self):
        w = self.w
        (w.tools / "ssh").write_text('#!/bin/sh\n[ "$1 $2 $3" = "-G -- github-work" ] && echo "hostname github.com" || echo "hostname $3"\n')
        (w.tools / "ssh").chmod(0o755)
        out = w.python("""
            from bridge.host import parse
            for url in ("git@github-work:acme/app.git", "ssh://git@github-work/acme/app", "git@gitlab.example.com:group/sub/app.git", "https://user:secret@github.com/acme/app.git/", "/srv/git/app.git", "../app.git"):
                print(parse(url))
        """)
        self.assertEqual(out.splitlines(), ["('github.com', 'acme/app')", "('github.com', 'acme/app')", "('gitlab.example.com', 'group/sub/app')", "('github.com', 'acme/app')", "None", "None"])

    def test_an_error_leaves_no_half_made_branch(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        out = w.python("""
            from bridge import BridgeError
            from bridge.files import Files
            from bridge.cli import main
            def broken(*_): raise BridgeError("the disk is full")
            Files.put_on = broken
            main(["branch", "feature/filters"])
        """)
        self.assertIn("the disk is full", out)
        self.assertEqual(w.git(w.root / "production", "branch", "--list", "feature/filters"), "")
        w.bridge("branch", "feature/filters")


    def test_a_correction_on_the_branch_that_was_not_sent(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="when-ready")
        w.write(w.work / "production", {"src/filters.tsx": "export const filters = ['corrected'];\n"})
        w.git(w.work / "production", "commit", "-qam", "Correct the filters")
        self.assertIn("Next: submit", w.bridge("check"))
        self.assertIn("1 commit(s) on feature/filters are not sent yet", w.bridge("status"))
        w.approve(1)  # and the host merges by itself
        self.assertIn("merged without 1 commit(s)", w.bridge("review"))
        self.assertIn("feature/filters", w.bridge("finish"))
        self.assertIn("Correct the filters", w.git(w.root / "production", "log", "-1", "--format=%s", "feature/filters"))  # it is still there
        self.assertNotIn("corrected", w.read("production.git", "src/filters.tsx"))

    def test_a_correction_from_lovable_that_came_too_late(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="when-ready")
        late = w.lovable_push({"src/filters.tsx": "export const filters = ['corrected'];\n", "src/filters.css": ".filters {}\n"}, "Correct the filters")
        w.bridge("more", "--to", late)
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.approve(1)
        self.assertEqual(w.requests()[0]["state"], "OPEN")
        self.assertIn("merged already", w.bridge("submit", code=1))
        self.assertIn(late[:9], w.bridge("finish"))
        self.assertIn("corrected", w.read("github.git", "src/filters.tsx"))  # not taken out, although production does not have it
        self.assertIsNotNone(w.read("github.git", "src/filters.css"))
        self.assertIn("src/filters.css", w.bridge("status"))
        w.bridge("start", "Correct the filters")
        w.bridge("accepted", "--only", late)
        w.bridge("branch", "feature/filters-2")
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.rules(approvals=0)
        w.bridge("submit", "--title", "Correct the filters", "--merge", "now")
        w.bridge("finish")
        self.same()

    def test_closing_a_delivery_whose_request_is_open(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        self.assertIn("still open", w.bridge("close", "rejected", "not now"))
        delivery = w.bridge("status").split("(rejected, ")[1].split(")")[0]
        w.bridge("start", "Customer filters", "--again", delivery)
        w.bridge("branch", "feature/filters-2")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Filters")
        self.assertNotIn("still open", w.bridge("close", "rejected", "not now", "--request"))
        self.assertEqual([request["state"] for request in w.requests()], ["OPEN", "CLOSED"])

    def test_a_request_that_is_merged_after_it_was_closed_here(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.bridge("close", "rejected", "not now")
        w.git(w.root / "colleague", "fetch", "-q")
        w.git(w.root / "colleague", "merge", "-q", "--no-ff", "-m", "Merge it anyway", "origin/feature/filters")
        w.git(w.root / "colleague", "push", "-q", "origin", "main")
        self.assertIn("merged after all", w.bridge("import"))
        out = w.bridge("status")
        self.assertIn("Customer filters (done)", out)
        self.assertNotIn("rejected", out)

    def test_closing_a_delivery_whose_request_is_merged(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        self.assertIn("is merged", w.bridge("close", "rejected", "no", code=2))

    def test_finish_looks_by_itself(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        self.assertIn("a review is required", w.bridge("finish", code=1))
        w.approve(1)
        out = w.bridge("review")
        self.assertIn("nothing is missing", out)
        self.assertIn("submit --merge now", out)
        w.bridge("submit", "--merge", "now")
        w.bridge("finish")
        self.same()

    def test_status_asks_the_host_and_changes_nothing(self):
        w = self.w
        w.rules(approvals=1)
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="when-ready")
        before = w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state")
        self.assertIn("a review is required", w.bridge("status"))
        w.approve(1)
        out = w.bridge("status")
        self.assertIn("pull/1: merged", out)
        self.assertIn("Next: finish", out)
        self.assertEqual(before, w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state"))


class Commits(Case):
    """Which commits on Lovable main are the feature."""

    def start(self):
        self.w.bridge("start", "Customer filters", "--approval", "yes")
        self.w.bridge("accepting")

    def delivered(self, *files):
        w = self.w
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Filters", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), sorted(files))

    def test_a_correction_with_work_of_others_in_between(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.lovable_push(EXPORT, "Another draft")
        fixed = w.lovable_push({"src/filters.tsx": "export const filters = ['fixed'];\n"}, "Correct the filters")
        out = w.bridge("more", code=1)
        self.assertIn("Another draft", out)
        self.assertIn("Correct the filters", out)
        w.bridge("more", "--only", fixed)
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.bridge("submit", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))

    def test_a_correction_after_an_import(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters", merge="none")
        w.production_changes({"src/billing.ts": "x\n"})
        w.bridge("import")
        fixed = w.lovable_push({"src/filters.tsx": "export const filters = ['fixed'];\n"}, "Correct the filters")
        self.assertIn("not on GitHub yet", w.bridge("more", "--to", "1" * 40, code=1))
        base = w.git(w.root / "github.git", "rev-parse", f"{fixed}^")
        w.bridge("more", "--since", base, "--to", fixed, "--wait", "5")  # as Lovable names it; the import in between is not part of it
        w.commit_feature("Correct the filters")
        w.bridge("check")
        w.bridge("submit", "--merge", "now")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])

    def test_accepted_with_a_merge_commit(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.lovable_push(EXPORT, "Another draft")  # on main, before this delivery and not in production
        self.start()
        *_, merged = w.accept_with_a_merge("Customer filters", {"src/filters.tsx": "export const filters = [1];\n"})
        self.assertIn("one more edit", w.bridge("accepted", code=1))
        w.bridge("accepted", "--to", merged)
        self.delivered("src/filters.tsx")
        self.assertIn("[1]", w.read("production.git", "src/filters.tsx"))

    def test_accepted_with_a_merge_commit_and_named_by_its_last_edit(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.lovable_push(EXPORT, "Another draft")
        self.start()
        _, last, _ = w.accept_with_a_merge("Customer filters", {"src/filters.tsx": "export const filters = [1];\n"})
        w.bridge("accepted", "--to", last)
        self.delivered("src/filters.tsx")
        self.assertIn("[1]", w.read("production.git", "src/filters.tsx"))

    def test_a_teammate_merges_main_into_work_of_their_own(self):
        w = self.w
        old = w.head("github.git")
        w.lovable_push({"src/older.ts": "older\n"}, "Another draft, accepted earlier")
        w.draft("Customer filters", FILTERS)
        self.start()
        accepted = w.accept("Customer filters")
        w.teammate_pulls_and_pushes(EXPORT, old)  # "main" is now a side line of main
        out = w.bridge("accepted", code=1)
        self.assertIn("Customer filters", out)
        self.assertIn("work of my own", out)
        w.bridge("accepted", "--to", accepted)
        self.delivered("src/filters.tsx")
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))
        self.assertIsNotNone(w.read("github.git", "src/older.ts"))

    def test_everything_since_the_start_through_such_a_merge(self):
        w = self.w
        old = w.head("github.git")
        w.lovable_push({"src/older.ts": "older\n"}, "Another draft, accepted earlier")
        w.draft("Customer filters", FILTERS)
        self.start()
        w.accept("Customer filters")
        w.teammate_pulls_and_pushes(EXPORT, old)
        w.bridge("accepted", "--to", w.head("github.git"))
        self.delivered("src/export.ts", "src/filters.tsx")  # and not src/older.ts, which was there before

    def test_accepting_needs_an_approval(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--draft", "d1")
        self.assertIn("--approval", w.bridge("status"))
        self.assertIn("no approval", w.bridge("accepting", code=1))
        self.assertIn("(open)", w.bridge("status"))
        w.bridge("accepting", "--approval", "I reviewed it, accept it", "--issue", "ACME-142")
        active = json.loads(w.bridge("status", "--json"))["acme"]["active"]
        self.assertEqual((active["approval"], active["issue"], active["state"]), ("I reviewed it, accept it", "ACME-142", "accepting"))

    def test_the_two_ends_that_lovable_reports(self):
        """get_draft names base_sha and merged_commit_sha. A teammate was faster, after the starting point was fixed."""
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.draft("CSV export", EXPORT)
        self.start()
        base = w.accept("CSV export")
        w.bridge("accepted", "--since", base, "--to", w.accept("Customer filters"))
        self.assertIn("in no delivery: 1 file(s)", w.bridge("status"))
        self.delivered("src/filters.tsx")

    def test_plans_of_lovable_are_no_loose_ends(self):
        w = self.w
        w.lovable_push({".lovable/plan.md": "a plan\n"}, "Update plan")
        w.lovable_push({"src/other.ts": "other\n"}, "Another draft")
        for out in (w.bridge("status"), w.bridge("start", "Customer filters")):
            self.assertIn("Another draft", out)
            self.assertNotIn("Update plan", out)

    def test_waiting_for_a_commit_that_lovable_named(self):
        w = self.w
        cloud = w.root / "cloud"
        self.start()
        w.lovable_push(EXPORT, "Another draft")  # something is there already, but not the one
        w.write("cloud", FILTERS)
        w.commit("cloud", "Customer filters")
        named = w.git(cloud, "rev-parse", "HEAD")
        self.assertIn("not on GitHub yet", w.bridge("accepted", "--to", named, code=1))
        later = threading.Timer(2, w.git, (cloud, "push", "-q", "origin", "main"))
        later.start()
        w.bridge("accepted", "--only", named, "--wait", "30")
        later.join()

    def test_a_draft_that_is_on_main_already(self):
        w = self.w
        w.draft("CSV export", EXPORT)
        w.deliver("CSV export", "feature/export")
        w.bridge("finish")
        early = w.lovable_push(FILTERS, "Customer filters")
        w.lovable_push({"src/other.ts": "other\n"}, "Another draft")
        out = w.bridge("start", "Customer filters")
        self.assertIn("accepted already", out)
        self.assertIn("Another draft", out)
        self.assertNotIn("CSV export", out)
        out = w.bridge("accepted", "--only", early)  # it names its own start
        self.assertIn("1 other commit", out)
        self.assertNotIn("CSV export", out)  # is delivered
        w.bridge("branch", "feature/filters")
        w.commit_feature()
        w.bridge("check")
        w.bridge("submit", "--title", "Filters", "--merge", "now")
        w.bridge("finish")
        self.assertEqual(w.request_files(2), ["src/filters.tsx"])

    def test_what_comes_next_fits_the_moment(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.production_changes({"src/billing.ts": "x\n"})
        w.bridge("start", "Customer filters", "--approval", "yes")
        self.assertIn("Next: import", w.bridge("status"))
        self.assertIn("src/billing.ts", w.bridge("import"))
        self.assertIn("Next: accepting", w.bridge("status"))
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        self.assertIn(str(w.work / "production"), w.bridge("status"))

    def test_a_commit_from_before_the_start(self):
        w = self.w
        before = w.lovable_push(EXPORT, "Another draft")
        w.draft("Customer filters", FILTERS)
        self.start()
        w.accept("Customer filters")
        self.assertIn("before", w.bridge("accepted", "--to", before, code=2))
        self.assertIn("before", w.bridge("accepted", "--only", before, code=2))

    def test_closing_needs_a_clear_outcome(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        self.start()
        self.assertIn("outcome is not recorded", w.bridge("close", "rejected", "no", code=2))
        self.assertIn("outcome is not recorded", w.bridge("close", "abandoned", "no", code=2))
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        self.assertIn("is accepted", w.bridge("close", "unaccepted", "no", code=2))
        w.bridge("close", "abandoned", "not now")
        self.start()
        w.bridge("close", "unaccepted", "Lovable says that it failed")

    def test_lovable_writes_to_a_branch_of_its_own(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        cloud = w.root / "cloud"
        w.git(cloud, "push", "-q", "origin", f"{w.drafts['Customer filters']}:refs/heads/lovable-sync")
        w.bridge("start", "Customer filters", "--approval", "yes")
        self.assertIn("lovable-sync", w.bridge("accepting"))
        self.assertIn("lovable-sync", w.bridge("status"))
        w.git(cloud, "push", "-q", "origin", ":refs/heads/lovable-sync")
        self.assertNotIn("lovable-sync", w.bridge("status"))


class Outages(Case):
    def test_production_does_not_answer(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        (w.root / "production.git").rename(w.root / "away.git")
        self.assertIn("The newest commit known here", w.bridge("branch", "feature/filters", code=2))
        w.bridge("branch", "feature/filters", "--offline")
        w.commit_feature()
        w.bridge("check")
        self.assertIn("needs both remotes", w.bridge("submit", "--title", "x", "--offline", code=2))
        (w.root / "away.git").rename(w.root / "production.git")
        w.production_changes({"src/billing.ts": "meanwhile\n"})
        w.bridge("submit", "--title", "Customer filters", "--merge", "now")
        w.bridge("review")
        w.bridge("finish")
        self.same()

    def test_the_shared_record_cannot_be_written(self):
        w = self.w
        (w.root / "github.git").rename(w.root / "away.git")
        w.bridge("start", "Customer filters", "--offline")
        (w.root / "away.git").rename(w.root / "github.git")
        w.bridge("status")
        self.assertTrue(w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state"))


    def test_what_was_not_committed_is_kept(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.accept("Customer filters")
        w.bridge("accepted", "--to", w.head("github.git"))
        w.bridge("branch", "feature/filters")
        w.write(w.work / "production", {"src/filters.tsx": "an hour of work\n"})
        out = w.bridge("close", "abandoned", "not today")
        patch = next(line for line in out.split() if line.endswith(".patch"))
        self.assertIn("an hour of work", open(patch).read())

    def test_offline_sends_nothing(self):
        w = self.w
        before = w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state")
        self.assertIn("kept on this machine", w.bridge("start", "Customer filters", "--offline"))
        self.assertEqual(before, w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state"))
        w.bridge("status")
        self.assertNotEqual(before, w.git(w.root / "github.git", "rev-parse", "refs/lovable-git-bridge/state"))

    def test_a_server_that_does_not_take_the_record(self):
        w = self.w
        hook = w.root / "github.git/hooks/update"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\ncase "$1" in refs/lovable-git-bridge/*) echo "no such refs here" >&2; exit 1;; esac\n')
        hook.chmod(0o755)
        out = w.bridge("start", "Customer filters")
        self.assertIn("share false", out)
        self.assertIn("“Customer filters” (open)", w.bridge("status"))

    def test_one_project_of_several_does_not_answer(self):
        w, other = self.w, World()
        self.addCleanup(other.close)
        env = {"GIT_CONFIG_GLOBAL": str(w.root / "both")}
        (w.root / "both").write_text(f"[include]\n path = {w.config}\n")
        second = w.root / "second"
        second.mkdir()
        for name in ("lovable", "production"):
            w.git(w.root, "clone", "-q", other.root / {"lovable": "github.git", "production": "production.git"}[name], second / name)
        w.bridge("project", "add", "second", "--lovable", second / "lovable", "--production", second / "production", env=env)
        (w.root / "production.git").rename(w.root / "away.git")
        out = w.bridge("status", "--all", env=env, code=2)
        self.assertIn("does not answer", out)
        self.assertIn("second: Lovable", out)


class OtherMachines(Case):
    """The rules of a project belong to its record, so that nobody delivers without them."""

    def second_machine(self, *more, code=0):
        w = self.w
        for name, address in (("lovable2", "https://github.com/acme/lovable-app.git"), ("production2", "https://github.com/acme/app.git")):
            if not (w.root / name).exists():
                w.git(w.root, "clone", "-q", address, name)
        self.other = {"LOVABLE_GIT_BRIDGE_HOME": str(w.home / "bridge2")}
        return w.bridge("project", "add", "acme", "--lovable", w.root / "lovable2", "--production", w.root / "production2", *more, folder="lovable2", env=self.other, code=code)

    def test_the_rules_come_with_the_record(self):
        w = self.w
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        w.bridge("project", "set", "acme", "never", '["/internal/"]')
        self.assertIn("are taken from its record", self.second_machine())
        out = w.bridge("project", "show", folder="lovable2", env=self.other)
        self.assertIn("project-x", out)
        self.assertIn("/internal/", out)
        self.assertIn(str(w.root / "lovable2"), out)
        self.assertNotIn(str(w.root / "lovable") + '"', out)

    def test_a_setting_that_is_given_wins(self):
        w = self.w
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        self.second_machine("--set", "branch_prefix=topic/")
        out = w.bridge("project", "show", folder="lovable2", env=self.other)
        self.assertIn("topic/", out)
        self.assertIn("project-x", out)

    def test_two_machines_with_different_rules_are_told(self):
        w = self.w
        self.second_machine()
        self.assertNotIn("differ", w.bridge("status", folder="lovable2", env=self.other))
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        self.assertNotIn("differ", w.bridge("status"))
        out = w.bridge("status", folder="lovable2", env=self.other)
        self.assertIn("differ", out)
        self.assertIn("private", out)

    def test_the_record_holds_no_folder_of_this_machine(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertNotIn(str(w.root), w.git(w.root / "github.git", "show", "refs/lovable-git-bridge/state:state.json"))


class Years(Case):
    def test_the_record_stays_small_and_knows_its_oldest_import(self):
        w = self.w
        w.production_changes({"src/billing.ts": "x\n"})
        w.bridge("import")
        out = w.python("""
            import copy, json
            from bridge.flow import Bridge
            from bridge.projects import Projects
            me = Bridge(Projects().get("acme"))
            data = me.state.read().data
            oldest = data["imports"][0]
            data["imports"] += [{**oldest, "commits": [f"{number:040x}"]} for number in range(500)]
            data["deliveries"] += [{"id": f"d{number}", "name": f"Feature {number}", "draft": f"draft-{number}", "issue": "", "state": "done", "ranges": [{"from": "0" * 40, "to": "1" * 40}], "base_moved": True, "steps": [{"when": "now", "state": "done", "what": "x" * 200}] * 12, "checks": {"results": ["x" * 300]}, "pushes": [{"head": "2" * 40, "steps": 1}] * 3} for number in range(500)]
            me.state.save("Years later")
            print(len(json.dumps(data)) < 300_000, len(data["imports"]) <= 50, "steps" in data["deliveries"][-1], "steps" in data["deliveries"][0], data["deliveries"][0]["draft"])
            print([entry[-1] for entry in me.commits_since(data["first"])])
        """)
        self.assertEqual(out.splitlines(), ["True True True False draft-0", "[True]"])


class WithoutSharing(Case):
    share = False

    def test_nothing_of_the_record_leaves_the_machine(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/filters")
        w.bridge("review")
        w.bridge("finish")
        self.assertEqual(w.git(w.root / "github.git", "for-each-ref", "refs/lovable-git-bridge"), "")
        self.same()


if __name__ == "__main__":
    unittest.main()
