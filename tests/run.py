#!/usr/bin/env python3
"""Runs the tests side by side. An argument picks those with this text in their name."""
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "lib"))


def names(suite):
    for part in suite:
        yield from names(part) if isinstance(part, unittest.TestSuite) else [part.id()]


def one(name):
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromName(name).run(result)
    problems = [text for _, text in result.failures + result.errors]
    return name, problems


def main():
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    found = [name for name in dict.fromkeys(names(unittest.defaultTestLoader.discover(str(HERE), "test_*.py", str(HERE)))) if wanted in name]
    failed = 0
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 2))) as pool:
        for name, problems in pool.map(one, found):
            print(f"{'FAIL' if problems else 'ok  '}  {name.split('.', 1)[-1]}")
            for problem in problems:
                failed += 1
                print("      " + problem.strip().replace("\n", "\n      ")[-1800:])
    print(f"\n{len(found)} tests, {failed} failed")
    return 1 if failed or not found else 0


if __name__ == "__main__":
    sys.exit(main())
