from app.models.domain import Repository
from pydantic import BaseModel


class RepositoryOverview(Repository):
    trusted: bool
    files: int
    functions: int


class TestCatalog(BaseModel):
    revision: str
    tests: list[str]
    warnings: list[str]


class InvestigationSummary(BaseModel):
    id: str
    repository_id: str
    good: str
    bad: str
    test_id: str
    status: str
    suspects: int
