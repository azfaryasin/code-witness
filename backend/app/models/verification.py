from typing import Literal

from app.models.evidence import CoverageRun, EvidenceGraph, Suspect
from pydantic import BaseModel, Field


class VerificationRequest(BaseModel):
    repository_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    good: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    bad: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    test_id: str = Field(min_length=4, max_length=1000)
    candidate_change_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    investigation_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    suspect_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    repeats: int = Field(default=2, ge=2, le=5)
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    reapply: bool = True
    scope: Literal["suspect", "commit"] = "suspect"


class GitAction(BaseModel):
    cwd: str
    argv: list[str]
    stdout: str = ""
    stderr: str = ""
    exit_code: int


class Experiment(BaseModel):
    id: str
    request: VerificationRequest
    candidate: Suspect
    state: Literal["PENDING", "RUNNING", "FINISHED"] = "PENDING"
    status: Literal["VERIFIED", "SUPPORTED", "REJECTED", "INCONCLUSIVE", "ERROR"] | None = None
    reason: str = "Queued"
    created_at: str
    finished_at: str | None = None
    duration_seconds: float = 0
    cancel_requested: bool = False
    patch: str = ""
    patch_sha256: str | None = None
    scope: str = ""
    good_runs: list[str] = Field(default_factory=list)
    bad_runs: list[str] = Field(default_factory=list)
    revert_runs: list[str] = Field(default_factory=list)
    reapply_runs: list[str] = Field(default_factory=list)
    reverted_revision: str | None = None
    reapplied_revision: str | None = None
    bad_tree: str | None = None
    reverted_tree: str | None = None
    reapplied_tree: str | None = None
    workspace: str | None = None
    workspace_repository_id: str | None = None
    git_actions: list[GitAction] = Field(default_factory=list)
    limitations: list[str] = Field(
        default_factory=lambda: [
            "Trusted fixtures only; worker filesystem and network are not sandboxed.",
            "Finite repeated runs cannot rule out all flakiness or external state.",
            "Results apply to this selected test and environment, not universal causation.",
            "Interaction effects may prevent attribution to a unique cause.",
        ]
    )


class VerificationReport(BaseModel):
    experiment: Experiment
    runs: list[CoverageRun]
    graph: EvidenceGraph
    reproduction: list[str]


class VerifySelection(BaseModel):
    suspect_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    repeats: int = Field(default=2, ge=2, le=5)
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    reapply: bool = True
    scope: Literal["suspect", "commit"] = "suspect"
