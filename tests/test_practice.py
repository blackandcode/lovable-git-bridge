"""The practice project (tests/practice.py), played from beginning to end the way the deliver skill describes it."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from world import ROOT, World


class Practice(unittest.TestCase):
    def start(self, *options):
        folder = Path(tempfile.mkdtemp(prefix="bridge-test-")) / "practice"
        self.addCleanup(shutil.rmtree, folder.parent, True)
        subprocess.run([sys.executable, str(ROOT / "tests/practice.py"), str(folder), *options], check=True, capture_output=True)
        self.folder = folder
        self.w = World("gitlab" if "--gitlab" in options else "github", root=folder)

    def sh(self, line, code=0, folder="lovable"):
        """As in the shell of the developer: only env.sh, nothing from the test."""
        result = subprocess.run(["bash", "-c", f"source '{self.folder}/env.sh' && {line}"], cwd=self.folder / folder, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, f"{line}\n{result.stdout}{result.stderr}")
        return result.stdout + result.stderr

    def deliver(self, draft, name, branch):
        self.sh(f"lovable-git-bridge start '{name}' --draft {draft} --approval 'I reviewed it'")
        self.sh("lovable-git-bridge import")
        self.sh("lovable-git-bridge accepting")
        self.sh(f"lovable accept_draft {draft} || true")
        while (answer := json.loads(self.sh(f"lovable get_draft {draft}")))["status"] != "merged":
            pass
        self.sh(f"lovable-git-bridge accepted --since {answer['base_sha']} --to {answer['merged_commit_sha']}")
        self.sh(f"lovable-git-bridge branch {branch}")
        self.sh(f"git commit -q -m '{name}'", folder="home/bridge/work/acme/production")
        self.sh("lovable-git-bridge check")
        self.sh(f"echo 'What it does.' | lovable-git-bridge submit --title '{name}' --body-file - --merge when-ready")
        self.assertIn("is required", self.sh("lovable-git-bridge review"))
        self.assertIn("approved it", self.sh("colleagues review"))
        self.sh("lovable-git-bridge finish")

    def test_two_deliveries_with_everything_that_happens(self):
        for options in ((), ("--gitlab",)):
            with self.subTest(options=options):
                self.start(*options)
                self.deliver("d-101", "Customer filters", "feature/filters")
                self.assertEqual(self.w.request_files(1), ["src/customers.tsx", "src/filters.tsx"])  # not what the teammate accepted
                self.assertIn("usePage()", self.w.read("github.git", "src/customers.tsx"))  # the bug fix came in meanwhile
                self.deliver("d-102", "CSV export", "feature/export")
                self.assertEqual(self.w.request_files(2), ["package.json", "src/export.ts"])
                self.assertIn("YYYY-MM-DD", self.w.read("github.git", "src/export.ts"))  # from the review
                self.assertIn("src/layout.tsx", self.sh("lovable-git-bridge status"))
                self.assertEqual(self.sh("git status --short"), "")

    def test_setup_by_hand(self):
        self.start("--setup")
        self.assertIn("no project is connected yet", self.sh("lovable-git-bridge status", code=2))
        self.sh(f"lovable-git-bridge project add acme --lovable . --production '{self.folder}/production'")
        out = self.sh("lovable-git-bridge compare")
        for words in ("production is newer (1)", "only in Lovable (1)", "only in production (1)", "both changed it (1)"):
            self.assertIn(words, out)
        self.sh("lovable-git-bridge adopt")
        self.sh("lovable-git-bridge import")
        self.assertIn("src/beta.ts", self.sh("lovable-git-bridge status"))


if __name__ == "__main__":
    unittest.main()
