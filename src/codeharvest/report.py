from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Iterable

from jinja2 import Environment, BaseLoader
from rich.table import Table
from rich.console import Console

from .models import FileIndex, Group

console = Console()


MD_TEMPLATE = """# CodeHarvest Report

## Overview
- Total files: **{{ total }}**
- Unique basenames: **{{ uniq_basenames }}**
- Similarity clusters: **{{ clusters }}**
- Total size: **{{ total_size_mb }}** MB
- Documented files: **{{ documented_count }}** ({{ documented_percent }}%)

## Quality Analysis
{% for range_name, count in quality_distribution %}
- {{ range_name }}: **{{ count }}** files
{% endfor %}

## File Categories
{% for category, stats in category_stats %}
- **{{ category }}**: {{ stats.count }} files (avg quality: {{ stats.avg_quality }})
{% endfor %}

## Cleanup Opportunities
{% if potential_duplicates > 0 %}
- **{{ potential_duplicates }}** potential duplicate files found
{% endif %}
{% if empty_files > 0 %}
- **{{ empty_files }}** empty or minimal files found
{% endif %}
{% if high_complexity_files > 0 %}
- **{{ high_complexity_files }}** highly complex files (complexity > 15)
{% endif %}

## Top files by quality
{% for f in top_quality %}
- `{{ f.relpath }}` — quality={{ f.quality_score }}, category={{ f.category }}, complexity={{ f.complexity_score }}
{% endfor %}

## Top files by defs
{% for f in top_defs %}
- `{{ f.relpath }}` — defs={{ f.num_defs }}, lines={{ f.num_lines }}, quality={{ f.quality_score }}
{% endfor %}

## Groups by basename (top 10)
{% for g in groups_by_basename[:10] %}
### {{ g.key }} ({{ g.members|length }} files)
{% for m in g.members[:10] -%}
- `{{ m.relpath }}` (quality={{ m.quality_score }}, category={{ m.category }}, sha1={{ m.sha1[:7] }})
{% endfor %}
{% endfor %}

## Similarity clusters (top 10)
{% for g in clusters_by_similarity[:10] %}
### Cluster: {{ g.key }} ({{ g.members|length }} files)
{% for m in g.members[:10] -%}
- `{{ m.relpath }}` (quality={{ m.quality_score }}, category={{ m.category }})
{% endfor %}
{% endfor %}

## Recommendations
{% if potential_duplicates > 0 %}
- Consider running `codeharvest cleanup --dry-run` to see files that could be removed
{% endif %}
{% if documented_percent < 50 %}
- Consider adding docstrings to improve code documentation (currently {{ documented_percent }}%)
{% endif %}
{% if high_complexity_files > 0 %}
- Review highly complex files for potential refactoring opportunities
{% endif %}
"""


def write_markdown(index: FileIndex, groups: dict[str, list[Group]], out_dir: str) -> Path:
    from collections import Counter, namedtuple
    
    env = Environment(loader=BaseLoader())
    tpl = env.from_string(MD_TEMPLATE)

    by_base = groups["by_basename"]
    by_sim = groups["by_similarity"]

    # Calculate enhanced metrics
    total_size_bytes = sum(f.size for f in index.files)
    total_size_mb = round(total_size_bytes / (1024 * 1024), 2)
    
    documented_files = [f for f in index.files if f.has_docstring]
    documented_count = len(documented_files)
    documented_percent = round((documented_count / len(index.files)) * 100, 1) if index.files else 0
    
    # Quality distribution
    quality_ranges = [
        ("Low (0-2)", 0, 2),
        ("Medium (2-4)", 2, 4), 
        ("Good (4-6)", 4, 6),
        ("Excellent (6+)", 6, float('inf'))
    ]
    quality_distribution = []
    for range_name, low, high in quality_ranges:
        count = len([f for f in index.files if low <= f.quality_score < high])
        quality_distribution.append((range_name, count))
    
    # Category statistics
    CategoryStats = namedtuple('CategoryStats', ['count', 'avg_quality'])
    category_counts = Counter(f.category for f in index.files)
    category_stats = []
    for category, count in category_counts.most_common():
        files_in_category = [f for f in index.files if f.category == category]
        avg_quality = sum(f.quality_score for f in files_in_category) / count if count > 0 else 0
        category_stats.append((category, CategoryStats(count, round(avg_quality, 1))))
    
    # Cleanup opportunities
    potential_duplicates = len([g for g in by_base if len(g.members) > 1])
    empty_files = len([f for f in index.files if f.num_lines <= 3 and f.num_defs == 0 and f.basename != "__init__.py"])
    high_complexity_files = len([f for f in index.files if f.complexity_score > 15])
    
    # Top files by different criteria
    top_quality = sorted(index.files, key=lambda m: m.quality_score, reverse=True)[:20]
    top_defs = sorted(index.files, key=lambda m: (m.num_defs, m.num_lines), reverse=True)[:20]

    text = tpl.render(
        total=len(index.files),
        uniq_basenames=len(by_base),
        clusters=len(by_sim),
        total_size_mb=total_size_mb,
        documented_count=documented_count,
        documented_percent=documented_percent,
        quality_distribution=quality_distribution,
        category_stats=category_stats,
        potential_duplicates=potential_duplicates,
        empty_files=empty_files,
        high_complexity_files=high_complexity_files,
        top_quality=top_quality,
        top_defs=top_defs,
        groups_by_basename=by_base,
        clusters_by_similarity=by_sim,
    )
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    md = out / "codeharvest_report.md"
    md.write_text(text)
    console.print(f"[green]Wrote {md}")
    return md