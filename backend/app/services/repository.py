import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from app.core.errors import InputError
from app.models.domain import Change, Commit, Repository, key

SHA = re.compile(r"^[0-9a-fA-F]{7,64}$")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)


class RepositoryManager:
    def __init__(self, roots: list[Path]):
        self.roots = [p.resolve() for p in roots]

    def _git(self, path: str, *args: str) -> bytes:
        env = {
            "PATH": os.defpath,
            "HOME": "/nonexistent",
            "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_NO_REPLACE_OBJECTS": "1",
        }
        try:
            result = subprocess.run(
                [
                    "git",
                    "-c",
                    "safe.directory=" + path,
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "core.fsmonitor=false",
                    "-c",
                    "protocol.allow=never",
                    "-C",
                    path,
                    *args,
                ],
                capture_output=True,
                timeout=30,
                env=env,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InputError("Git unavailable or command timed out") from exc
        if result.returncode:
            raise InputError("Git rejected the repository, revision, or history operation")
        if len(result.stdout) > 20_000_000:
            raise InputError("Git output exceeds the 20 MB indexing limit")
        return result.stdout

    def register(self, raw: str) -> Repository:
        try:
            path = Path(raw).resolve(strict=True)
        except (OSError, ValueError) as exc:
            raise InputError("Repository path does not exist") from exc
        if not path.is_dir() or not any(path.is_relative_to(root) for root in self.roots):
            raise InputError("Repository must be inside a configured root")
        top = self._git(str(path), "rev-parse", "--show-toplevel").decode().strip()
        if Path(top).resolve() != path:
            raise InputError("Supply the repository root directory")
        return Repository(id=key(str(path)), path=str(path))

    def resolve(self, repo: Repository, revision: str) -> str:
        if not SHA.fullmatch(revision):
            raise InputError("Use a hexadecimal commit SHA (7–64 characters)")
        return (
            self._git(
                repo.path, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"
            )
            .decode()
            .strip()
        )

    def commit(self, repo: Repository, sha: str) -> Commit:
        sha = self.resolve(repo, sha)
        raw = self._git(repo.path, "show", "-s", "--format=%H%x00%P%x00%s", sha)
        actual, parents, subject = raw.decode("utf-8", "replace").strip().split("\0", 2)
        return Commit(sha=actual, parents=parents.split(), subject=subject)

    def commits(self, repo: Repository, good: str, bad: str) -> list[Commit]:
        good, bad = self.resolve(repo, good), self.resolve(repo, bad)
        self._git(repo.path, "merge-base", "--is-ancestor", good, bad)
        revisions = (
            self._git(
                repo.path,
                "rev-list",
                "--reverse",
                "--topo-order",
                "--max-count=51",
                f"{good}..{bad}",
            )
            .decode()
            .splitlines()
        )
        if len(revisions) > 50:
            raise InputError("Index at most 50 commits per request")
        return [self.commit(repo, sha) for sha in revisions]

    def files(self, repo: Repository, sha: str) -> list[str]:
        sha = self.resolve(repo, sha)
        entries = self._git(repo.path, "ls-tree", "-rz", sha).split(b"\0")
        files = []
        for entry in filter(None, entries):
            meta, name = entry.split(b"\t", 1)
            if meta.startswith((b"100644 blob", b"100755 blob")) and name.endswith(b".py"):
                try:
                    files.append(name.decode("utf-8"))
                except UnicodeDecodeError as exc:
                    raise InputError("Non-UTF-8 Python path is unsupported") from exc
        if len(files) > 2000:
            raise InputError("Revision exceeds 2,000 Python files")
        return files

    def source(self, repo: Repository, sha: str, path: str) -> bytes:
        sha = self.resolve(repo, sha)
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts or "\0" in path:
            raise InputError("Invalid source path")
        size = int(self._git(repo.path, "cat-file", "-s", f"{sha}:{path}"))
        if size > 2_000_000:
            raise InputError("Source exceeds 2 MB")
        return self._git(repo.path, "cat-file", "blob", f"{sha}:{path}")

    def diff(self, repo: Repository, old: str, new: str) -> list[Change]:
        old, new = self.resolve(repo, old), self.resolve(repo, new)
        names = self._git(
            repo.path,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--name-status",
            "-z",
            old,
            new,
            "--",
        ).split(b"\0")
        changes = []
        for i in range(0, len(names) - 1, 2):
            status, path = names[i].decode(), names[i + 1].decode("utf-8")
            patch = self._git(
                repo.path,
                "--literal-pathspecs",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--no-renames",
                "--unified=0",
                old,
                new,
                "--",
                path,
            ).decode("utf-8", "replace")
            old_ranges, new_ranges = [], []
            for match in HUNK.finditer(patch):
                a, ac, b, bc = match.groups()
                for start, count, ranges in [(a, ac, old_ranges), (b, bc, new_ranges)]:
                    count = int(count) if count is not None else 1
                    if count:
                        ranges.append((int(start), int(start) + count - 1))
            changes.append(
                Change(
                    key=key(repo.id, old, new, path),
                    path=path,
                    old_path=path,
                    status=status,
                    old_ranges=old_ranges,
                    new_ranges=new_ranges,
                    patch=patch,
                )
            )
        return changes
