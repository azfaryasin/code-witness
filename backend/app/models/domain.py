from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, Field


def key(*parts: str) -> str:
    return sha256("\0".join(parts).encode()).hexdigest()


class Repository(BaseModel):
    id: str
    path: str


class Commit(BaseModel):
    sha: str
    parents: list[str]
    subject: str


class Change(BaseModel):
    key: str
    path: str
    old_path: str
    status: str
    old_ranges: list[tuple[int, int]]
    new_ranges: list[tuple[int, int]]
    patch: str


class Symbol(BaseModel):
    key: str
    qualified_name: str
    kind: Literal["function", "class"]
    start: int
    end: int


class Call(BaseModel):
    source: str
    target: str
    line: int


class Analysis(BaseModel):
    repository_id: str
    revision: str
    path: str
    symbols: list[Symbol] = Field(default_factory=list)
    calls: list[Call] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    unknown_calls: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class IndexRequest(BaseModel):
    good: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")
    bad: str = Field(pattern=r"^[0-9a-fA-F]{7,64}$")


class IndexResult(BaseModel):
    repository_id: str
    good: str
    bad: str
    commits: int
    files: int
    functions: int
    changes: int
    warnings: list[str]


class Health(BaseModel):
    status: Literal["ok", "unavailable"]


class ErrorResponse(BaseModel):
    detail: str
