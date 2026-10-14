from app.analyzers.python import affected, analyze
from app.graph.store import GraphStore
from app.models.domain import IndexResult, Repository
from app.services.repository import RepositoryManager


class Indexer:
    def __init__(self, manager: RepositoryManager, graph: GraphStore):
        self.manager, self.graph = manager, graph

    def index(self, repo: Repository, good: str, bad: str) -> IndexResult:
        good, bad = self.manager.resolve(repo, good), self.manager.resolve(repo, bad)
        commits = self.manager.commits(repo, good, bad)
        revisions = {good, bad}
        for commit in commits:
            revisions.add(commit.sha)
            revisions.update(commit.parents[:1])
        analyses = {}
        warnings = [
            "Renames are represented as deletion/addition; cross-file calls are unresolved."
        ]
        self.graph.schema()
        for revision in sorted(revisions):
            self.graph.commit(repo, self.manager.commit(repo, revision))
            for path in self.manager.files(repo, revision):
                a = analyze(repo.id, revision, path, self.manager.source(repo, revision, path))
                analyses[(revision, path)] = a
                warnings.extend(a.warnings)
                if a.unknown_calls:
                    warnings.append(f"{revision}:{path}: {len(a.unknown_calls)} unresolved calls")
                self.graph.analysis(a)
        count = 0
        for commit in commits:
            if len(commit.parents) > 1:
                warnings.append(f"{commit.sha}: merge compared with first parent only")
            old = commit.parents[0]
            for change in self.manager.diff(repo, old, commit.sha):
                before = analyses.get((old, change.path))
                after = analyses.get((commit.sha, change.path))
                self.graph.change(
                    repo,
                    old,
                    commit.sha,
                    change,
                    affected(before, change.old_ranges) if before else [],
                    affected(after, change.new_ranges) if after else [],
                )
                count += 1
        self.graph.complete(repo, good, bad)
        return IndexResult(
            repository_id=repo.id,
            good=good,
            bad=bad,
            commits=len(revisions),
            files=len(analyses),
            functions=sum(s.kind == "function" for a in analyses.values() for s in a.symbols),
            changes=count,
            warnings=warnings,
        )
