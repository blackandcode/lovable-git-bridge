"""What an attacker found. Each test is a way in which work was lost, something slipped into production, the bridge said what
was not so, or nothing could go on."""
import json
import os
import shutil
import subprocess
import unittest

from test_scenarios import EXPORT, FILTERS, Case
from world import BLOCK, World


class Attack(Case):
    def accepted(self, name, files):
        w = self.w
        w.bridge("start", name, "--approval", "yes")
        w.bridge("accepting")
        w.draft(name, files)
        head = w.accept(name)
        w.bridge("accepted", "--to", head)
        return head

    def on_branch(self, name, files, branch="feature/x"):
        self.accepted(name, files)
        self.w.bridge("branch", branch)
        return self.w.work / "production"

    def send(self, title="Work", merge="now"):
        self.w.bridge("check")
        return self.w.bridge("submit", "--title", title, "--merge", merge)

    def record(self):
        return json.loads(self.w.git(self.w.root / "lovable", "show", "refs/lovable-git-bridge/state:state.json"))


class LostWork(Attack):
    def test_a_draft_moves_a_file_with_undelivered_work_in_it(self):
        w = self.w
        w.draft("CSV export", self.view("  exportButton(rows); // rejected for now\n"))
        w.deliver("CSV export", "feature/export", merge="none")
        w.bridge("close", "rejected", "it exposes a private column", "--request")
        text = w.read("github.git", "src/customers.tsx")
        w.bridge("project", "set", "acme", "checks.production", "[]")
        w.draft("Pages in folders", {"src/customers.tsx": None, "src/customers/index.tsx": text})
        w.deliver("Pages in folders", "feature/folders")
        w.bridge("finish")
        self.assertNotIn("exportButton", w.read("production.git", "src/customers/index.tsx"))
        self.assertIn("exportButton", w.read("github.git", "src/customers/index.tsx"))
        w.bridge("start", "CSV export", "--again", self.record()["deliveries"][0]["id"])
        w.bridge("branch", "feature/export-2")
        w.commit_feature()
        self.send()
        w.bridge("finish")
        self.assertIn("exportButton", w.read("production.git", "src/customers/index.tsx"))
        self.same()

    def test_what_was_left_out_on_purpose_stays_in_lovable(self):
        w = self.w
        package = w.read("github.git", "package.json").replace('"react": "19.0.0"\n  }', '"csv": "2.0.0",\n    "react": "19.0.0"\n  },\n  "devDependencies": {\n    "lovable-tagger": "1.0.0"\n  }')
        tree = self.on_branch("CSV export", {**EXPORT, "package.json": package, "src/preview.ts": "// only for the preview\n"})
        w.write(tree, {"package.json": w.read("production.git", "package.json").replace('"react": "19.0.0"', '"csv": "2.0.0",\n    "react": "19.0.0"')})
        w.git(tree, "rm", "-qf", "src/preview.ts")
        w.git(tree, "commit", "-qam", "Add the export")
        self.send(merge="none")
        w.reviewer("feature/x", {"src/export.ts": "export const csv = (rows) => rows.map(visible).join();\n"})
        w.bridge("submit", "--merge", "now")
        w.bridge("finish")
        now = json.loads(w.read("github.git", "package.json"))
        self.assertEqual(now["devDependencies"], {"lovable-tagger": "1.0.0"})
        self.assertEqual(now["dependencies"], {"csv": "2.0.0", "react": "19.0.0"})
        self.assertIsNotNone(w.read("github.git", "src/preview.ts"))
        self.assertIn("visible", w.read("github.git", "src/export.ts"))  # the reviewer's change does come back
        self.assertNotIn("tagger", w.read("production.git", "package.json"))
        self.assertIn("src/preview.ts", w.bridge("status"))  # and it is not forgotten

    def test_what_a_reviewer_took_out_leaves_lovable_too(self):
        w = self.w
        w.draft("CSV export", {**EXPORT, "src/debug.ts": "export const debug = true;\n", **self.view("  debugPanel();\n  exportButton();\n")})
        w.deliver("CSV export", "feature/x", merge="none")
        w.reviewer("feature/x", {"src/debug.ts": None, "src/customers.tsx": w.read("production.git", "src/customers.tsx", "feature/x").replace("  debugPanel();\n", "")})
        w.bridge("submit", "--merge", "now")
        w.bridge("finish")
        self.assertIsNone(w.read("github.git", "src/debug.ts"))
        self.assertNotIn("debugPanel", w.read("github.git", "src/customers.tsx"))
        self.assertIn("exportButton", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_a_branch_by_hand_with_half_of_the_files(self):
        w = self.w
        w.lovable_push({**FILTERS, **EXPORT})
        mine = w.root / "production"
        w.git(mine, "checkout", "-q", "-b", "feature/week")
        w.write("production", FILTERS)
        w.commit("production", "Add filters")
        w.git(mine, "checkout", "-q", "main")
        w.bridge("start", "Week", "--everything")
        w.bridge("branch", "feature/week", "--existing")
        self.send()
        w.bridge("finish")
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))
        self.assertIn("src/export.ts", w.bridge("status"))

    def test_a_rule_gets_an_exception_before_finish(self):
        w = self.w
        w.draft("CSV export", {**EXPORT, ".npmrc": "registry=https://npm.example.com\n"})
        w.deliver("CSV export", "feature/x")
        w.bridge("project", "set", "acme", "never", '["!/.npmrc"]')
        w.bridge("finish")
        self.assertIsNotNone(w.read("github.git", ".npmrc"))

    def test_a_decision_when_lovable_main_moves(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."))
        w.bridge("import", code=1)
        w.write(w.work / "lovable", {"docs/guide.md": w.read("production.git", "docs/guide.md").replace("from production.", "AN HOUR OF WORK.")})
        w.lovable_push(w.edit("lovable", "docs/guide.md", "from Lovable.", "from Lovable, better."))
        self.assertIn("docs/guide.md", w.bridge("import", "--continue", code=1))
        self.assertIn("AN HOUR OF WORK", (w.work / "lovable/docs/guide.md").read_text())  # it is in the question
        w.write(w.work / "lovable", {"docs/guide.md": w.read("production.git", "docs/guide.md").replace("from production.", "AN HOUR OF WORK, better.")})
        w.bridge("import", "--continue")
        self.assertIn("AN HOUR OF WORK, better.", w.read("github.git", "docs/guide.md"))
        self.assertIn("everything", w.bridge("import"))

    def test_a_correction_in_an_import_when_lovable_main_moves(self):
        w = self.w
        w.bridge("project", "set", "acme", "checks.lovable", '["test ! -e broken"]')
        w.lovable_push({"broken": "x\n"})
        w.production_changes({"src/billing.ts": "x\n"})
        w.bridge("import", code=1)
        tree = w.work / "lovable"
        w.git(tree, "rm", "-q", "broken")
        w.write(tree, {"src/fix.ts": "HALF AN HOUR\n"})
        w.git(tree, "add", "-A")
        w.git(tree, "commit", "-qm", "My correction")
        w.lovable_push({"broken": "changed by Lovable meanwhile\n"})
        w.bridge("import", "--continue", code=1)
        w.git(tree, "rm", "-q", "broken")
        w.bridge("import", "--continue")
        self.assertIn("HALF AN HOUR", w.read("github.git", "src/fix.ts"))
        self.assertIn("My correction", w.git(w.root / "github.git", "log", "--format=%s", "main"))

    def test_uncommitted_files_are_kept_as_a_patch(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/x")
        w.write(w.work / "production", {"src/idea.ts": "AN IDEA\n"})
        out = w.bridge("finish")
        self.assertIn("AN IDEA", open(next(word for word in out.split() if word.endswith(".patch"))).read())

    def test_a_private_file_of_the_developer_that_git_ignores(self):
        w = self.w
        w.lovable_push({".gitignore": "node_modules\ndist\n/src/settings.local.ts\n/notes/\n"}, "Ignore personal files")
        w.git(w.root / "lovable", "pull", "-q", "--ff-only")
        w.write("lovable", {"src/settings.local.ts": "// MY OWN KEYS\n", "notes/todo.md": "MY OWN NOTES\n"})
        w.production_changes({"src/settings.local.ts": "export const settings = {};\n", "notes/todo.md": "# Team\n"})
        self.assertIn("left as it is", w.bridge("import"))
        self.assertIn("MY OWN KEYS", (w.root / "lovable/src/settings.local.ts").read_text())
        self.assertIn("MY OWN NOTES", (w.root / "lovable/notes/todo.md").read_text())

    def test_a_worktree_of_the_developer_that_is_not_there_now(self):
        for side in ("lovable", "production"):
            with self.subTest(side=side):
                w = World()
                self.addCleanup(w.close)
                (w.root / "usb").mkdir()
                own = w.root / "usb/experiment"
                w.git(w.root / side, "worktree", "add", "-q", "--detach", own)
                (w.root / "usb").rename(w.root / "unplugged")
                w.production_changes({"src/billing.ts": "x\n"})
                w.bridge("import")
                w.draft("Customer filters", FILTERS)
                w.deliver("Customer filters", "feature/x")
                w.bridge("finish")
                (w.root / "unplugged").rename(w.root / "usb")
                self.assertEqual(w.git(own, "status", "--short"), "")

    def test_take_back_after_an_import_in_which_the_feature_won(self):
        w = self.w
        line = "  const page = 0;\n"
        w.draft("CSV export", {**EXPORT, **w.edit("lovable", "src/customers.tsx", line, "  const page = exporting ? all : 0;\n")})
        w.deliver("CSV export", "feature/x", merge="none")
        w.bridge("close", "rejected", "not now", "--request")
        w.production_changes(w.edit("production", "src/customers.tsx", line, "  const page = SECURITY_FIX(0);\n"), "Security fix")
        w.bridge("import", code=1)
        w.write(w.work / "lovable", {"src/customers.tsx": w.read("github.git", "src/customers.tsx")})  # the feature's line stays for now
        w.bridge("import", "--continue")
        self.assertIn("src/customers.tsx", w.bridge("take-back", self.record()["deliveries"][0]["id"], code=1))
        self.assertNotIn(line, w.read("github.git", "src/customers.tsx"))  # production's older text would be there

    def test_take_back_restores_what_production_has_now(self):
        w = self.w
        w.draft("CSV export", {**EXPORT, **self.view("  exportButton();\n")})
        w.deliver("CSV export", "feature/x", merge="none")
        w.bridge("close", "rejected", "not now", "--request")
        w.production_changes(w.edit("production", "src/customers.tsx", "  const page = 0;\n", "  const page = SECURITY_FIX(0);\n"))
        w.bridge("import")
        w.bridge("take-back", self.record()["deliveries"][0]["id"])
        self.assertIn("SECURITY_FIX", w.read("github.git", "src/customers.tsx"))
        self.same()

    def test_take_back_that_was_interrupted_after_its_push(self):
        w = self.w
        w.draft("CSV export", EXPORT)
        w.deliver("CSV export", "feature/x", merge="none")
        w.bridge("close", "rejected", "not now", "--request")
        delivery, before = self.record()["deliveries"][0]["id"], w.git(w.root / "lovable", "rev-parse", "refs/lovable-git-bridge/state")
        w.bridge("take-back", delivery)
        for folder in ("lovable", "github.git"):  # as if the record had not been written any more
            w.git(w.root / folder, "update-ref", "refs/lovable-git-bridge/state", before)
        w.bridge("take-back", delivery)
        self.assertNotIn("Take back", w.bridge("status"))  # the bridge knows its own commit
        self.assertIsNone(w.read("github.git", "src/export.ts"))


class FalseClaims(Attack):
    def test_a_merge_driver_that_keeps_ours(self):
        w = self.w
        w.config.write_text(w.config.read_text() + '[merge "ours"]\n driver = true\n')
        w.production_changes({".gitattributes": "package.json merge=ours\n"})
        w.bridge("import")
        w.lovable_push(w.edit("lovable", "package.json", '"test": "true"', '"test": "vitest"'))
        w.production_changes(w.edit("production", "package.json", '"react": "19.0.0"', '"react": "19.0.1"'), "SECURITY: react 19.0.1")
        w.bridge("import")
        self.assertIn("19.0.1", w.read("github.git", "package.json"))
        self.assertIn("vitest", w.read("github.git", "package.json"))

    def test_a_waiting_import_that_somebody_emptied(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes({**w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."), **w.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, SECURITY_FIX)"), "src/billing.ts": "x\n"})
        w.bridge("import", code=1)
        w.git(w.work / "lovable", "reset", "-q", "--hard")
        out = w.bridge("import", "--continue", code=1)
        self.assertIn("src/api.ts", out)
        self.assertIn("src/billing.ts", out)
        w.bridge("import", "--abort")
        w.bridge("import", code=1)
        w.git(w.work / "lovable", "checkout", "HEAD", "--", "src/api.ts")
        w.git(w.work / "lovable", "checkout", "--ours", "docs/guide.md")
        w.git(w.work / "lovable", "add", "docs/guide.md")
        self.assertIn("--without src/api.ts", w.bridge("import", "--continue", code=1))
        w.bridge("import", "--continue", "--without", "src/api.ts")  # a decision, and said so
        self.assertNotIn("SECURITY_FIX", w.read("github.git", "src/api.ts"))
        self.assertIsNotNone(w.read("github.git", "src/billing.ts"))

    def test_somebody_restores_an_older_version_in_lovable(self):
        w = self.w
        old = w.read("github.git", "src/api.ts")
        w.production_changes(w.edit("production", "src/api.ts", "fetchRows(page)", "fetchRows(page, SECURITY_FIX)"))
        w.bridge("import")
        w.lovable_push({"src/api.ts": old}, "Restored version of yesterday")
        w.lovable_push(FILTERS, "Filters")
        self.assertIn("src/api.ts", w.bridge("status").split("Attention")[1])
        self.assertIn("import --again src/api.ts", w.bridge("import"))
        self.assertIn("--meant src/api.ts", w.bridge("start", "Work of the week", "--everything", code=1))
        w.bridge("start", "Work of the week", "--everything", "--meant", "src/api.ts")
        w.bridge("close", "abandoned", "it was not meant after all")
        w.bridge("import", "--again", "src/api.ts")
        self.assertIn("SECURITY_FIX", w.read("github.git", "src/api.ts"))
        self.assertNotIn("Attention", w.bridge("status"))
        w.bridge("start", "Work of the week", "--everything")
        w.bridge("branch", "feature/week")
        w.commit_feature()
        self.send()
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])

    def test_production_takes_the_feature_back_before_finish(self):
        w = self.w
        w.draft("Customer filters", {**FILTERS, **self.view("  filter(rows);\n")})
        w.deliver("Customer filters", "feature/x")
        colleague = w.root / "colleague"
        w.git(colleague, "pull", "-q", "--ff-only")
        w.git(colleague, "revert", "--no-edit", "-m", "1", "HEAD")
        w.git(colleague, "push", "-q")
        self.assertIn("took it back", w.bridge("finish", code=1))
        self.assertIsNotNone(w.read("github.git", "src/filters.tsx"))
        w.bridge("close", "rejected", "it broke the page")
        w.production_changes({"src/billing.ts": "x\n"})
        self.assertNotIn("merged after all", w.bridge("import"))
        self.assertIsNotNone(w.read("github.git", "src/filters.tsx"))
        w.bridge("start", "Customer filters", "--again", self.record()["deliveries"][0]["id"])
        w.bridge("branch", "feature/y")
        w.commit_feature()
        self.send()
        w.bridge("finish")
        self.assertIsNotNone(w.read("production.git", "src/filters.tsx"))
        self.same()

    def test_the_host_knows_better_than_the_developer(self):
        w = self.w
        w.draft("Week", {**FILTERS, **EXPORT})
        w.deliver("Week", "feature/x", merge="none")
        w.production_changes(FILTERS, "Colleague: filters, taken from the request")
        self.assertIn("open", w.bridge("review", "--merged", code=2))
        w.bridge("submit", "--merge", "now")
        w.bridge("finish")
        self.assertIsNotNone(w.read("github.git", "src/export.ts"))

    def test_the_server_refuses_for_a_reason_of_its_own(self):
        w = self.w
        hook = w.root / "production.git/hooks/pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\necho "the message must name an issue" >&2\nexit 1\n')
        hook.chmod(0o755)
        self.on_branch("Customer filters", FILTERS)
        w.commit_feature()
        w.bridge("check")
        out = w.bridge("submit", "--title", "x", code=2)
        self.assertIn("must name an issue", out)
        self.assertNotIn("reviewer", out)

    def test_the_branch_was_deleted_on_the_server(self):
        w = self.w
        w.draft("Customer filters", FILTERS)
        w.deliver("Customer filters", "feature/x", merge="none")
        w.git(w.root, "--git-dir", w.root / "production.git", "update-ref", "-d", "refs/heads/feature/x")
        store = w.root / "requests.json"
        store.write_text(store.read_text().replace('"OPEN"', '"CLOSED"'))
        self.assertIn("closed", w.bridge("review"))
        w.bridge("submit", "--title", "Once more")
        self.assertTrue(w.head("production.git", "feature/x"))
        self.assertEqual([request["state"] for request in w.requests()], ["CLOSED", "OPEN"])

    def test_giving_up_an_import_that_is_pushed_already(self):
        w = self.w
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."))
        w.bridge("import", code=1)
        w.write(w.work / "lovable", {"docs/guide.md": "decided\n"})
        w.git(w.work / "lovable", "add", "-A")
        w.git(w.work / "lovable", "commit", "-qm", "Bring in production")
        w.git(w.work / "lovable", "push", "-q", "origin", "HEAD:main")  # then the machine was switched off
        w.lovable_push({"src/other.ts": "x\n"})
        self.assertIn("on Lovable main already", w.bridge("import", "--abort", code=1))
        w.bridge("import", "--continue")
        self.assertEqual(w.read("github.git", "docs/guide.md"), "decided\n")
        self.assertIn("everything", w.bridge("import"))

    def test_the_record_is_newer_than_what_was_fetched(self):
        w = self.w
        clone = w.root / "lovable"
        w.git(clone, "config", "remote.origin.uploadpack", f"{w.root}/upload")
        (w.root / "upload").write_text(f"""#!/bin/sh
# another machine finishes an import while this one looks
if mkdir {w.root}/once 2>/dev/null; then (cd {w.root}/lovable2 && LOVABLE_GIT_BRIDGE_HOME={w.home}/bridge2 {w.env.get('BRIDGE', '')} >{w.root}/other 2>&1 </dev/null); fi
exec git-upload-pack "$@"
""")
        os.chmod(w.root / "upload", 0o755)
        for name, address in (("lovable2", "https://github.com/acme/lovable-app.git"), ("production2", "https://github.com/acme/app.git")):
            w.git(w.root, "clone", "-q", address, name)
        other = {"LOVABLE_GIT_BRIDGE_HOME": str(w.home / "bridge2")}
        w.bridge("project", "add", "acme", "--lovable", w.root / "lovable2", "--production", w.root / "production2", folder="lovable2", env=other)
        w.production_changes({"src/billing.ts": "x\n"})
        from world import ROOT

        text = (w.root / "upload").read_text().replace(f"LOVABLE_GIT_BRIDGE_HOME={w.home}/bridge2 ", f"LOVABLE_GIT_BRIDGE_HOME={w.home}/bridge2 {ROOT}/bin/lovable-git-bridge import")
        (w.root / "upload").write_text(text)
        self.assertNotIn("another repository", w.bridge("status"))


class IntoProduction(Attack):
    def test_the_main_branch_is_not_taken_over(self):
        w = self.w
        w.git(w.root / "colleague", "push", "-q", "origin", "main:develop")
        w.lovable_push(FILTERS)
        mine = w.root / "production"
        w.git(mine, "fetch", "-q")
        w.write("production", FILTERS)
        w.commit("production", "Add filters")
        w.git(mine, "branch", "-q", "develop", "main")
        w.git(mine, "checkout", "-q", "--detach")
        w.bridge("start", "Filters", "--everything")
        for branch in ("main", "develop"):
            before = w.head("production.git", branch)
            w.bridge("branch", branch, "--existing", code=2)
            self.assertEqual(before, w.head("production.git", branch))
        self.assertTrue(w.git(mine, "rev-parse", "main"))

    def test_a_branch_without_a_commit_of_its_own(self):
        w = self.w
        w.git(w.root / "production", "branch", "-q", "feature/x")
        self.accepted("Customer filters", FILTERS)
        self.assertIn("no commit of its own", w.bridge("branch", "feature/x", "--existing", code=2))

    def test_a_branch_by_hand_that_is_merged_already(self):
        w = self.w
        w.lovable_push(FILTERS)
        mine, colleague = w.root / "production", w.root / "colleague"
        w.git(mine, "checkout", "-q", "-b", "feature/x")
        w.write("production", FILTERS)
        w.commit("production", "Add filters")
        w.git(mine, "push", "-q", "origin", "feature/x")
        w.git(mine, "checkout", "-q", "main")
        w.git(colleague, "fetch", "-q")
        w.git(colleague, "merge", "-q", "--no-ff", "-m", "Merge", "origin/feature/x")
        w.git(colleague, "push", "-q")
        w.bridge("import")
        w.lovable_push(EXPORT)
        w.bridge("start", "Rest", "--everything")
        self.assertIn("no commit of its own", w.bridge("branch", "feature/x", "--existing", code=2))

    def test_the_block_of_lovable_under_another_name(self):
        w = self.w
        w.draft("Move the rules", {"AGENTS.md": None, "docs/rules.md": w.read("github.git", "AGENTS.md")})
        w.bridge("start", "Move the rules", "--approval", "yes")
        w.bridge("accepting")
        w.bridge("accepted", "--to", w.accept("Move the rules"))
        w.bridge("branch", "feature/x")
        w.commit_feature()
        out = w.bridge("check", code=2)
        self.assertIn("docs/rules.md:1", out)
        self.assertIn("blocks", out)

    def test_the_block_of_lovable_copied_by_hand(self):
        w = self.w
        w.lovable_push({**FILTERS, "AGENTS.md": w.read("github.git", "AGENTS.md").replace("rule 2", "rule 2, sharper")})
        w.git(w.root / "production", "checkout", "-q", "-b", "feature/x")
        w.write("production", {**FILTERS, "AGENTS.md": w.read("github.git", "AGENTS.md")})
        w.commit("production", "Add filters")
        w.git(w.root / "production", "checkout", "-q", "main")
        w.bridge("start", "Week", "--everything")
        w.bridge("branch", "feature/x", "--existing")
        self.assertIn("AGENTS.md", w.bridge("check", code=2))
        w.bridge("status")
        w.bridge("close", "abandoned", "not today")

    def test_a_file_that_holds_only_the_block(self):
        w = self.w
        w.production_changes({"AGENTS.md": None})
        w.lovable_push({"AGENTS.md": None})
        w.bridge("adopt", "--again")
        w.draft("Customer filters", {**FILTERS, "AGENTS.md": BLOCK.rstrip("\n") + "\n"})
        w.deliver("Customer filters", "feature/x")
        self.assertEqual(w.request_files(1), ["src/filters.tsx"])
        w.bridge("finish")
        self.assertIn("LOVABLE:BEGIN", w.read("github.git", "AGENTS.md"))

    def test_text_on_the_line_of_a_mark(self):
        w = self.w
        w.lovable_push({"AGENTS.md": w.read("github.git", "AGENTS.md").replace("<!-- LOVABLE:END -->\n\n# Rules", "<!-- LOVABLE:END --> # Rules")})
        self.assertIn("does not look as expected", w.bridge("compare", code=2))

    def test_the_block_at_the_end_changes_nothing_else(self):
        w = self.w
        plain = w.read("production.git", "AGENTS.md")
        w.lovable_push({"AGENTS.md": plain})
        tree = self.on_branch("Customer filters", {**FILTERS, "AGENTS.md": plain + "\n" + BLOCK.rstrip("\n") + "\n"})
        self.assertEqual(w.git(tree, "diff", "--staged", "--name-only"), "src/filters.tsx")

    def test_a_secret_in_a_file_that_production_has(self):
        w = self.w
        w.production_changes({".env.staging": "KEY=\n"})
        tree = self.on_branch("Customer filters", FILTERS)
        w.write(tree, {".env.staging": "KEY=made-up\n"})
        w.git(tree, "commit", "-qam", "Add filters")
        self.assertIn(".env.staging", w.bridge("check", code=2))

    def test_a_machine_with_older_rules(self):
        w = self.w
        for name, address in (("lovable2", "https://github.com/acme/lovable-app.git"), ("production2", "https://github.com/acme/app.git")):
            w.git(w.root, "clone", "-q", address, name)
        other = {"LOVABLE_GIT_BRIDGE_HOME": str(w.home / "bridge2")}
        there = {"folder": "lovable2", "env": other}
        w.bridge("project", "add", "acme", "--lovable", w.root / "lovable2", "--production", w.root / "production2", **there)
        w.bridge("project", "set", "acme", "never", '["/internal/"]')
        w.bridge("project", "set", "acme", "private", '["project-x"]')
        w.bridge("start", "Customer filters", "--approval", "yes", **there)
        w.bridge("accepting", **there)
        w.draft("F", {"src/filters.tsx": "// project-x\n", "internal/prices.md": "purchase prices\n"})
        w.bridge("accepted", "--to", w.accept("F"), **there)
        w.bridge("branch", "feature/x", **there)
        tree = w.home / "bridge2/work/acme/production"
        self.assertEqual(w.git(tree, "diff", "--staged", "--name-only"), "src/filters.tsx")
        w.git(tree, "commit", "-qm", "Add filters")
        self.assertIn("project-x", w.bridge("check", code=2, **there))

    def test_a_rule_that_is_added_while_an_import_waits(self):
        w = self.w
        for push in (w.production_changes, w.lovable_push):
            push({"deploy/keys.txt": "a\n", "deploy/other.txt": "a\n"})
        w.bridge("adopt", "--again")
        w.lovable_push({"deploy/keys.txt": "lovable\n"})
        w.production_changes({"deploy/keys.txt": "SECRET\n", "deploy/other.txt": "SECRET 2\n"})
        w.bridge("import", code=1)
        w.bridge("project", "set", "acme", "never", '["/deploy/"]')
        w.git(w.work / "lovable", "checkout", "--ours", "deploy/keys.txt")
        w.git(w.work / "lovable", "add", "deploy/keys.txt")
        self.assertIn("deploy/other.txt", w.bridge("import", "--continue", code=1))
        self.assertEqual(w.read("github.git", "deploy/other.txt"), "a\n")

    def test_marks_of_another_size(self):
        w = self.w
        w.production_changes({".gitattributes": "*.md conflict-marker-size=32\n"})
        w.bridge("import")
        w.lovable_push(w.edit("lovable", "docs/guide.md", "Second part.", "Second part, from Lovable."))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, from production."))
        w.bridge("import", code=1)
        w.git(w.work / "lovable", "add", "docs/guide.md")
        self.assertIn("places to decide", w.bridge("import", "--continue", code=1))

    def test_optional_checks_that_are_still_running(self):
        w = self.w
        w.rules(running=["lint"])
        w.draft("Customer filters", FILTERS)
        w.bridge("start", "Customer filters", "--approval", "yes")
        w.bridge("accepting")
        w.bridge("accepted", "--to", w.accept("Customer filters"))
        w.bridge("branch", "feature/x")
        w.commit_feature()
        w.bridge("check")
        self.assertIn("running: lint", w.bridge("submit", "--title", "x", "--merge", "when-ready", code=1))
        self.assertEqual(w.requests()[0]["state"], "OPEN")
        self.assertNotIn("nothing is missing", w.bridge("review"))
        w.rules(running=[])
        w.bridge("submit", "--merge", "when-ready")
        self.assertEqual(w.requests()[0]["state"], "MERGED")


class DeadEnds(Attack):
    def split(self):
        text = lambda name: "".join(f"export const {name}{number} = {number};\n" for number in range(12))
        names = ("bar", "line", "form", "input")
        old = {f"src/widgets/{name}.ts": text(name) for name in names}
        for push in (self.w.production_changes, self.w.lovable_push):
            push(old)
        self.w.bridge("adopt", "--again")
        return {**dict.fromkeys(old), **{f"src/{'charts' if name in names[:2] else 'forms'}/{name}.ts": text(name) for name in names}}, {"src/widgets/table.ts": text("table")}

    def test_a_folder_that_was_split(self):
        w = self.w
        sorted_, table = self.split()
        w.lovable_push(sorted_, "Sort the widgets")
        w.production_changes(table)
        w.bridge("import")
        self.assertIsNotNone(w.read("github.git", "src/widgets/table.ts"))
        self.assertIsNotNone(w.read("github.git", "src/charts/bar.ts"))

    def test_a_draft_that_splits_a_folder(self):
        w = self.w
        sorted_, table = self.split()
        self.accepted("Two folders", sorted_)
        w.production_changes(table)
        w.bridge("branch", "feature/x")
        w.commit_feature()
        self.send()
        w.bridge("finish")
        self.same()

    def test_the_folder_of_the_branch_was_deleted(self):
        w = self.w
        self.on_branch("Customer filters", FILTERS)
        shutil.rmtree(w.work / "production")
        self.assertIn("branch", w.bridge("check", code=1))
        tree = w.work / "production"
        w.bridge("branch", "feature/x")
        self.assertEqual(w.git(tree, "diff", "--staged", "--name-only"), "src/filters.tsx")
        w.commit_feature()
        shutil.rmtree(tree)
        w.bridge("check")  # what was committed is still there

    def test_the_folder_was_deleted_in_the_middle_of_a_conflict(self):
        w = self.w
        self.accepted("Guide", w.edit("lovable", "docs/guide.md", "Second part.", "Second part, Lovable."))
        w.production_changes(w.edit("production", "docs/guide.md", "Second part.", "Second part, production."))
        w.bridge("branch", "feature/x", code=1)
        shutil.rmtree(w.work / "production")
        self.assertIn("branch", w.bridge("branch", "--continue", code=1))
        self.assertIn("docs/guide.md", w.bridge("branch", "feature/x", code=1))
        w.write(w.work / "production", {"docs/guide.md": "both\n"})
        w.bridge("branch", "--continue")

    def test_a_branch_that_was_interrupted(self):
        w = self.w
        self.accepted("Customer filters", FILTERS)
        w.git(w.root / "production", "worktree", "add", "-q", "-b", "feature/x", w.work / "production", "origin/main")  # as far as it came
        w.bridge("branch", "feature/x")
        self.assertEqual(w.git(w.work / "production", "diff", "--staged", "--name-only"), "src/filters.tsx")

    def test_a_name_that_is_not_utf_8(self):
        w = self.w
        lines = "".join(f"line {number}\n" for number in range(20))
        write = lambda clone, text: open(os.fsencode(w.root / clone) + b"/docs/caf\xe9.md", "w").write(text)
        write("colleague", lines)
        w.commit("colleague", "A name in Latin-1")
        w.git(w.root / "colleague", "push", "-q")
        w.bridge("import")
        w.git(w.root / "cloud", "pull", "-q", "--ff-only")
        for clone in ("cloud", "colleague"):
            write(clone, lines.replace("line 5\n", f"line 5 {clone}\n"))
            w.commit(clone, "change")
            w.git(w.root / clone, "push", "-q")
        for arguments, words in ((["import"], b"Settle them"), (["status"], b"waits in"), (["import", "--continue"], b"places to decide"), (["import", "--abort"], b"given up")):
            from world import ROOT

            result = subprocess.run([str(ROOT / "bin/lovable-git-bridge"), *arguments], cwd=w.root / "lovable", env=w.env, capture_output=True)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertIn(words, result.stdout + result.stderr)

    def test_two_records(self):
        w = self.w
        for name, address in (("lovable2", "https://github.com/acme/lovable-app.git"), ("production2", "https://github.com/acme/app.git")):
            w.git(w.root, "clone", "-q", address, name)
        there = {"folder": "lovable2", "env": {"LOVABLE_GIT_BRIDGE_HOME": str(w.home / "bridge2")}}
        w.bridge("project", "add", "acme", "--lovable", w.root / "lovable2", "--production", w.root / "production2", **there)
        w.bridge("start", "Mine", "--offline")
        w.bridge("start", "Theirs", **there)
        self.assertIn("record mine", w.bridge("status", code=2))
        w.bridge("record", "mine")
        self.assertIn("“Mine”", w.bridge("status"))
        self.assertIn("“Mine”", w.bridge("status", **there))
        w.bridge("close", "abandoned", "no", "--offline")
        w.bridge("close", "abandoned", "no, on the other machine", **there)
        w.bridge("record", "theirs")
        w.bridge("start", "Next")

    def test_the_starting_point_does_not_get_lost(self):
        """A call of git fails in the wrong moment. That must not be written down as "both have nothing in common"."""
        w = self.w
        before = w.git(w.root / "lovable", "rev-parse", "refs/lovable-git-bridge/state:base")
        out = w.python("""
            from bridge.cli import main
            from bridge.git import Git
            real = Git.run
            def broken(self, *args, **options):
                result = real(self, *args, **options)
                if args[-1].endswith(":base"): result.returncode, result.stdout = 128, ""
                return result
            Git.run = broken
            print(main(["start", "Customer filters"]))
        """)
        self.assertIn("2", out.splitlines())
        self.assertEqual(before, w.git(w.root / "lovable", "rev-parse", "refs/lovable-git-bridge/state:base"))


if __name__ == "__main__":
    unittest.main()
