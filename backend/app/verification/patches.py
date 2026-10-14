import re

from app.analyzers.python import analyze
from app.core.errors import InputError
from app.services.repository import HUNK


class Inconclusive(Exception):
    pass


def isolate(manager, repo, candidate, change):
    """Only unambiguous, existing-function hunks within one unchanged file are supported."""
    path = candidate.path
    if not candidate.function or change.status != "M" or not path.endswith(".py"):
        raise Inconclusive(
            "Candidate cannot be safely isolated: requires an existing modified Python function"
        )
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", path):
        raise Inconclusive("Candidate path requires unsupported patch quoting")
    commit = manager.commit(repo, candidate.commit)
    if len(commit.parents) != 1:
        raise Inconclusive("Merge/root commit isolation is unsupported")
    old = manager.source(repo, commit.parents[0], path)
    new = manager.source(repo, commit.sha, path)
    try:
        old_lines, new_lines = (
            old.decode("utf-8").splitlines(keepends=True),
            new.decode("utf-8").splitlines(keepends=True),
        )
    except UnicodeDecodeError as exc:
        raise Inconclusive("Non-UTF-8 source cannot be isolated") from exc
    if not old.endswith(b"\n") or not new.endswith(b"\n"):
        raise Inconclusive("No-newline patch isolation is unsupported")
    symbols = []
    for revision, source in [(commit.parents[0], old), (commit.sha, new)]:
        matches = [
            s
            for s in analyze(repo.id, revision, path, source).symbols
            if s.kind == "function" and s.qualified_name == candidate.function
        ]
        if len(matches) != 1:
            raise Inconclusive("Candidate symbol is missing or ambiguous across the change")
        symbols.append(matches[0])
    hunks = list(HUNK.finditer(change.patch))
    chosen = []
    replacements = []
    for i, match in enumerate(hunks):
        a, ac, b, bc = match.groups()
        a, ac, b, bc = int(a), int(ac or 1), int(b), int(bc or 1)
        touched = any(x <= b + max(bc, 1) - 1 and b <= y for x, y in candidate.changed_ranges)
        touched |= any(x <= a + max(ac, 1) - 1 and a <= y for x, y in candidate.old_ranges)
        if not touched:
            continue
        for start, count, symbol in [(a, ac, symbols[0]), (b, bc, symbols[1])]:
            if not (symbol.start <= start and start + max(count, 1) - 1 <= symbol.end):
                raise Inconclusive(
                    "A diff hunk crosses candidate boundaries; unrelated edits cannot be isolated"
                )
        chosen.append(
            change.patch[
                match.start() : hunks[i + 1].start() if i + 1 < len(hunks) else len(change.patch)
            ]
        )
        replacements.append((b - 1 if bc else b, bc, old_lines[a - 1 : a - 1 + ac] if ac else []))
    if not chosen:
        raise Inconclusive("No independently applicable candidate hunks")
    expected = new_lines[:]
    for start, count, replacement in sorted(replacements, reverse=True):
        expected[start : start + count] = replacement
    patch = f"--- a/{path}\n+++ b/{path}\n" + "".join(chosen)
    return patch, "".join(expected).encode("utf-8"), new


def candidate_change(manager, repo, candidate):
    commit = manager.commit(repo, candidate.commit)
    if len(commit.parents) != 1:
        raise Inconclusive("Merge/root commits are not supported for verification")
    matches = [
        c for c in manager.diff(repo, commit.parents[0], commit.sha) if c.key == candidate.change_id
    ]
    if len(matches) != 1:
        raise InputError("Candidate does not match actual repository history")
    return matches[0]
