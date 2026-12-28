# Development

For people who change the plugin itself. To use it, the [README](../README.md) is enough.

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

A mistake is first written down as a failing test, then corrected, then added to [known problems](known-problems.md). For a release, raise `version` in `.claude-plugin/plugin.json` and `lib/bridge/__init__.py`, and describe it in the [changelog](../CHANGELOG.md): Claude Code updates installed plugins only when the version changes.
