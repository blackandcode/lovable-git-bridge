"""What the documents and skills name must exist: commands with their options, links, tests and cases."""
import contextlib
import io
import re
import shlex
import unittest
from pathlib import Path

from bridge.cli import parser

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = [ROOT / "README.md", *sorted(ROOT.glob("docs/**/*.md")), *sorted(ROOT.glob("skills/**/*.md")), ROOT / "engine/PROCEDURE.md"]


def spans(text):
    """Pieces of code: the lines of code blocks, and what stands between backticks."""
    blocks = re.findall(r"^```\w*\n(.*?)^```", text, re.M | re.S)
    for block in blocks:
        yield from block.replace("\\\n", " ").splitlines()
    yield from re.findall(r"`([^`\n]+)`", re.sub(r"^```\w*\n.*?^```", "", text, flags=re.M | re.S))


class Documents(unittest.TestCase):
    def test_commands(self):
        known = next(action for action in parser()._actions if action.dest == "command").choices
        found = 0
        for document in DOCUMENTS:
            for span in spans(document.read_text(encoding="utf-8")):
                named = span.startswith("lovable-git-bridge ")
                words = span.removeprefix("lovable-git-bridge ").split("<<")[0]
                first = words.split(" ")[0]
                if not named and (first not in known or " -" not in words or document.name == "PROCEDURE.md"):
                    continue
                if first == "engine":
                    continue  # its options belong to engine/sync.sh, whose cases run PROCEDURE.md
                arguments = ["x" if word == "…" else word for word in shlex.split(words, comments=True)]
                if arguments == ["project"]:
                    continue
                said = io.StringIO()
                with self.subTest(document=document.name, command=span), contextlib.redirect_stderr(said), contextlib.redirect_stdout(said):
                    try:
                        parser().parse_args([re.sub(r"^\d+$", "1", word) if word != "SECONDS" else "1" for word in arguments])
                    except SystemExit as end:
                        if end.code:
                            self.fail(f"{document.name}: {span}\n{said.getvalue()}")
                found += 1
        self.assertGreater(found, 40)

    def test_links(self):
        for document in DOCUMENTS:
            text = document.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if target.startswith(("http", "link")):
                    continue
                name, _, heading = target.partition("#")
                file = ROOT / name.removeprefix("${CLAUDE_PLUGIN_ROOT}/") if name.startswith("$") else document.parent / name if name else document
                with self.subTest(document=document.name, link=target):
                    self.assertTrue(file.exists(), f"{document.name} links {target}")
                    if heading:
                        headings = [re.sub(r"[^a-z0-9 -]", "", line.lstrip("# ").lower()).replace(" ", "-") for line in file.read_text(encoding="utf-8").splitlines() if line.startswith("#")]
                        self.assertIn(heading, headings)

    def test_tests_and_cases_that_are_named(self):
        text = (ROOT / "docs/development/known-problems.md").read_text(encoding="utf-8")
        tests = "".join(file.read_text(encoding="utf-8") for file in ROOT.glob("tests/test_*.py"))
        cases = (ROOT / "tests/engine/run-cases.sh").read_text(encoding="utf-8")
        for name in re.findall(r"`(test_\w+)`", text):
            self.assertIn(f"def {name}(", tests)
        for line in text.split("## In the normal way")[0].splitlines():
            if line.startswith("| ") and not line.startswith(("| Situation", "| ---")):
                for name in re.findall(r"`([a-z][^`]*)`", line.rstrip(" |").rsplit(" | ", 1)[-1]):
                    self.assertIn(re.sub(r"\W+", "_", name.replace(" ...", "")).strip("_"), cases, name)

    def test_one_version(self):
        from bridge import VERSION

        self.assertIn(f'"version": "{VERSION}"', (ROOT / ".claude-plugin/plugin.json").read_text())
        self.assertIn(f"## {VERSION}\n", (ROOT / "CHANGELOG.md").read_text())


if __name__ == "__main__":
    unittest.main()
