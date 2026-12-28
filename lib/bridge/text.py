"""How commits and lists of files are written in what the bridge says."""


import shlex


def quoted(paths):
    """Names of files as they are written in a command."""
    return " ".join(shlex.quote(path) for path in paths)


def short(revision):
    return revision[:9] if revision else "nothing"


def some(paths, most=12):
    paths = list(paths)
    return "\n".join(f"  {path}" for path in paths[:most]) + (f"\n  … and {len(paths) - most} more" if len(paths) > most else "")
