import pytest
from app.core.errors import InputError
from app.services.repository import RepositoryManager


def test_exact_history_and_diff(history, tmp_path):
    path, good, bad, _ = history
    manager = RepositoryManager([tmp_path])
    repo = manager.register(str(path))
    assert manager.resolve(repo, good[:12]) == good
    assert manager.commits(repo, good, bad)[0].parents == [good]
    changes = manager.diff(repo, good, bad)
    assert changes[0].path == "auth.py"
    assert changes[0].new_ranges == [(2, 2)]
    assert changes[0].old_ranges == [(2, 2)]
    assert "return False" in changes[0].patch
    assert manager.source(repo, good, "auth.py").startswith(b"def valid")


@pytest.mark.parametrize("revision", ["HEAD", "--help", "abc;id", "../HEAD", "a" * 65])
def test_rejects_non_sha(history, tmp_path, revision):
    manager = RepositoryManager([tmp_path])
    repo = manager.register(str(history[0]))
    with pytest.raises(InputError):
        manager.resolve(repo, revision)


def test_paths_and_worktree_untouched(history, tmp_path):
    path, good, bad, git = history
    manager = RepositoryManager([tmp_path])
    repo = manager.register(str(path))
    (path / "auth.py").write_text("uncommitted")
    before = git("status", "--porcelain")
    manager.diff(repo, good, bad)
    assert git("status", "--porcelain") == before
    with pytest.raises(InputError):
        manager.source(repo, good, "../secret")
    with pytest.raises(InputError):
        RepositoryManager([tmp_path / "other"]).register(str(path))
    with pytest.raises(InputError):
        manager.register(str(path / ".git"))


def test_deleted_added_and_literal_paths(history, tmp_path):
    path, _, before, git = history
    (path / "auth.py").unlink()
    (path / "[literal].py").write_text("def added():\n    return 3\n")
    git("add", "-A")
    git("commit", "-qm", "replace file")
    after = git("rev-parse", "HEAD")
    manager = RepositoryManager([tmp_path])
    repo = manager.register(str(path))
    changes = {c.path: c for c in manager.diff(repo, before, after)}
    assert changes["auth.py"].status == "D"
    assert changes["auth.py"].new_ranges == []
    assert changes["[literal].py"].old_ranges == []
    assert changes["[literal].py"].new_ranges == [(1, 2)]
    assert "def added" in changes["[literal].py"].patch


def test_symlink_escape(history, tmp_path):
    path, *_ = history
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "escape").symlink_to(path, target_is_directory=True)
    with pytest.raises(InputError):
        RepositoryManager([allowed]).register(str(allowed / "escape"))


def test_reversed_history_is_rejected(history, tmp_path):
    path, good, bad, _ = history
    manager = RepositoryManager([tmp_path])
    with pytest.raises(InputError):
        manager.commits(manager.register(str(path)), bad, good)
