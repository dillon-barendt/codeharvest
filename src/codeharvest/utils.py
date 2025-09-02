from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path
from typing import Iterable

from rich.console import Console

console = Console()

SAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def sha1_of_bytes(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def read_safe(path: Path, max_bytes: int) -> bytes:
    with open(path, "rb") as f:
        buf = io.BytesIO()
        # stream in chunks in case of large files
        for chunk in iter(lambda: f.read(65536), b""):
            buf.write(chunk)
            if buf.tell() > max_bytes:
                break
        return buf.getvalue()


def safe_name_for(relpath: Path, suffix: str = "__") -> str:
    # Flatten relpath into a single filename that preserves hierarchy
    parts = [p for p in relpath.parts]
    fname = suffix.join(parts)
    fname = SAFE.sub("_", fname)
    return fname


def glob_excluded(relpath: Path, patterns: list[str]) -> bool:
    p = str(relpath)
    return any(Path(p).match(glob) for glob in patterns)


def tokenise_python(src: str) -> list[str]:
    # Lightweight tokeniser: words, identifiers, imports, def/class names
    # keeps it stdlib-only
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", src)
    return [t.lower() for t in tokens]


def cosine(a: dict[str, int], b: dict[str, int]) -> float:
    if not a or not b:
        return 0.0
    import math
    dot = sum(a.get(k, 0) * b.get(k, 0) for k in set(a) | set(b))
    mag_a = math.sqrt(sum(v * v for v in a.values()))
    mag_b = math.sqrt(sum(v * v for v in b.values()))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)