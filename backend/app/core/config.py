import os
from pathlib import Path

from pydantic import BaseModel, Field


class Settings(BaseModel):
    repository_roots: list[Path] = Field(
        default_factory=lambda: [
            Path(p)
            for p in os.getenv("CODEWITNESS_REPOSITORY_ROOTS", "/repositories").split(os.pathsep)
            if p
        ]
    )
    graph_host: str = Field(default_factory=lambda: os.getenv("FALKORDB_HOST", "localhost"))
    graph_port: int = Field(default_factory=lambda: int(os.getenv("FALKORDB_PORT", "6379")))
    graph_name: str = Field(default_factory=lambda: os.getenv("FALKORDB_GRAPH", "codewitness"))
    trusted_repositories: list[Path] = Field(
        default_factory=lambda: [
            Path(p)
            for p in os.getenv("CODEWITNESS_TRUSTED_REPOSITORIES", "").split(os.pathsep)
            if p
        ]
    )
