import subprocess

import pytest


@pytest.fixture
def history(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    git("init", "-q")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    (repo / "auth.py").write_text(
        "def valid(token):\n    return token == 'ok'\n\ndef login(token):\n    return valid(token)\n"
    )
    git("add", ".")
    git("commit", "-qm", "initial")
    good = git("rev-parse", "HEAD")
    (repo / "auth.py").write_text(
        "def valid(token):\n    return False\n\ndef login(token):\n    return valid(token)\n"
    )
    git("commit", "-qam", "regression")
    bad = git("rev-parse", "HEAD")
    return repo, good, bad, git
