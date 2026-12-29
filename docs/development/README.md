# Development

For people who change the plugin itself. To use it, read the [README](../../README.md) and the [user manual](../user-manual/commands.md).

| Document | What it answers |
| --- | --- |
| [How it works](how-it-works.md) | How are changes merged without a common history, what is recorded, and where is which code? |
| [Known problems](known-problems.md) | What went wrong before, what prevents it now, and which test proves it? |
| [Functional specification](functional-specification.md) | What should the plugin do, and in which situations? |
| [Engine procedure](../../engine/PROCEDURE.md) | How does a round without a recorded starting point work? |

## Try and test

```sh
claude --plugin-dir .                 # try the plugin without installing it
python3 tests/run.py                  # the scenarios, with real repositories
python3 tests/simulate.py             # random work on both sides, every value is tracked
python3 tests/fuzz.py                 # the same with files and folders that move
python3 tests/interrupt.py            # stops a delivery at any moment, and goes on
bash tests/engine/run-cases.sh        # the history-based engine
python3 tests/engine/simulate.py
claude plugin validate --strict .
```

## Corrections and releases

A mistake is first written down as a failing test, then corrected, then added to [known problems](known-problems.md). For a release, raise `version` in `.claude-plugin/plugin.json` and `lib/bridge/__init__.py`, and describe it in the [changelog](../../CHANGELOG.md): Claude Code updates installed plugins only when the version changes.

## Where a document belongs

What somebody needs to use the plugin goes into `docs/user-manual`, everything else into `docs/development`. When a command or an option changes, change [all commands](../user-manual/commands.md) too. `tests/test_documents.py` checks that commands and links in all documents exist.
