import json
from functools import cached_property

from app.core.config import Settings
from app.core.errors import MissingError
from app.models.domain import Analysis, Change, Commit, Repository, key
from falkordb import FalkorDB

LABELS = (
    "Repository",
    "Commit",
    "Change",
    "FileVersion",
    "FunctionVersion",
    "ClassVersion",
    "Test",
    "TestRun",
    "Failure",
    "Experiment",
    "IndexRange",
    "Investigation",
)


class GraphStore:
    def __init__(self, settings: Settings):
        self.settings = settings

    @cached_property
    def graph(self):
        return FalkorDB(
            host=self.settings.graph_host,
            port=self.settings.graph_port,
            socket_timeout=5,
            socket_connect_timeout=2,
        ).select_graph(self.settings.graph_name)

    def query(self, statement: str, params: dict | None = None):
        return self.graph.query(statement, params or {}, timeout=5000).result_set

    def ready(self) -> None:
        self.query("RETURN 1")

    def schema(self) -> None:
        existing = self.query("CALL db.indexes() YIELD label, properties RETURN label, properties")
        indexed = {row[0] for row in existing if "key" in row[1]}
        for label in LABELS:
            if label not in indexed:
                self.graph.create_node_range_index(label, "key")

    def register(self, repo: Repository) -> None:
        self.query("MERGE (r:Repository {key:$id}) SET r.path=$path", repo.model_dump())

    def repository(self, repository_id: str) -> Repository:
        rows = self.query("MATCH (r:Repository {key:$id}) RETURN r.path", {"id": repository_id})
        if not rows:
            raise MissingError("Repository is not registered")
        return Repository(id=repository_id, path=rows[0][0])

    def commit(self, repo: Repository, commit: Commit) -> None:
        ck = key(repo.id, commit.sha)
        self.query(
            "MATCH (r:Repository {key:$repo}) MERGE (c:Commit {key:$key}) "
            "SET c.sha=$sha,c.subject=$subject,c.parents=$parents "
            "MERGE (r)-[:HAS_COMMIT]->(c)",
            {"repo": repo.id, "key": ck, **commit.model_dump()},
        )
        for parent in commit.parents:
            self.query(
                "MATCH (c:Commit {key:$child}) MERGE (p:Commit {key:$parent}) "
                "SET p.sha=$sha MERGE (p)-[:PARENT_OF]->(c)",
                {"child": ck, "parent": key(repo.id, parent), "sha": parent},
            )

    def commits(self, repo: Repository) -> list[Commit]:
        rows = self.query(
            "MATCH (:Repository {key:$id})-[:HAS_COMMIT]->(c:Commit) "
            "RETURN c.sha,c.parents,c.subject ORDER BY c.sha LIMIT 1000",
            {"id": repo.id},
        )
        return [Commit(sha=r[0], parents=r[1], subject=r[2]) for r in rows]

    def analysis(self, a: Analysis) -> None:
        fk = key(a.repository_id, a.revision, a.path)
        self.query(
            "MATCH (c:Commit {key:$commit}) MERGE (f:FileVersion {key:$key}) "
            "SET f.path=$path,f.revision=$revision,f.imports=$imports,"
            "f.unknown_calls=$unknown,f.warnings=$warnings MERGE (c)-[:HAS_FILE]->(f)",
            {
                "commit": key(a.repository_id, a.revision),
                "key": fk,
                "path": a.path,
                "revision": a.revision,
                "imports": a.imports,
                "unknown": a.unknown_calls,
                "warnings": a.warnings,
            },
        )
        for s in a.symbols:
            label = "FunctionVersion" if s.kind == "function" else "ClassVersion"
            self.query(
                f"MATCH (f:FileVersion {{key:$file}}) MERGE (s:{label} {{key:$key}}) "
                "SET s.qualified_name=$qualified_name,s.start=$start,s.end=$end,"
                "s.revision=$revision,s.path=$path MERGE (f)-[:DEFINES]->(s)",
                {**s.model_dump(), "file": fk, "revision": a.revision, "path": a.path},
            )
        for call in a.calls:
            self.query(
                "MATCH (a:FunctionVersion {key:$source}),(b:FunctionVersion {key:$target}) "
                "MERGE (a)-[:STATIC_CALLS {line:$line}]->(b)",
                call.model_dump(),
            )

    def change(
        self,
        repo: Repository,
        old: str,
        new: str,
        change: Change,
        old_symbols: list,
        new_symbols: list,
    ) -> None:
        params = {**change.model_dump(), "commit": key(repo.id, new), "old": old, "new": new}
        params["old_ranges"] = json.dumps(change.old_ranges)
        params["new_ranges"] = json.dumps(change.new_ranges)
        self.query(
            "MATCH (c:Commit {key:$commit}) MERGE (d:Change {key:$key}) "
            "SET d.path=$path,d.old_path=$old_path,d.status=$status,d.patch=$patch,"
            "d.old_revision=$old,d.revision=$new,d.old_ranges=$old_ranges,"
            "d.new_ranges=$new_ranges MERGE (c)-[:CONTAINS]->(d)",
            params,
        )
        for side, symbols in [("old", old_symbols), ("new", new_symbols)]:
            for symbol in symbols:
                self.query(
                    "MATCH (d:Change {key:$change}),(s {key:$symbol}) "
                    "MERGE (d)-[:MODIFIES {side:$side}]->(s)",
                    {"change": change.key, "symbol": symbol.key, "side": side},
                )

    def complete(self, repo: Repository, good: str, bad: str) -> None:
        self.query(
            "MATCH (r:Repository {key:$repo}) MERGE (i:IndexRange {key:$key}) "
            "SET i.good=$good,i.bad=$bad,i.status='COMPLETED' "
            "MERGE (r)-[:INDEXED]->(i)",
            {"repo": repo.id, "key": key(repo.id, good, bad), "good": good, "bad": bad},
        )

    def save_run(self, run) -> None:
        from app.models.evidence import CoverageRun

        run = CoverageRun.model_validate(run)
        existing = self.query("MATCH (r:TestRun {key:$id}) RETURN r.payload", {"id": run.id})
        if existing and existing[0][0]:
            if CoverageRun.model_validate_json(existing[0][0]) != run:
                from app.core.errors import InputError

                raise InputError("Recorded TestRun evidence is immutable")
            return
        self.query(
            "MATCH (:Repository {key:$repository})-[:HAS_COMMIT]->(c:Commit {sha:$revision}) "
            "MERGE (t:Test {key:$test}) SET t.node_id=$node_id,t.revision=$revision "
            "MERGE (r:TestRun {key:$id}) SET r.revision=$revision,r.repository_id=$repository "
            "MERGE (r)-[:EXECUTES]->(t) MERGE (r)-[:AT_REVISION]->(c)",
            {
                "repository": run.repository_id,
                "revision": run.revision,
                "test": run.test_key,
                "node_id": run.test_id,
                "id": run.id,
            },
        )
        if run.coverage_status == "AVAILABLE":
            for function in run.functions:
                self.query(
                    "MATCH (r:TestRun {key:$run}),(f:FunctionVersion {key:$function}) "
                    "WHERE f.revision=r.revision MERGE (r)-[c:COVERS]->(f) "
                    "SET c.lines=$lines",
                    {"run": run.id, "function": function.function_id, "lines": function.lines},
                )
            for path, coverage in run.files.items():
                if coverage.test_lines:
                    self.query(
                        "MATCH (r:TestRun {key:$run}),(f:FileVersion {key:$file}) "
                        "WHERE r.revision=f.revision MERGE (r)-[c:COVERS_FILE]->(f) "
                        "SET c.lines=$lines",
                        {
                            "run": run.id,
                            "file": key(run.repository_id, run.revision, path),
                            "lines": coverage.test_lines,
                        },
                    )
        if run.outcome == "FAILED":
            self.query(
                "MATCH (r:TestRun {key:$id}) MERGE (f:Failure {key:$failure}) "
                "SET f.kind='pytest_assertion',f.test_run_id=$id "
                "MERGE (r)-[:OBSERVED]->(f)",
                {"id": run.id, "failure": key(run.id, "failure")},
            )
        self.query(
            "MATCH (r:TestRun {key:$id}) SET r.payload=$payload",
            {"id": run.id, "payload": run.model_dump_json()},
        )

    def run(self, run_id: str):
        from app.models.evidence import CoverageRun

        rows = self.query("MATCH (r:TestRun {key:$id}) RETURN r.payload", {"id": run_id})
        if not rows or not rows[0][0]:
            raise MissingError("Completed test run not found")
        return CoverageRun.model_validate_json(rows[0][0])

    def covered_functions(self, run_id: str):
        from app.graph.evidence_queries import COVERED_FUNCTIONS

        return self.query(COVERED_FUNCTIONS, {"run": run_id})

    def save_investigation(self, investigation):
        self.query(
            "MERGE (i:Investigation {key:$id}) SET i.payload=$payload "
            "WITH i MATCH (g:TestRun {key:$good}),(b:TestRun {key:$bad}) "
            "MERGE (i)-[:BASELINE]->(g) MERGE (i)-[:FAILING_RUN]->(b)",
            {
                "id": investigation.id,
                "payload": investigation.model_dump_json(),
                "good": investigation.good_run_id,
                "bad": investigation.bad_run_id,
            },
        )

    def investigation(self, investigation_id: str):
        from app.models.evidence import Investigation

        rows = self.query(
            "MATCH (i:Investigation {key:$id}) RETURN i.payload", {"id": investigation_id}
        )
        if not rows:
            raise MissingError("Investigation not found")
        return Investigation.model_validate_json(rows[0][0])

    def evidence(self, investigation_id: str, suspect_id: str):
        from app.graph.evidence_queries import EVIDENCE_EDGES, EVIDENCE_NODES
        from app.models.evidence import EvidenceEdge, EvidenceGraph, EvidenceNode

        investigation = self.investigation(investigation_id)
        suspect = next((s for s in investigation.suspects if s.id == suspect_id), None)
        if suspect is None:
            raise MissingError("Suspect not found in this investigation")
        params = {"ids": suspect.evidence_ids}
        return EvidenceGraph(
            nodes=[
                EvidenceNode(id=r[0], labels=r[1], revision=r[2], path=r[3], function=r[4])
                for r in self.query(EVIDENCE_NODES, params)
            ],
            edges=[
                EvidenceEdge(source=r[0], target=r[1], relationship=r[2])
                for r in self.query(EVIDENCE_EDGES, params)
            ],
        )
