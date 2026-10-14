import ast
import os
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Event
from uuid import uuid4

from app.core.errors import InputError
from app.coverage.service import CoverageService, validate_test_id
from app.models.verification import Experiment, GitAction, VerificationReport, VerificationRequest
from app.services.repository import RepositoryManager
from app.verification.patches import Inconclusive, candidate_change, isolate


def now():
    return datetime.now(timezone.utc).isoformat()


def stable(runs, outcome):
    if not runs or any(r.outcome != outcome or r.coverage_status == "ERROR" for r in runs):
        return False
    if outcome == "FAILED":
        return bool(runs[0].failure_signatures) and all(
            r.failure_signatures == runs[0].failure_signatures for r in runs
        )
    return True


def environment_key(run):
    keys = (
        "python",
        "platform",
        "pytest",
        "pytest-cov",
        "coverage",
        "worker_sha256",
        "coverage_config",
        "pytest_config",
        "limits",
        "isolation",
        "network",
    )
    return tuple(run.environment.get(k) for k in keys)


class VerificationService:
    def __init__(self, settings, manager, graph, coverage):
        self.settings, self.manager, self.graph, self.coverage = settings, manager, graph, coverage

    def create(self, request: VerificationRequest):
        repo = self.graph.repository(request.repository_id)
        self.coverage.authorize(repo)
        validate_test_id(request.test_id)
        good, bad = (
            self.manager.resolve(repo, request.good),
            self.manager.resolve(repo, request.bad),
        )
        commits = {c.sha for c in self.manager.commits(repo, good, bad)}
        investigation = self.graph.investigation(request.investigation_id)
        if (
            investigation.repository_id,
            investigation.good,
            investigation.bad,
            investigation.test_id,
        ) != (repo.id, good, bad, request.test_id):
            raise InputError("Investigation and verification inputs are inconsistent")
        candidates = [
            s
            for s in investigation.suspects
            if s.change_id == request.candidate_change_id
            and (request.suspect_id is None or s.id == request.suspect_id)
        ]
        if not candidates or any(s.commit not in commits for s in candidates):
            raise InputError("Candidate does not belong to this repository and revision range")
        if request.suspect_id is None and len(candidates) != 1:
            raise InputError("Change contains several suspects; provide suspect_id explicitly")
        candidate = candidates[0]
        rows = self.graph.query(
            "MATCH (:Repository {key:$repo})-[:HAS_COMMIT]->(c:Commit)"
            "-[:CONTAINS]->(d:Change {key:$change}) RETURN c.sha",
            {"repo": repo.id, "change": candidate.change_id},
        )
        if rows != [[candidate.commit]]:
            raise InputError("Candidate graph provenance is inconsistent")
        request = request.model_copy(update={"good": good, "bad": bad, "suspect_id": candidate.id})
        result = Experiment(id=uuid4().hex, request=request, candidate=candidate, created_at=now())
        self.graph.save_experiment(result)
        return result

    def git(self, experiment, cwd, *args, allow_failure=False):
        argv = [
            "git",
            "-c",
            "safe.directory=" + str(cwd),
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "protocol.allow=never",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=CodeWitness Experiment",
            "-c",
            "user.email=experiment@example.invalid",
            "-C",
            str(cwd),
            *args,
        ]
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
        process = subprocess.run(argv, env=env, capture_output=True, timeout=30)
        action = GitAction(
            cwd=str(cwd),
            argv=argv,
            exit_code=process.returncode,
            stdout=process.stdout.decode(errors="replace"),
            stderr=process.stderr.decode(errors="replace"),
        )
        experiment.git_actions.append(action)
        if process.returncode and not allow_failure:
            if "apply" in args or "revert" in args:
                raise Inconclusive(
                    "Git operation failed or patch conflicted: " + action.stderr[:2000]
                )
            raise RuntimeError("Git infrastructure operation failed: " + action.stderr[:2000])
        return action

    def execute(self, experiment_id, cancel=None):
        cancel = cancel or Event()
        e = self.graph.experiment(experiment_id)
        if e.state == "FINISHED":
            return e
        claimed = self.graph.query(
            "MATCH (e:Experiment {key:$id}) WHERE e.state='PENDING' "
            "SET e.state='RUNNING' RETURN e.key",
            {"id": e.id},
        )
        if not claimed:
            raise InputError("Experiment is already running")
        e.state, e.reason = "RUNNING", "Repeating baseline tests"
        started = time.monotonic()
        deadline = started + 660
        self.graph.save_experiment(e)
        runs = []

        def checkpoint():
            if cancel.is_set():
                e.cancel_requested = True
                raise Inconclusive("Cancelled by operator; partial evidence retained")
            if time.monotonic() >= deadline:
                raise Inconclusive("Experiment exceeded its overall 660-second budget")

        def repeated(collector, repo, revision, field):
            results = []
            for _ in range(e.request.repeats):
                checkpoint()
                run = collector.run(
                    repo, revision, e.request.test_id, e.request.timeout_seconds, cancel=cancel
                )
                results.append(run)
                runs.append(run)
                getattr(e, field).append(run.id)
                self.graph.save_experiment(e)
                checkpoint()
            return results

        try:
            repo = self.graph.repository(e.request.repository_id)
            self.coverage.authorize(repo)
            good = repeated(self.coverage, repo, e.request.good, "good_runs")
            bad = repeated(self.coverage, repo, e.request.bad, "bad_runs")
            if not stable(good, "PASSED") or not stable(bad, "FAILED"):
                raise Inconclusive(
                    "Baselines did not reproducibly pass/fail with the same failure signature; flaky tests, collection errors or missing dependencies are possible"
                )
            if len({environment_key(r) for r in runs}) != 1:
                raise Inconclusive("Baseline execution environments differ")
            test_path = validate_test_id(e.request.test_id)
            if self.manager.source(repo, e.request.good, test_path) != self.manager.source(
                repo, e.request.bad, test_path
            ):
                raise Inconclusive(
                    "Selected test source differs between baselines; test changes cannot be attributed as application regressions"
                )
            if e.candidate.path == test_path or Path(e.candidate.path).name == "conftest.py":
                raise Inconclusive("Candidate changes the test oracle or pytest configuration")
            change = candidate_change(self.manager, repo, e.candidate)
            commit = self.manager.commit(repo, e.candidate.commit)
            expected = None
            if e.request.scope == "suspect":
                e.patch, expected, candidate_source = isolate(
                    self.manager, repo, e.candidate, change
                )
                e.scope = f"Function {e.candidate.path}::{e.candidate.function}; selected complete hunks only"
                if self.manager.source(repo, e.request.bad, change.path) != candidate_source:
                    raise Inconclusive(
                        "Patch conflict risk: candidate file changed after its commit; context-free hunk relocation is unsafe"
                    )
            else:
                changes = self.manager.diff(repo, commit.parents[0], commit.sha)
                if any(c.path == test_path or Path(c.path).name == "conftest.py" for c in changes):
                    raise Inconclusive("Commit includes test oracle changes")
                e.patch = self.manager._git(
                    repo.path,
                    "diff",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--binary",
                    commit.parents[0],
                    commit.sha,
                    "--",
                ).decode("utf-8")
                e.scope = "Entire commit " + commit.sha + "; no single-function attribution"
                e.limitations.append(
                    "This experiment evaluates the whole commit, not the ranked function individually."
                )
            e.patch_sha256 = sha256(e.patch.encode()).hexdigest()
            with tempfile.TemporaryDirectory(prefix="codewitness-experiment-") as directory:
                root = Path(directory)
                # Validate snapshot restrictions before any checkout materializes paths.
                validation = root / "validation"
                validation.mkdir()
                self.coverage.snapshot(repo, e.request.bad, validation)
                clone = root / "repository"
                e.workspace = str(clone)
                self.git(
                    e,
                    root,
                    "-c",
                    "protocol.file.allow=always",
                    "clone",
                    "--local",
                    "--no-hardlinks",
                    "--no-checkout",
                    "--",
                    repo.path,
                    str(clone),
                )
                self.git(e, clone, "checkout", "--detach", e.request.bad)
                local_manager = RepositoryManager([root])
                local_repo = local_manager.register(str(clone))
                e.workspace_repository_id = local_repo.id
                self.graph.register(local_repo)
                collector = CoverageService(
                    self.settings.model_copy(
                        update={"repository_roots": [root], "trusted_repositories": [clone]}
                    ),
                    local_manager,
                    self.graph,
                )
                e.bad_tree = self.git(e, clone, "rev-parse", "HEAD^{tree}").stdout.strip()
                patchfile = root / "candidate.patch"
                patchfile.write_text(e.patch)
                checkpoint()
                e.reason = "Removing candidate in disposable clone"
                self.graph.save_experiment(e)
                if e.request.scope == "commit":
                    self.git(e, clone, "revert", "--no-commit", commit.sha)
                else:
                    self.git(
                        e,
                        clone,
                        "apply",
                        "--check",
                        "--reverse",
                        "--unidiff-zero",
                        "--index",
                        str(patchfile),
                    )
                    self.git(
                        e, clone, "apply", "--reverse", "--unidiff-zero", "--index", str(patchfile)
                    )
                    if (clone / change.path).read_bytes() != expected:
                        raise Inconclusive("Patch application affected unexpected source bytes")
                    try:
                        ast.parse(expected)
                    except (SyntaxError, ValueError):
                        raise Inconclusive(
                            "Isolated revert does not parse; dependent changes cannot be separated"
                        ) from None
                self.git(e, clone, "commit", "-m", "CodeWitness isolated removal")
                e.reverted_revision = self.git(e, clone, "rev-parse", "HEAD").stdout.strip()
                e.reverted_tree = self.git(e, clone, "rev-parse", "HEAD^{tree}").stdout.strip()
                if e.reverted_tree == e.bad_tree:
                    raise Inconclusive("Removal did not change the source tree")
                reverted = repeated(collector, local_repo, e.reverted_revision, "revert_runs")
                if len({environment_key(r) for r in runs}) != 1:
                    raise Inconclusive("Experimental execution environments differ")
                if (
                    stable(reverted, "FAILED")
                    and reverted[0].failure_signatures == bad[0].failure_signatures
                ):
                    e.status = "REJECTED"
                    e.reason = "Clean candidate removal left the same failure reproducibly present; interaction effects may limit exclusion"
                elif not stable(reverted, "PASSED"):
                    raise Inconclusive(
                        "Removal produced inconsistent outcomes, a different failure, or execution errors"
                    )
                elif not e.request.reapply:
                    e.status, e.reason = (
                        "SUPPORTED",
                        "Removal restored repeated passing results; reapplication was not requested",
                    )
                else:
                    checkpoint()
                    e.reason = "Reintroducing candidate"
                    self.graph.save_experiment(e)
                    if e.request.scope == "commit":
                        self.git(e, clone, "revert", "--no-commit", e.reverted_revision)
                    else:
                        self.git(
                            e,
                            clone,
                            "apply",
                            "--check",
                            "--unidiff-zero",
                            "--index",
                            str(patchfile),
                        )
                        self.git(e, clone, "apply", "--unidiff-zero", "--index", str(patchfile))
                    self.git(e, clone, "commit", "-m", "CodeWitness candidate reapplication")
                    e.reapplied_revision = self.git(e, clone, "rev-parse", "HEAD").stdout.strip()
                    e.reapplied_tree = self.git(e, clone, "rev-parse", "HEAD^{tree}").stdout.strip()
                    if e.reapplied_tree != e.bad_tree:
                        raise Inconclusive(
                            "Reapplication did not restore the exact bad source tree"
                        )
                    reapplied = repeated(
                        collector, local_repo, e.reapplied_revision, "reapply_runs"
                    )
                    if len({environment_key(r) for r in runs}) != 1:
                        raise Inconclusive("Reapplication execution environment changed")
                    if (
                        not stable(reapplied, "FAILED")
                        or reapplied[0].failure_signatures != bad[0].failure_signatures
                    ):
                        raise Inconclusive(
                            "Reapplication did not reproducibly restore the original failure"
                        )
                    e.status = "VERIFIED"
                    e.reason = "Repeated PASS → FAIL → PASS → FAIL with an isolated change and equivalent recorded environments; strong evidence within these tested conditions"
        except Inconclusive as exc:
            e.status, e.reason = "INCONCLUSIVE", str(exc)
        except Exception as exc:
            e.status, e.reason = (
                "ERROR",
                f"Infrastructure/execution error: {type(exc).__name__}: {exc}",
            )
        finally:
            e.state, e.finished_at = "FINISHED", now()
            e.duration_seconds = time.monotonic() - started
            self.graph.save_experiment(e)
        return e

    def report(self, experiment_id):
        e = self.graph.experiment(experiment_id)
        ids = e.good_runs + e.bad_runs + e.revert_runs + e.reapply_runs
        return VerificationReport(
            experiment=e,
            runs=[self.graph.run(r) for r in ids],
            graph=self.graph.experiment_graph(e.id),
            reproduction=[
                "Use the same trusted fixture repository and locked Python dependencies.",
                "POST /api/v1/experiments with experiment.request to rerun with fresh workspaces.",
                "Exact executed Git argv are in experiment.git_actions; worker/pytest argv and logs are in runs.",
                "experiment.patch is the forward candidate patch; its inverse was applied for removal.",
                "Temporary clone paths have been deleted. Synthetic commit IDs are historical; source trees and patch are recorded.",
            ],
        )
