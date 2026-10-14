"""Controlled source histories used only by tests, never imported by production."""

import subprocess
from pathlib import Path


def fixture_repository(root: Path, scenario: str):
    repo = root / scenario
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    git("init", "-q")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    source = (
        "def valid(token):\n"
        "    if token == 'other':\n"
        "        return False\n"
        "    return token == 'ok'\n\n"
        "def login(token):\n"
        "    return valid(token)\n\n"
        "def unused():\n"
        "    return 10\n"
    )
    if scenario == "static":
        source += "\ndef optional():\n    return 1\n\ndef entry():\n    if False:\n        optional()\n    return 1\n"
    target = "login" if scenario == "indirect" else "valid"
    test = f"from auth import {target}\ndef test_session():\n    assert {target}('ok') is True\n"
    if scenario == "static":
        test = "from auth import entry\ndef test_session():\n    assert entry() == 2\n"
    (repo / "auth.py").write_text(source)
    (repo / "test_auth.py").write_text(test)
    git("add", ".")
    git("commit", "-qm", "passing source")
    good = git("rev-parse", "HEAD")
    changed = source.replace("return token == 'ok'", "return False")
    if scenario == "unrelated":
        changed = changed.replace("return 10", "return 20")
    if scenario == "body":
        changed = source.replace("if token == 'other':", "if token == 'other':").replace(
            "        return False", "        return True"
        )
        (repo / "test_auth.py").write_text(test.replace("is True", "is False"))
    if scenario == "static":
        changed = source.replace("def optional():\n    return 1", "def optional():\n    return 3")
    (repo / "auth.py").write_text(changed)
    git("add", ".")
    git("commit", "-qm", "changed behavior")
    return repo, good, git("rev-parse", "HEAD"), git
