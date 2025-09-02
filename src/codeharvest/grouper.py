from __future__ import annotations

from .models import FileIndex, Group, HarvestConfig
from .indexer import group_by_basename, cluster_similar


def build_groups(index: FileIndex, cfg: HarvestConfig) -> dict[str, list[Group]]:
    return {
        "by_basename": group_by_basename(index),
        "by_similarity": cluster_similar(index.files, cfg.similarity_threshold),
    }