"""Reviewed synthetic histories and scoring labels. Never imported by the blind engine."""

import os
import subprocess
from pathlib import Path

TEST = "test_case.py::test_result"


def build(root: Path):
    cases, labels = [], {}

    def case(number, title, sources, test, edits, culprits, tiers=None, note=""):
        path = root / f"b{number:02d}"
        path.mkdir()
        env = {
            **os.environ,
            "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }

        def git(*args):
            return subprocess.check_output(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgsign=false",
                    "-C",
                    str(path),
                    *args,
                ],
                env=env,
                text=True,
            ).strip()

        git("init", "-q")
        git("config", "user.name", "Benchmark")
        git("config", "user.email", "benchmark@example.invalid")
        for name, source in {**sources, "test_case.py": test}.items():
            (path / name).write_text(source)
        git("add", ".")
        git("commit", "-qm", "revision 0")
        good = git("rev-parse", "HEAD")
        revisions = []
        for i, edit in enumerate(edits, 1):
            for name, source in edit.items():
                (path / name).write_text(source)
            git("add", ".")
            git("commit", "-qm", f"revision {i}")
            revisions.append(git("rev-parse", "HEAD"))
        cid = path.name
        cases.append(
            {"id": cid, "path": str(path), "good": good, "bad": revisions[-1], "test_id": TEST}
        )
        labels[cid] = {
            "title": title,
            "culprits": [
                {"commit": revisions[index - 1], "path": filename, "function": function}
                for index, filename, function in culprits
            ],
            "expected_tiers": tiers or {},
            "note": note,
        }

    case(
        1,
        "Direct changed line",
        {"calc.py": "def amount(n):\n    return n * 10\n"},
        "from calc import amount\ndef test_result():\n    assert amount(2) == 20\n",
        [{"calc.py": "def amount(n):\n    return n * 11\n"}],
        [(1, "calc.py", "amount")],
        {"amount": 1},
    )
    source = "def leaf(n):\n    return n + 1\n\ndef middle(n):\n    return leaf(n)\n\ndef entry(n):\n    return middle(n)\n"
    case(
        2,
        "Indirect dependency",
        {"calc.py": source},
        "from calc import entry\ndef test_result():\n    assert entry(2) == 3\n",
        [{"calc.py": source.replace("n + 1", "n + 2")}],
        [(1, "calc.py", "leaf")],
        {"leaf": 1},
        "Actual execution covers the leaf; static paths need not improve direct coverage.",
    )
    source = "def base():\n    return 20\n\ndef fee():\n    return 2\n\ndef total():\n    return base() + fee()\n"
    case(
        3,
        "Multiple executed changes",
        {"calc.py": source},
        "from calc import total\ndef test_result():\n    assert total() == 22\n",
        [
            {
                "calc.py": source.replace("return 20", "return 10 * 2").replace(
                    "return 2\n", "return 3\n"
                )
            }
        ],
        [(1, "calc.py", "fee")],
        {"base": 1, "fee": 1},
    )
    source = "def branch(flag):\n    if flag:\n        return 8\n    return 2\n\ndef offset():\n    return 1\n"
    case(
        4,
        "Executed function, unexecuted edit",
        {"calc.py": source},
        "from calc import branch, offset\ndef test_result():\n    assert branch(False) + offset() == 3\n",
        [{"calc.py": source.replace("return 8", "return 9").replace("return 1", "return 2")}],
        [(1, "calc.py", "offset")],
        {"branch": 2, "offset": 1},
    )
    source = "def archive():\n    return 10\n\ndef price():\n    return 3\n"
    case(
        5,
        "Unrelated same-commit edit",
        {"calc.py": source},
        "from calc import price\ndef test_result():\n    assert price() == 3\n",
        [{"calc.py": source.replace("return 10", "return 11").replace("return 3", "return 4")}],
        [(1, "calc.py", "price")],
        {"archive": 4, "price": 1},
    )
    source = "def left():\n    return 0\n\ndef right():\n    return 0\n"
    case(
        6,
        "Interacting changes",
        {"calc.py": source},
        "from calc import left, right\ndef test_result():\n    assert left() * right() == 0\n",
        [{"calc.py": source.replace("return 0", "return 1")}],
        [(1, "calc.py", "left"), (1, "calc.py", "right")],
        {"left": 1, "right": 1},
        "Both changes jointly cause failure; either removal repairs it. VERIFIED does not imply a unique culprit.",
    )
    case(
        7,
        "Cross-boundary patch isolation",
        {"calc.py": "def first(): return 1\ndef second(): return 2\n"},
        "from calc import first\ndef test_result():\n    assert first() == 1\n",
        [{"calc.py": "def first(): return 0\ndef second(): return 3\n"}],
        [(1, "calc.py", "first")],
        note="One zero-context hunk spans two functions; function isolation must be inconclusive.",
    )
    case(
        8,
        "Invalid regression boundary",
        {"calc.py": "def measure():\n    return 1\n"},
        "from calc import measure\ndef test_result():\n    assert measure() == 2\n",
        [{"calc.py": "def measure():\n    return 0\n"}],
        [],
        note="Both baselines fail; excluded from localization accuracy, retained in outcome metrics.",
    )
    case(
        9,
        "Several commits",
        {"calc.py": "def measure():\n    return 5\n", "extra.py": "def archive():\n    return 1\n"},
        "from calc import measure\ndef test_result():\n    assert measure() == 5\n",
        [
            {"calc.py": "def measure():\n    return 6\n"},
            {"extra.py": "def archive():\n    return 2\n"},
            {"extra.py": "def archive():\n    return 3\n"},
        ],
        [(1, "calc.py", "measure")],
        note="Only identical whole-file source permits historical coverage correspondence.",
    )
    source = "def operation(n):\n    return n + 3\n\ndef entry(n):\n    registry = {'apply': operation}\n    return registry['apply'](n)\n"
    case(
        10,
        "Dynamic call resolution",
        {"calc.py": source},
        "from calc import entry\ndef test_result():\n    assert entry(2) == 5\n",
        [{"calc.py": source.replace("n + 3", "n + 4")}],
        [(1, "calc.py", "operation")],
        {"operation": 1},
        "Registry dispatch is unresolved statically; genuine coverage still sees the called function.",
    )
    source = "def archive():\n    return 1\n\ndef target(limit=3):\n    return limit\n\ndef entry(value=None):\n    if value is not None:\n        return target(value)\n    return target.__defaults__[0]\n"
    case(
        11,
        "Default metadata and inferred dependency",
        {"calc.py": source},
        "from calc import entry\ndef test_result():\n    assert entry() == 3\n",
        [{"calc.py": source.replace("return 1", "return 2").replace("limit=3", "limit=4")}],
        [(1, "calc.py", "target")],
        {"target": 3, "archive": 4},
        "The real optional call edge is not executed. The default metadata affects entry; target body has no test-context coverage. This deliberately exercises the static-only boundary, not a runtime trace.",
    )
    return cases, labels
