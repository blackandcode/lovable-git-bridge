"""What to do when no common starting point is recorded: read it from the two histories.

This is the rule of the first generation of the bridge (see engine/), proven there with a simulation of random work. A file
is out of date only when the other side once had this very version and moved on, to versions that were never here. Without
the second half, a file that deliberately went back to an older version would look out of date and be overwritten.
"""
from . import BridgeError

GONE = None


def versions(files, side, tip):
    """path -> every version on the branch, newest first by ancestry. Dates are not trusted: clocks differ."""
    git, _ = files.project.side(side)
    found, stripped = {}, {}
    fields = git("log", "--topo-order", "-m", "--format=", "--raw", "-z", "--no-abbrev", "--no-renames", tip, "--").split("\0")
    position = 0
    while position + 1 < len(fields):
        meta, path = fields[position], fields[position + 1]
        position += 2
        _, mode, _, blob, _ = meta.split()
        if mode == "000000":
            version = GONE
        elif path in files.project.blocks:
            if blob not in stripped:
                try:
                    stripped[blob] = git.write_blob(files.without_block(path, git.blob(blob), "lovable"))
                except BridgeError:  # an old version with a damaged block is a version of its own
                    stripped[blob] = blob
            version = (mode, stripped[blob])
        else:
            version = (mode, blob)
        found.setdefault(path, []).append(version)
    return found


def only_other_moved(version, own, other):
    if version not in other:
        return False
    return not any(newer in own for newer in other[: other.index(version)])


def certain_base(one, two):
    """The last version both had: both histories name the same one, and neither side deleted the file after it."""
    base = next((version for version in two if version in one), GONE)
    if base is GONE or base != next((version for version in one if version in two), GONE):
        return GONE
    return GONE if GONE in one[: one.index(base)] or GONE in two[: two.index(base)] else base


def judge(production, lovable, production_past, lovable_past):
    """(verdict, base). The verdict says who has news; the base is the version from which both can be merged."""
    if production == lovable:
        return "same", production
    if production is GONE and not production_past:
        return "only in Lovable", GONE
    if lovable is GONE and not lovable_past:
        return "only in production", GONE
    if only_other_moved(lovable, lovable_past, production_past):
        return "production is newer", lovable
    if only_other_moved(production, production_past, lovable_past):
        return "Lovable is newer", production
    if lovable in production_past or production in lovable_past:
        return "unclear: one side went back, deleted or restored it", None
    if GONE in (production, lovable):
        return "unclear: deleted on one side, changed on the other", None
    base = certain_base(production_past, lovable_past)
    return ("both changed it", base) if base is not GONE else ("unclear: both changed it, and no common version is certain", None)


def compare(files, production_tip, lovable_tip):
    """path -> (verdict, base) for everything that travels."""
    production, lovable = files.shared("production", production_tip), files.shared("lovable", lovable_tip)
    past = versions(files, "production", production_tip), versions(files, "lovable", lovable_tip)
    return {path: judge(production.get(path), lovable.get(path), past[0].get(path, []), past[1].get(path, [])) for path in sorted({*production, *lovable})}
