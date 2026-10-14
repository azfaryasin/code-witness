import json
from uuid import uuid4

from app.core.errors import InputError
from app.coverage.service import CoverageService, validate_test_id
from app.graph.evidence_queries import (
    CANDIDATES,
    CHANGES_COVERING_FUNCTIONS,
    DIRECT_EVIDENCE,
    FILE_EVIDENCE,
    STATIC_EVIDENCE,
)
from app.graph.store import GraphStore
from app.models.domain import Repository, key
from app.models.evidence import EvidencePath, Investigation, InvestigationRequest, Suspect
from app.services.indexer import Indexer
from app.services.repository import RepositoryManager


def remaining_ranges(ranges, bounds):
    """Subtract symbol bounds without expanding large changed ranges into line sets."""
    result = list(ranges)
    for left, right in bounds:
        next_ranges = []
        for start, end in result:
            if right < start or left > end:
                next_ranges.append((start, end))
            else:
                if start < left:
                    next_ranges.append((start, left - 1))
                if right < end:
                    next_ranges.append((right + 1, end))
        result = next_ranges
    return result


class RankingService:
    def __init__(self, manager: RepositoryManager, graph: GraphStore, coverage: CoverageService):
        self.manager, self.graph, self.coverage = manager, graph, coverage

    def investigate(self, repo: Repository, request: InvestigationRequest) -> Investigation:
        self.coverage.authorize(repo)
        validate_test_id(request.test_id)
        index = Indexer(self.manager, self.graph).index(repo, request.good, request.bad)
        good = self.coverage.run(repo, index.good, request.test_id, request.timeout_seconds)
        bad = self.coverage.run(repo, index.bad, request.test_id, request.timeout_seconds)
        commits = [c.sha for c in self.manager.commits(repo, index.good, index.bad)]
        suspects = self.rank(repo, commits, bad.id)
        established = good.outcome == "PASSED" and bad.outcome == "FAILED"
        warnings = [
            *index.warnings,
            *good.warnings,
            *bad.warnings,
            "Suspect tiers express evidence relevance, not causality or probability.",
            "Baselines ran once each; flaky behavior has not been excluded.",
        ]
        if not established:
            warnings.append("A passing baseline and failing assertion were not both established")
        investigation = Investigation(
            id=uuid4().hex,
            repository_id=repo.id,
            good=index.good,
            bad=index.bad,
            test_id=request.test_id,
            good_run_id=good.id,
            bad_run_id=bad.id,
            suspects=suspects,
            status="RANKED"
            if established and bad.coverage_status == "AVAILABLE"
            else "INCONCLUSIVE",
            warnings=warnings,
        )
        self.graph.save_investigation(investigation)
        return investigation

    def equivalent(self, repo, source_revision, bad_revision, path, function_id):
        """Only exact whole-file identity permits an explicit cross-revision link."""
        try:
            if self.manager.source(repo, source_revision, path) != self.manager.source(
                repo, bad_revision, path
            ):
                return None
        except InputError:
            return None
        rows = self.graph.query(
            "MATCH (a:FunctionVersion {key:$source}) "
            "MATCH (:FileVersion {key:$file})-[:DEFINES]->(b:FunctionVersion) "
            "WHERE a.qualified_name=b.qualified_name AND a.start=b.start AND a.end=b.end "
            "MERGE (a)-[:SAME_SOURCE {basis:'identical_file_bytes'}]->(b) RETURN b.key",
            {"source": function_id, "file": key(repo.id, bad_revision, path)},
        )
        return rows[0][0] if len(rows) == 1 else None

    def rank(self, repo: Repository, commits: list[str], run_id: str) -> list[Suspect]:
        run = self.graph.run(run_id)
        if run.repository_id != repo.id:
            raise InputError("Coverage run belongs to a different repository")
        rows = self.graph.query(CANDIDATES, {"repository": repo.id, "commits": commits})
        if len(rows) > 5000:
            raise InputError("Candidate limit of 5,000 exceeded; narrow the revision range")
        directly_changed = {
            (r[0], r[1])
            for r in self.graph.query(
                CHANGES_COVERING_FUNCTIONS,
                {"repository": repo.id, "commits": commits, "run": run_id},
            )
        }
        # Prefer the new version of a symbol, retaining old-only symbols for deletions.
        grouped = {}
        old_symbols = {}
        by_change = {}
        for row in rows:
            by_change.setdefault(row[0], []).append(row)
            if row[11] == "old":
                old_symbols[(row[0], row[7])] = row
        # Preserve module-level edits even when the same file also changes a function.
        for changes in by_change.values():
            if not any(r[6] for r in changes):
                continue
            new_remaining = remaining_ranges(
                json.loads(changes[0][3]),
                [(r[8], r[9]) for r in changes if r[6] and r[11] == "new"],
            )
            old_remaining = remaining_ranges(
                json.loads(changes[0][4]),
                [(r[8], r[9]) for r in changes if r[6] and r[11] == "old"],
            )
            if new_remaining or old_remaining:
                module = list(changes[0])
                module[3], module[4] = json.dumps(new_remaining), json.dumps(old_remaining)
                module[6:12] = [None] * 6
                grouped[(module[0], None)] = module
        for row in rows:
            ident = (row[0], row[7])
            if ident not in grouped or row[11] == "new":
                grouped[ident] = row
        suspects = []
        for row in grouped.values():
            (
                change,
                commit,
                path,
                new_json,
                old_json,
                patch,
                fid,
                name,
                start,
                end,
                revision,
                side,
                ck,
            ) = row
            new_ranges, old_ranges = json.loads(new_json), json.loads(old_json)
            if fid:
                old_symbol = old_symbols.get((change, name))
                old_ranges = (
                    [
                        (max(a, old_symbol[8]), min(b, old_symbol[9]))
                        for a, b in old_ranges
                        if a <= old_symbol[9] and old_symbol[8] <= b
                    ]
                    if old_symbol
                    else []
                )
                if side == "new":
                    new_ranges = [
                        (max(a, start), min(b, end))
                        for a, b in new_ranges
                        if a <= end and start <= b
                    ]
                else:
                    new_ranges = []
            paths = [
                EvidencePath(
                    nodes=[ck, change] + ([fid] if fid else []),
                    relationships=["CONTAINS"] + (["MODIFIES"] if fid else []),
                    kind="change",
                )
            ]
            evidence = [change, run.id, run.test_key]
            warnings = []
            target = fid if revision == run.revision and side == "new" else None
            if fid and side == "new" and revision != run.revision:
                target = self.equivalent(repo, revision, run.revision, path, fid)
                if target:
                    paths.append(
                        EvidencePath(
                            nodes=[fid, target],
                            relationships=["SAME_SOURCE"],
                            kind="static_inference",
                        )
                    )
            if fid and not target:
                warnings.append(
                    "No safe same-source correspondence to the tested revision; coverage relevance is unknown"
                )
            tier, distance, overlap = 4, None, []
            explanation = "Change lies in the revision range; no positive coverage or bounded dependency evidence was found."
            if run.coverage_status != "AVAILABLE" or run.outcome != "FAILED":
                warnings.append(
                    "Failing-test coverage unavailable; absence of evidence does not exclude this change"
                )
            else:
                direct = (
                    self.graph.query(DIRECT_EVIDENCE, {"run": run_id, "function": target})
                    if target and ((change, fid) in directly_changed or target != fid)
                    else []
                )
                if direct:
                    lines = direct[0][2]
                    overlap = sorted(
                        line for line in lines if any(a <= line <= b for a, b in new_ranges)
                    )
                    tier, distance = (1 if overlap else 2), 0
                    paths.append(
                        EvidencePath(
                            nodes=[run_id, target], relationships=["COVERS"], kind="observed"
                        )
                    )
                    explanation = (
                        f"Changed lines {overlap} executed in the selected test's contexts."
                        if overlap
                        else "The changed function body executed, but its changed lines were not observed executing."
                    )
                elif target:
                    static = self.graph.query(STATIC_EVIDENCE, {"run": run_id, "function": target})
                    if static:
                        nodes, distance = static[0]
                        tier = 3
                        paths.append(
                            EvidencePath(
                                nodes=[run_id, *nodes],
                                relationships=["COVERS", *(["STATIC_CALLS"] * distance)],
                                kind="static_inference",
                            )
                        )
                        explanation = f"A covered function reaches this change through {distance} static call edge(s); this is not an observed call trace."
                # Module/class changes can have line evidence without function-body evidence.
                if not fid and commit == run.revision:
                    observed = self.graph.query(
                        FILE_EVIDENCE, {"run": run_id, "file": key(repo.id, run.revision, path)}
                    )
                    if observed:
                        overlap = sorted(
                            line
                            for line in observed[0][2]
                            if any(a <= line <= b for a, b in new_ranges)
                        )
                        if overlap:
                            tier, distance = 1, 0
                            paths.append(
                                EvidencePath(
                                    nodes=observed[0][:2],
                                    relationships=["COVERS_FILE"],
                                    kind="observed",
                                )
                            )
                            explanation = f"Changed module lines {overlap} executed in selected test contexts."
            paths.append(
                EvidencePath(
                    nodes=[run_id, run.test_key], relationships=["EXECUTES"], kind="observed"
                )
            )
            if run.outcome == "FAILED":
                paths.append(
                    EvidencePath(
                        nodes=[run_id, key(run_id, "failure")],
                        relationships=["OBSERVED"],
                        kind="observed",
                    )
                )
            evidence.extend(node for p in paths for node in p.nodes)
            suspects.append(
                Suspect(
                    id=key(change, fid or "file"),
                    change_id=change,
                    commit=commit,
                    path=path,
                    function=name,
                    function_id=fid,
                    changed_ranges=new_ranges,
                    old_ranges=old_ranges,
                    patch=patch,
                    tier=tier,
                    graph_distance=distance,
                    covered_changed_lines=overlap,
                    paths=paths,
                    evidence_ids=sorted(set(evidence)),
                    explanation=explanation,
                    warnings=warnings,
                )
            )
        return sorted(
            suspects,
            key=lambda s: (
                s.tier,
                s.graph_distance if s.graph_distance is not None else 99,
                -len(s.covered_changed_lines),
                s.commit,
                s.path,
                s.function or "",
                s.id,
            ),
        )
