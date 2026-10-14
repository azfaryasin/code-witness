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
        return self.graph.query(statement, params or {}).result_set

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
