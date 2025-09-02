from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field


class HarvestConfig(BaseModel):
    """Runtime config; can be loaded from TOML if you want."""
    model_config = ConfigDict(extra="ignore")

    roots: list[str] = Field(default_factory=lambda: ["."], description="Root directories to scan")
    exclude_globs: list[str] = Field(
        default_factory=lambda: [
            ".git/**", ".venv/**", "venv/**", "node_modules/**", "__pycache__/**",
            "dist/**", "build/**", ".mypy_cache/**", ".ruff_cache/**", ".pytest_cache/**",
        ]
    )
    follow_symlinks: bool = False
    max_file_bytes: int = 2_000_000  # 2MB per file cap (tune as needed)
    similarity_threshold: float = 0.74  # token cosine + difflib hybrid
    flat_copy_suffix: str = "__"
    prefer_criteria: list[str] = Field(
        default_factory=lambda: ["num_defs", "num_lines", "size", "mtime"]
    )
    report_html: bool = False


@dataclass(slots=True)
class FileMeta:
    path: Path
    relpath: Path
    size: int
    mtime: float
    sha1: str
    num_lines: int
    num_classes: int
    num_funcs: int
    num_defs: int  # classes + funcs
    tokens: list[str]
    basename: str
    # Enhanced analysis fields
    complexity_score: float = 0.0
    has_docstring: bool = False
    num_imports: int = 0
    category: str = "unknown"  # script, module, test, config, etc.
    quality_score: float = 0.0

    @property
    def score_tuple(self) -> tuple[int, int, int, float]:
        return (self.num_defs, self.num_lines, self.size, self.mtime)
    
    @property
    def quality_tuple(self) -> tuple[float, int, bool, float]:
        """Quality-based scoring for selecting better files"""
        return (self.quality_score, self.num_defs, self.has_docstring, self.mtime)


@dataclass(slots=True)
class Group:
    key: str
    members: list[FileMeta]


class FileIndex(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    files: list[FileMeta]  # pydantic will serialize dataclasses too

    def iter(self) -> Iterable[FileMeta]:
        return iter(self.files)