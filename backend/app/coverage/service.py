import ast
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path, PurePosixPath
from uuid import uuid4

from app.analyzers.python import analyze
from app.core.config import Settings
from app.core.errors import InputError
from app.graph.store import GraphStore
from app.models.domain import Repository, key
from app.models.evidence import CoverageRun, FileCoverage, FunctionCoverage
from app.services.repository import RepositoryManager

WORKER = Path(__file__).resolve().parents[3] / "worker" / "pytest_worker.py"


def validate_test_id(test_id: str) -> str:
    path = test_id.split("::", 1)[0]
    pure = PurePosixPath(path)
    if (
        "::" not in test_id
        or not path.endswith(".py")
        or pure.is_absolute()
        or ".." in pure.parts
        or path.startswith("-")
        or "\\" in path
        or any(ord(c) < 32 for c in test_id)
    ):
        raise InputError(
            "Use a relative Python pytest node identifier: tests/test_file.py::test_name"
        )
    return path


def body_lines(source: bytes) -> dict[tuple[str, int], set[int]]:
    """Function body ranges exclude decorators/definition lines and nested definitions."""
    result = {}
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, UnicodeError):
        return result

    def visit(node, scope=""):
        for child in ast.iter_child_nodes(node):
            name = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{scope}.{child.name}" if scope else child.name
                if not isinstance(child, ast.ClassDef):
                    lines = set()
                    for statement in child.body:
                        lines.update(range(statement.lineno, statement.end_lineno + 1))
                    for nested in ast.walk(child):
                        if nested is not child and isinstance(
                            nested,
                            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda),
                        ):
                            lines.difference_update(range(nested.lineno, nested.end_lineno + 1))
                    start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                    result[(name, start)] = lines
            visit(child, name)

    visit(tree)
    return result


class CoverageService:
    def __init__(self, settings: Settings, manager: RepositoryManager, graph: GraphStore):
        self.settings, self.manager, self.graph = settings, manager, graph

    def authorize(self, repo: Repository):
        actual = self.manager.register(repo.path)
        if actual.id != repo.id or Path(repo.path).resolve() not in {
            p.resolve() for p in self.settings.trusted_repositories
        }:
            raise InputError("Execution requires an explicitly trusted fixture repository")

    def snapshot(self, repo: Repository, revision: str, target: Path) -> dict[str, bytes]:
        entries = self.manager._git(repo.path, "ls-tree", "-rz", revision).split(b"\0")
        if len(entries) > 5001:
            raise InputError("Execution snapshot exceeds 5,000 files")
        sources = {}
        total = 0
        for entry in filter(None, entries):
            meta, raw_path = entry.split(b"\t", 1)
            if not meta.startswith((b"100644 blob", b"100755 blob")):
                raise InputError("Execution snapshots do not support symlinks or submodules")
            try:
                path = raw_path.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise InputError("Execution requires UTF-8 paths") from exc
            pure = PurePosixPath(path)
            if pure.is_absolute() or ".." in pure.parts or ".git" in pure.parts:
                raise InputError("Unsafe snapshot path")
            content = self.manager.source(repo, revision, path)
            total += len(content)
            if total > 20_000_000:
                raise InputError("Execution snapshot exceeds 20 MB")
            destination = target / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            if meta.startswith(b"100755"):
                destination.chmod(0o700)
            if path.endswith(".py"):
                sources[path] = content
        return sources

    def run(
        self, repo: Repository, revision: str, test_id: str, timeout_seconds=30, cancel=None
    ) -> CoverageRun:
        self.authorize(repo)
        test_path = validate_test_id(test_id)
        revision = self.manager.resolve(repo, revision)
        if not 1 <= timeout_seconds <= 120:
            raise InputError("Timeout must be 1–120 seconds")
        with tempfile.TemporaryDirectory(prefix="codewitness-run-") as tmp:
            root = Path(tmp)
            checkout, artifacts = root / "checkout", root / "artifacts"
            checkout.mkdir()
            artifacts.mkdir()
            sources = self.snapshot(repo, revision, checkout)
            if test_path not in sources:
                raise InputError("Selected test file is absent from this revision")
            (artifacts / "pytest.ini").write_text("[pytest]\n")
            (artifacts / "coverage.ini").write_text(
                "[run]\nbranch = False\n[json]\nshow_contexts = True\n"
            )
            env = {
                "PATH": os.defpath,
                "HOME": str(root),
                "TMPDIR": str(root),
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "COVERAGE_FILE": str(artifacts / ".coverage"),
                "LANG": "C.UTF-8",
            }
            command = [
                sys.executable,
                "-I",
                str(WORKER.resolve()),
                str(checkout),
                str(artifacts),
                test_id,
                str(timeout_seconds),
            ]
            started = datetime.now(timezone.utc).isoformat()
            clock = time.monotonic()
            timed_out = False
            cancelled = False
            with (
                (artifacts / "stdout").open("wb") as stdout,
                (artifacts / "stderr").open("wb") as stderr,
            ):
                process = subprocess.Popen(
                    command, cwd=root, env=env, stdout=stdout, stderr=stderr, start_new_session=True
                )
                try:
                    while process.poll() is None:
                        if cancel is not None and cancel.is_set():
                            cancelled = True
                            break
                        remaining = timeout_seconds - (time.monotonic() - clock)
                        if remaining <= 0:
                            timed_out = True
                            break
                        try:
                            process.wait(timeout=min(0.1, remaining))
                        except subprocess.TimeoutExpired:
                            pass
                except subprocess.TimeoutExpired:
                    timed_out = True
                finally:
                    # Also terminate descendants left behind by a completed fixture test.
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
            warnings = ["Trusted fixture process only; filesystem and network are not sandboxed."]
            environment = {"isolation": "trusted-fixture-process-only"}
            if (artifacts / "environment.json").exists():
                environment.update(json.loads((artifacts / "environment.json").read_text()))
            environment.update({"env." + k: v for k, v in env.items()})
            environment["worker_sha256"] = sha256(WORKER.read_bytes()).hexdigest()
            environment["coverage_config"] = (artifacts / "coverage.ini").read_text()
            environment["pytest_config"] = (artifacts / "pytest.ini").read_text()
            environment["snapshot"] = (
                "Committed blobs only; no Git metadata, symlinks, or submodules"
            )
            environment["limits"] = (
                "1 GiB address space; 8 MiB per output file; CPU timeout+1 seconds"
            )
            if any(
                (artifacts / name).stat().st_size >= 8 * 1024 * 1024
                for name in ("stdout", "stderr")
            ):
                warnings.append("Output reached the worker file limit; logs may be truncated")
            pytest_command = []
            if (artifacts / "pytest-command.json").exists():
                pytest_command = json.loads((artifacts / "pytest-command.json").read_text())
            outcome = "ERROR"
            failures = []
            try:
                cases = ET.parse(artifacts / "junit.xml").getroot().findall(".//testcase")
                for case in cases:
                    for failure in case.findall("failure"):
                        signature = json.dumps(
                            [
                                case.get("classname"),
                                case.get("name"),
                                failure.get("type"),
                                (failure.get("message") or "").replace(str(checkout), "<checkout>"),
                            ]
                        )
                        failures.append(sha256(signature.encode()).hexdigest())
                if (
                    cases
                    and process.returncode == 0
                    and any(c.find("skipped") is None for c in cases)
                ):
                    outcome = "PASSED"
                elif process.returncode == 1 and any(c.find("failure") is not None for c in cases):
                    outcome = "FAILED"
            except (OSError, ET.ParseError):
                warnings.append("No readable pytest JUnit outcome report")
            if timed_out or cancelled:
                outcome = "TIMEOUT"
            if cancelled:
                warnings.append("Execution cancelled by operator")
            run = CoverageRun(
                id=uuid4().hex,
                repository_id=repo.id,
                revision=revision,
                test_id=test_id,
                test_key=key(repo.id, revision, test_id),
                outcome=outcome,
                coverage_status="UNAVAILABLE",
                exit_code=process.returncode,
                command=command,
                pytest_command=pytest_command,
                cwd=str(checkout),
                stdout=(artifacts / "stdout").read_text(errors="replace"),
                stderr=(artifacts / "stderr").read_text(errors="replace"),
                duration_seconds=time.monotonic() - clock,
                started_at=started,
                timeout_seconds=timeout_seconds,
                environment=environment,
                warnings=warnings,
                failure_signatures=sorted(failures),
            )
            try:
                changed = any(
                    (checkout / path).read_bytes() != content for path, content in sources.items()
                )
            except OSError:
                changed = True
            if changed:
                run.coverage_status = "ERROR"
                run.warnings.append(
                    "Snapshot source changed during execution; revision attribution rejected"
                )
            elif not timed_out and outcome in ("PASSED", "FAILED"):
                self.collect(run, artifacts / "coverage.json", checkout, sources)
            else:
                run.warnings.append(
                    "Coverage is unavailable for incomplete or unsuccessful collection"
                )
            self.graph.schema()
            self.graph.commit(repo, self.manager.commit(repo, revision))
            for path, content in sources.items():
                self.graph.analysis(analyze(repo.id, revision, path, content))
            self.graph.save_run(run)
            return run

    def collect(self, run: CoverageRun, report: Path, checkout: Path, sources: dict[str, bytes]):
        try:
            if report.stat().st_size > 8 * 1024 * 1024:
                raise ValueError("Coverage report too large")
            data = json.loads(report.read_text())
            contexts_present = data["meta"].get("show_contexts", False)
            if not contexts_present:
                run.warnings.append(
                    "Per-test contexts missing; collected lines are not attributed to the test"
                )
            for raw_path, value in data["files"].items():
                absolute = (checkout / raw_path).resolve()
                if not absolute.is_relative_to(checkout):
                    continue
                path = absolute.relative_to(checkout).as_posix()
                if path not in sources:
                    continue
                contexts = value.get("contexts", {})

                def belongs(context):
                    node, _, phase = context.rpartition("|")
                    return phase in {"run", "setup", "teardown"} and (
                        node == run.test_id or node.startswith(run.test_id + "[")
                    )

                lines = sorted(
                    int(line) for line, ctx in contexts.items() if any(map(belongs, ctx))
                )
                run.files[path] = FileCoverage(
                    executed_lines=value["executed_lines"], test_lines=lines, contexts=contexts
                )
                analysis = analyze(run.repository_id, run.revision, path, sources[path])
                bodies = body_lines(sources[path])
                for symbol in analysis.symbols:
                    hits = sorted(
                        set(lines) & bodies.get((symbol.qualified_name, symbol.start), set())
                    )
                    if symbol.kind == "function" and hits:
                        run.functions.append(
                            FunctionCoverage(
                                function_id=symbol.key,
                                path=path,
                                function=symbol.qualified_name,
                                lines=hits,
                            )
                        )
            run.coverage_status = "AVAILABLE" if contexts_present and run.files else "UNAVAILABLE"
            if run.coverage_status != "AVAILABLE":
                run.warnings.append("No attributable source coverage; relevance is unknown")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            run.files, run.functions = {}, []
            run.coverage_status = "ERROR"
            run.warnings.append(
                f"Coverage report unavailable or malformed: {type(exc).__name__}: {exc}"
            )
