import ast
from pathlib import Path

from app.core.errors import InputError
from app.models.domain import Repository
from app.models.workspace import InvestigationSummary, RepositoryOverview, TestCatalog


class WorkspaceService:
    def __init__(self, settings, manager, graph):
        self.settings, self.manager, self.graph = settings, manager, graph

    def repositories(self):
        result = []
        rows = self.graph.query(
            "MATCH (r:Repository) RETURN r.key,r.path ORDER BY r.path LIMIT 1000"
        )
        for rid, path in rows:
            try:
                repo = self.manager.register(path)
            except InputError:
                continue  # Expired experimental clones are not selectable workspaces.
            if repo.id != rid:
                continue
            counts = self.graph.query(
                "MATCH (:Repository {key:$id})-[:HAS_COMMIT]->(:Commit)"
                "-[:HAS_FILE]->(f:FileVersion) OPTIONAL MATCH (f)-[:DEFINES]->(s:FunctionVersion) "
                "RETURN count(DISTINCT f),count(DISTINCT s)",
                {"id": rid},
            )[0]
            result.append(
                RepositoryOverview(
                    id=rid,
                    path=path,
                    files=counts[0],
                    functions=counts[1],
                    trusted=Path(path).resolve()
                    in {p.resolve() for p in self.settings.trusted_repositories},
                )
            )
        return result

    def history(self, repo: Repository):
        shas = (
            self.manager._git(repo.path, "rev-list", "--topo-order", "--max-count=50", "--all")
            .decode()
            .splitlines()
        )
        return [self.manager.commit(repo, sha) for sha in shas]

    def tests(self, repo, revision):
        revision = self.manager.resolve(repo, revision)
        candidates = []
        warnings = [
            "Static pytest candidates, not collection results. Custom collectors and parameter IDs may require a manual node ID."
        ]
        for path in self.manager.files(repo, revision):
            if not (Path(path).name.startswith("test_") or Path(path).name.endswith("_test.py")):
                continue
            try:
                tree = ast.parse(self.manager.source(repo, revision, path))
            except (SyntaxError, ValueError):
                warnings.append(f"Cannot parse {path}")
                continue
            for node in tree.body:
                if isinstance(
                    node, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and node.name.startswith("test_"):
                    candidates.append(f"{path}::{node.name}")
                if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                    for method in node.body:
                        if isinstance(
                            method, (ast.FunctionDef, ast.AsyncFunctionDef)
                        ) and method.name.startswith("test_"):
                            candidates.append(f"{path}::{node.name}::{method.name}")
        return TestCatalog(revision=revision, tests=sorted(candidates), warnings=warnings)

    def investigations(self, repository_id):
        from app.models.evidence import Investigation

        rows = self.graph.query(
            "MATCH (i:Investigation) RETURN i.payload ORDER BY i.key LIMIT 1000"
        )
        result = []
        for row in rows:
            item = Investigation.model_validate_json(row[0])
            if item.repository_id == repository_id:
                result.append(
                    InvestigationSummary(
                        **item.model_dump(
                            exclude={"suspects", "warnings", "good_run_id", "bad_run_id"}
                        ),
                        suspects=len(item.suspects),
                    )
                )
        return result
