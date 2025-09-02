from __future__ import annotations

from collections import defaultdict, Counter
from difflib import SequenceMatcher
from typing import Iterable

from .models import FileIndex, FileMeta, Group
from .utils import cosine


def group_by_basename(index: FileIndex) -> list[Group]:
    buckets: dict[str, list[FileMeta]] = defaultdict(list)
    for f in index.files:
        buckets[f.basename].append(f)
    return [Group(key=k, members=sorted(v, key=lambda m: m.score_tuple, reverse=True))
            for k, v in buckets.items()]


def _token_counter(f: FileMeta) -> Counter[str]:
    return Counter(f.tokens)


def cluster_similar(files: list[FileMeta], threshold: float) -> list[Group]:
    """Crude O(n^2) clustering by cosine(tokens) and difflib ratio on text fingerprints."""
    # Precompute counters (cheap) - use index instead of file object as key
    counters = {i: _token_counter(files[i]) for i in range(len(files))}

    # simple union-find style clustering
    parent = {i: i for i in range(len(files))}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    # compare all pairs (good enough for a few k files)
    for i in range(len(files)):
        for j in range(i + 1, len(files)):
            a, b = files[i], files[j]
            c = cosine(counters[i], counters[j])
            if c >= threshold:
                union(i, j)
            else:
                # fallback to difflib on 200 first tokens joined (cheap-ish)
                ta = " ".join(a.tokens[:200])
                tb = " ".join(b.tokens[:200])
                if SequenceMatcher(None, ta, tb).ratio() >= (threshold + 0.1):
                    union(i, j)

    clusters: dict[int, list[FileMeta]] = {}
    for i, f in enumerate(files):
        clusters.setdefault(find(i), []).append(f)

    groups = []
    for root, members in clusters.items():
        members.sort(key=lambda m: m.score_tuple, reverse=True)
        key = members[0].basename if members else "cluster"
        groups.append(Group(key=key, members=members))
    return groups