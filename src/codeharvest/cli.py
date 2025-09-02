from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich import print as rprint
from rich.progress import track

from .export import copy_flat, export_best_of_basename
from .grouper import build_groups
from .models import HarvestConfig
from .report import write_markdown
from .scanner import scan
from .utils import console

app = typer.Typer(add_help_option=True, no_args_is_help=True)


def _load_cfg(config: Optional[Path]) -> HarvestConfig:
    if not config:
        return HarvestConfig()
    import tomllib
    data = tomllib.loads(Path(config).read_text())
    return HarvestConfig(**data.get("codeharvest", data))


@app.command()
def collect(
    root: list[Path] = typer.Argument(..., help="Root(s) to scan"),
    out: Path = typer.Option("~/.codeharvest/review", help="Output directory for flat copies"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="TOML config file"),
    copy: bool = typer.Option(True, help="Copy flat files into --out"),
    report: bool = typer.Option(True, help="Write markdown report in --out"),
):
    """Scan roots, index all .py files, copy (flatten), and write a report."""
    cfg = _load_cfg(config)
    cfg.roots = [str(p.expanduser().resolve()) for p in root]

    console.rule("[bold cyan]Scanning")
    index = scan(cfg.roots, cfg)

    console.rule("[bold cyan]Grouping")
    groups = build_groups(index, cfg)

    out_dir = str(out.expanduser().resolve())
    if copy:
        copy_flat(index, out_dir, cfg)

    if report:
        write_markdown(index, groups, out_dir)

    meta = Path(out_dir) / "index.json"
    meta.write_text(json.dumps(index.model_dump(mode="json"), indent=2, default=str))
    rprint(f"[green]Indexed {len(index.files)} files. Metadata -> {meta}")


@app.command()
def bestof(
    root: list[Path] = typer.Argument(..., help="Root(s) to scan"),
    out: Path = typer.Option("~/.codeharvest/bestof", help="Output directory"),
    config: Optional[Path] = typer.Option(None, "--config", "-c"),
):
    """Export the 'best' file for every basename across all roots."""
    cfg = _load_cfg(config)
    cfg.roots = [str(p.expanduser().resolve()) for p in root]
    index = scan(cfg.roots, cfg)
    export_best_of_basename(index, str(out.expanduser().resolve()), cfg)


@app.command()
def diff(a: Path, b: Path):
    """Show a unified diff between two files."""
    import difflib
    la = a.read_text(errors="ignore").splitlines(keepends=False)
    lb = b.read_text(errors="ignore").splitlines(keepends=False)
    for line in difflib.unified_diff(la, lb, fromfile=str(a), tofile=str(b), n=3):
        print(line)


@app.command()
def cleanup(
    root: list[Path] = typer.Argument(..., help="Root(s) to scan for cleanup"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="TOML config file"),
    dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Show what would be deleted without actually deleting"),
    min_quality_diff: float = typer.Option(1.0, help="Minimum quality difference to consider one file better than another"),
    remove_empty: bool = typer.Option(True, help="Remove empty or near-empty Python files"),
    interactive: bool = typer.Option(True, "--interactive/--batch", help="Ask for confirmation before each deletion"),
):
    """Clean up duplicate and low-quality Python files."""
    cfg = _load_cfg(config)
    cfg.roots = [str(p.expanduser().resolve()) for p in root]
    
    console.rule("[bold red]Cleanup Analysis")
    index = scan(cfg.roots, cfg)
    groups = build_groups(index, cfg)
    
    files_to_remove = []
    removal_reasons = {}
    
    # Find duplicates by basename and remove inferior ones
    for group in groups["by_basename"]:
        if len(group.members) <= 1:
            continue
            
        # Sort by quality score (best first)
        sorted_members = sorted(group.members, key=lambda m: m.quality_tuple, reverse=True)
        best_file = sorted_members[0]
        
        for inferior in sorted_members[1:]:
            # Only remove if there's a significant quality difference or they're identical
            if (best_file.sha1 == inferior.sha1 or 
                best_file.quality_score - inferior.quality_score >= min_quality_diff):
                files_to_remove.append(inferior)
                reason = "identical" if best_file.sha1 == inferior.sha1 else f"inferior quality ({inferior.quality_score:.1f} vs {best_file.quality_score:.1f})"
                removal_reasons[str(inferior.path)] = f"Duplicate of {best_file.relpath}: {reason}"
    
    # Find similar files and remove lower quality ones
    for group in groups["by_similarity"]:
        if len(group.members) <= 1:
            continue
            
        # Sort by quality score (best first)
        sorted_members = sorted(group.members, key=lambda m: m.quality_tuple, reverse=True)
        best_file = sorted_members[0]
        
        for similar in sorted_members[1:]:
            if best_file.quality_score - similar.quality_score >= min_quality_diff:
                if similar not in files_to_remove:  # Avoid duplicates
                    files_to_remove.append(similar)
                    removal_reasons[str(similar.path)] = f"Similar to better file {best_file.relpath} (quality: {similar.quality_score:.1f} vs {best_file.quality_score:.1f})"
    
    # Find empty/minimal files
    if remove_empty:
        for file in index.files:
            if (file.num_lines <= 3 and file.num_defs == 0 and 
                file.basename != "__init__.py" and file not in files_to_remove):
                files_to_remove.append(file)
                removal_reasons[str(file.path)] = f"Near-empty file ({file.num_lines} lines, no definitions)"
    
    if not files_to_remove:
        rprint("[green]No files identified for cleanup!")
        return
    
    # Group by category for better reporting
    by_category = {}
    total_size = 0
    for file in files_to_remove:
        by_category.setdefault(file.category, []).append(file)
        total_size += file.size
    
    # Show summary
    rprint(f"\n[yellow]Found {len(files_to_remove)} files for cleanup ({total_size / 1024:.1f} KB total):")
    for category, files in by_category.items():
        rprint(f"  {category}: {len(files)} files")
    
    # Show details
    if dry_run:
        rprint(f"\n[cyan]Files that would be removed (dry run):")
    else:
        rprint(f"\n[red]Files to be removed:")
        
    for file in files_to_remove[:20]:  # Show first 20
        reason = removal_reasons[str(file.path)]
        rprint(f"  {file.relpath} - {reason}")
    
    if len(files_to_remove) > 20:
        rprint(f"  ... and {len(files_to_remove) - 20} more files")
    
    if dry_run:
        rprint(f"\n[yellow]This was a dry run. Use --execute to actually remove files.")
        return
    
    # Execute cleanup
    removed_count = 0
    for file in files_to_remove:
        should_remove = True
        if interactive:
            reason = removal_reasons[str(file.path)]
            should_remove = typer.confirm(f"Remove {file.relpath}? ({reason})")
        
        if should_remove:
            try:
                file.path.unlink()
                removed_count += 1
                rprint(f"[red]Removed: {file.relpath}")
            except Exception as e:
                rprint(f"[yellow]Failed to remove {file.relpath}: {e}")
    
    rprint(f"\n[green]Cleanup complete: removed {removed_count} files")


@app.command()
def analyze(
    root: list[Path] = typer.Argument(..., help="Root(s) to analyze"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="TOML config file"),
    by_size: bool = typer.Option(False, "--by-size", help="Show size-based analysis"),
    large_threshold_kb: int = typer.Option(100, help="Threshold in KB for considering files 'large'"),
):
    """Analyze Python files with size and quality metrics."""
    cfg = _load_cfg(config)
    cfg.roots = [str(p.expanduser().resolve()) for p in root]
    index = scan(cfg.roots, cfg)
    
    if not index.files:
        rprint("[yellow]No Python files found in the specified directories.")
        rprint("Make sure the paths contain .py files and check your exclude patterns.")
        return
    
    if by_size:
        console.rule("[bold cyan]Size Analysis")
        
        # Size distribution
        large_files = [f for f in index.files if f.size > large_threshold_kb * 1024]
        huge_files = [f for f in index.files if f.size > 1024 * 1024]  # > 1MB
        total_size_mb = sum(f.size for f in index.files) / (1024 * 1024)
        
        rprint(f"Total size: {total_size_mb:.1f} MB")
        rprint(f"Large files (>{large_threshold_kb}KB): {len(large_files)}")
        rprint(f"Huge files (>1MB): {len(huge_files)}")
        
        if large_files:
            rprint(f"\nTop 10 largest files:")
            largest = sorted(large_files, key=lambda f: f.size, reverse=True)[:10]
            for f in largest:
                size_kb = f.size / 1024
                rprint(f"  {f.relpath} - {size_kb:.1f}KB (quality: {f.quality_score:.1f}, {f.num_lines} lines)")
        
        # Size efficiency analysis
        rprint(f"\nSize efficiency (quality per KB):")
        efficient_files = []
        for f in index.files:
            if f.size > 1024:  # Only consider files > 1KB
                efficiency = f.quality_score / (f.size / 1024)  # quality per KB
                efficient_files.append((f, efficiency))
        
        efficient_files.sort(key=lambda x: x[1], reverse=True)
        rprint(f"Most efficient files (high quality per KB):")
        for f, eff in efficient_files[:10]:
            rprint(f"  {f.relpath} - {eff:.2f} quality/KB (size: {f.size/1024:.1f}KB)")
        
        rprint(f"\nLeast efficient files (low quality per KB):")
        for f, eff in efficient_files[-10:]:
            if eff < 0.1:  # Only show really inefficient ones
                rprint(f"  {f.relpath} - {eff:.2f} quality/KB (size: {f.size/1024:.1f}KB)")
        
        return
    
    # Regular stats with enhanced quality analysis
    console.rule("[bold cyan]File Analysis")
    from collections import Counter
    
    rprint(f"Total files analyzed: {len(index.files)}")
    rprint(f"Total size: {sum(f.size for f in index.files) / (1024 * 1024):.1f} MB")
    
    # Quality distribution
    rprint(f"\nQuality distribution:")
    quality_ranges = [(0, 2, "Low"), (2, 4, "Medium"), (4, 6, "Good"), (6, float('inf'), "Excellent")]
    for low, high, label in quality_ranges:
        count = len([f for f in index.files if low <= f.quality_score < high])
        percentage = (count / len(index.files)) * 100 if index.files else 0
        rprint(f"  {label} ({low}-{high if high != float('inf') else '∞'}): {count} files ({percentage:.1f}%)")


@app.command()
def stats(root: list[Path]):
    """Quick stats by basename (how many duplicates), top defs, etc."""
    cfg = HarvestConfig(roots=[str(p.expanduser().resolve()) for p in root])
    index = scan(cfg.roots, cfg)

    if not index.files:
        rprint("[yellow]No Python files found in the specified directories.")
        rprint("Make sure the paths contain .py files and check your exclude patterns.")
        return

    from collections import Counter
    base_counts = Counter([f.basename for f in index.files]).most_common(20)
    print("Top duplicate basenames:")
    for name, cnt in base_counts:
        print(f"{name:30} x{cnt}")

    top_defs = sorted(index.files, key=lambda m: (m.num_defs, m.num_lines), reverse=True)[:20]
    print("\nTop by defs:")
    for m in top_defs:
        print(f"{m.relpath} — defs={m.num_defs} lines={m.num_lines}")
    
    # Enhanced stats with quality and categories
    print(f"\nQuality distribution:")
    quality_ranges = [(0, 2), (2, 4), (4, 6), (6, float('inf'))]
    for low, high in quality_ranges:
        count = len([f for f in index.files if low <= f.quality_score < high])
        range_str = f"{low}-{high-1}" if high != float('inf') else f"{low}+"
        print(f"  Quality {range_str}: {count} files")
    
    print(f"\nBy category:")
    category_counts = Counter([f.category for f in index.files]).most_common()
    for category, count in category_counts:
        if count > 0:
            avg_quality = sum(f.quality_score for f in index.files if f.category == category) / count
            print(f"  {category}: {count} files (avg quality: {avg_quality:.1f})")
        else:
            print(f"  {category}: {count} files")
    
    print(f"\nComplexity analysis:")
    high_complexity = [f for f in index.files if f.complexity_score > 15]
    print(f"  High complexity (>15): {len(high_complexity)} files")
    
    documented = [f for f in index.files if f.has_docstring]
    if len(index.files) > 0:
        print(f"  With docstrings: {len(documented)} files ({len(documented)/len(index.files)*100:.1f}%)")
    else:
        print(f"  With docstrings: {len(documented)} files")