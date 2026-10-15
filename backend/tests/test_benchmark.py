"""Independent real-graph tier checks on the new benchmark; labels stay in tests."""

import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.coverage.service import CoverageService
from app.graph.store import GraphStore
from app.models.evidence import InvestigationRequest
from app.ranking.service import RankingService
from app.services.repository import RepositoryManager

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
from cases import build  # noqa: E402
from strategies import orders  # noqa: E402


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("CODEWITNESS_INTEGRATION") != "1", reason="Requires real FalkorDB")
@pytest.mark.parametrize(
    "case_id,function,tier",
    [("b01", "amount", 1), ("b04", "branch", 2), ("b11", "target", 3), ("b05", "archive", 4)],
)
def test_independent_evidence_tiers(tmp_path, case_id, function, tier):
    cases, _ = build(tmp_path)
    case = next(c for c in cases if c["id"] == case_id)
    settings = Settings(
        repository_roots=[tmp_path],
        trusted_repositories=[Path(case["path"])],
        graph_name="tiers_" + uuid4().hex,
    )
    manager, graph = RepositoryManager([tmp_path]), GraphStore(settings)
    try:
        repo = manager.register(case["path"])
        graph.register(repo)
        inv = RankingService(manager, graph, CoverageService(settings, manager, graph)).investigate(
            repo,
            InvestigationRequest(
                repository_id=repo.id, good=case["good"], bad=case["bad"], test_id=case["test_id"]
            ),
        )
        assert inv.status == "RANKED"
        s = next(s for s in inv.suspects if s.function == function)
        assert s.tier == tier
        run = graph.run(inv.bad_run_id)
        hits = next((f.lines for f in run.functions if f.function == function), [])
        if tier == 1:
            assert s.covered_changed_lines and set(s.covered_changed_lines) <= set(hits)
        elif tier == 2:
            assert hits and not s.covered_changed_lines
        elif tier == 3:
            assert not hits and not s.covered_changed_lines
            assert any(
                "STATIC_CALLS" in p.relationships and p.kind == "static_inference" for p in s.paths
            )
            assert graph.query(
                "MATCH (a:FunctionVersion)-[:STATIC_CALLS]->(b:FunctionVersion {key:$id}) RETURN a.qualified_name",
                {"id": s.function_id},
            ) == [["entry"]]
            comparison = orders(inv, [c.sha for c in manager.commits(repo, inv.good, inv.bad)])
            assert comparison["coverage"][0].function == "archive"
            assert comparison["graph"][0].function == "target"
        else:
            assert not hits and not s.covered_changed_lines
            assert not any("STATIC_CALLS" in p.relationships for p in s.paths)
        evidence = graph.evidence(inv.id, s.id)
        actual = {(e.source, e.relationship, e.target) for e in evidence.edges}
        for path in s.paths:
            assert all(
                (a, r, b) in actual
                for a, r, b in zip(path.nodes, path.relationships, path.nodes[1:])
            )
        assert graph.query(
            "MATCH (r:TestRun)-[:COVERS]->(f:FunctionVersion) WHERE r.revision<>f.revision RETURN count(f)"
        ) == [[0]]
        if case_id == "b01":
            graph.query("MATCH (a)-[r:COVERS]->(b {key:$id}) DELETE r", {"id": s.function_id})
            partial = graph.evidence(inv.id, s.id)
            assert partial.nodes and not any(e.relationship == "COVERS" for e in partial.edges)
            assert any(
                "COVERS" in p.relationships for p in graph.investigation(inv.id).suspects[0].paths
            )
            graph.query("MATCH (n) WHERE n.key IN $ids DETACH DELETE n", {"ids": s.evidence_ids})
            empty = graph.evidence(inv.id, s.id)
            assert empty.nodes == [] and empty.edges == []
    finally:
        graph.graph.delete()
