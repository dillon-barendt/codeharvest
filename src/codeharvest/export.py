from __future__ import annotations

import shutil
from pathlib import Path

from rich.progress import track

from .models import FileIndex, HarvestConfig, FileMeta
from .utils import console, safe_name_for


def copy_flat(index: FileIndex, dest: str, cfg: HarvestConfig) -> int:
    out = Path(dest).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in track(index.files, description="Copying files"):
        fname = safe_name_for(f.relpath, suffix=cfg.flat_copy_suffix)
        dst = out / fname
        shutil.copy2(f.path, dst)
        n += 1
    console.print(f"[green]Copied {n} files to {out}")
    return n


def select_best(group: list[FileMeta], prefer: list[str]) -> FileMeta:
    keymap = {
        "num_defs": lambda m: m.num_defs,
        "num_lines": lambda m: m.num_lines,
        "size": lambda m: m.size,
        "mtime": lambda m: m.mtime,
    }
    def sort_key(m: FileMeta):
        return tuple(keymap[k](m) for k in prefer)
    return sorted(group, key=sort_key, reverse=True)[0]


def export_best_of_basename(index: FileIndex, dest: str, cfg: HarvestConfig) -> int:
    from .indexer import group_by_basename
    out = Path(dest).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for g in group_by_basename(index):
        best = select_best(g.members, cfg.prefer_criteria)
        dst = out / f"{g.key}"
        shutil.copy2(best.path, dst)
        n += 1
    console.print(f"[green]Exported {n} 'best-of' files by basename to {out}")
    return n