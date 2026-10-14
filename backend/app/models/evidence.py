from typing import Literal

from pydantic import BaseModel, Field


class CoverageRequest(BaseModel):
    revision: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    test_id: str = Field(min_length=4, max_length=1000)
    timeout_seconds: int = Field(default=30, ge=1, le=120)


class FileCoverage(BaseModel):
    executed_lines: list[int]
    test_lines: list[int]
    contexts: dict[str, list[str]]


class FunctionCoverage(BaseModel):
    function_id: str
    path: str
    function: str
    lines: list[int]


class CoverageRun(BaseModel):
    id: str
    repository_id: str
    revision: str
    test_id: str
    test_key: str
    outcome: Literal["PASSED", "FAILED", "ERROR", "TIMEOUT"]
    coverage_status: Literal["AVAILABLE", "UNAVAILABLE", "ERROR"]
    exit_code: int | None
    command: list[str]
    pytest_command: list[str] = Field(default_factory=list)
    cwd: str
    stdout: str
    stderr: str
    duration_seconds: float
    started_at: str
    timeout_seconds: int
    environment: dict[str, str]
    failure_signatures: list[str] = Field(default_factory=list)
    files: dict[str, FileCoverage] = Field(default_factory=dict)
    functions: list[FunctionCoverage] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidencePath(BaseModel):
    nodes: list[str]
    relationships: list[str]
    kind: Literal["observed", "static_inference", "change"]


class Suspect(BaseModel):
    id: str
    change_id: str
    commit: str
    path: str
    function: str | None
    function_id: str | None
    changed_ranges: list[tuple[int, int]]
    old_ranges: list[tuple[int, int]]
    patch: str
    tier: int = Field(ge=1, le=4)
    graph_distance: int | None = None
    covered_changed_lines: list[int] = Field(default_factory=list)
    paths: list[EvidencePath]
    evidence_ids: list[str]
    explanation: str
    warnings: list[str] = Field(default_factory=list)


class InvestigationRequest(BaseModel):
    repository_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    good: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    bad: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    test_id: str = Field(min_length=4, max_length=1000)
    timeout_seconds: int = Field(default=30, ge=1, le=120)


class Investigation(BaseModel):
    id: str
    repository_id: str
    good: str
    bad: str
    test_id: str
    good_run_id: str
    bad_run_id: str
    status: Literal["RANKED", "INCONCLUSIVE"]
    suspects: list[Suspect]
    warnings: list[str]


class EvidenceNode(BaseModel):
    id: str
    labels: list[str]
    revision: str | None = None
    path: str | None = None
    function: str | None = None
    start: int | None = None
    end: int | None = None


class EvidenceEdge(BaseModel):
    source: str
    target: str
    relationship: str
    role: str | None = None


class EvidenceGraph(BaseModel):
    nodes: list[EvidenceNode]
    edges: list[EvidenceEdge]
