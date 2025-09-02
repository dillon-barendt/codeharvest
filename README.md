# codeharvest

Harvest scattered `.py` files across multiple roots, flatten-copy to a review dir, group by basename & similarity, dedupe, and generate a report.

## Installation and Usage

### Using uv (Recommended)

The easiest way to run codeharvest is using `uv` tool commands:

```bash
# Quick analysis of your Python files
uv tool run --from . codeharvest analyze ~/my_projects

# Analyze with size-based metrics
uv tool run --from . codeharvest analyze ~/my_projects --by-size

# Preview cleanup opportunities (safe dry-run)
uv tool run --from . codeharvest cleanup ~/my_projects --dry-run

# Collect and organize all Python files
uv tool run --from . codeharvest collect ~/my_projects --out ~/codeharvest_review

# Get quick statistics
uv tool run --from . codeharvest stats ~/my_projects
```

### Alternative Usage

If you prefer not to use uv, you can run directly with Python:

```bash
python -c "from src.codeharvest.cli import app; app()" analyze ~/my_projects
```

## Available Commands

- **`analyze`** - Analyze Python files with quality and size metrics
- **`collect`** - Scan, index, copy files, and generate comprehensive reports
- **`bestof`** - Export the best version of each filename across all roots
- **`cleanup`** - Clean up duplicate and low-quality Python files (with dry-run safety)
- **`stats`** - Quick statistics on duplicate basenames and file quality
- **`diff`** - Show unified diff between two files

## Examples

### Basic Analysis
```bash
# Analyze code quality across multiple projects
uv tool run --from . codeharvest analyze ~/work_projects ~/personal_projects

# Size analysis to find large files
uv tool run --from . codeharvest analyze ~/projects --by-size --large-threshold-kb 50
```

### Cleanup Operations
```bash
# Safe preview of cleanup opportunities
uv tool run --from . codeharvest cleanup ~/projects --dry-run

# Interactive cleanup with custom quality threshold
uv tool run --from . codeharvest cleanup ~/projects --execute --interactive --min-quality-diff 2.0
```

### File Organization
```bash
# Collect and organize all Python files with detailed report
uv tool run --from . codeharvest collect ~/scattered_code --out ~/organized_review

# Export only the best version of each filename
uv tool run --from . codeharvest bestof ~/all_projects --out ~/best_versions
```

## Configuration

You can use TOML configuration files for repeated operations:

```toml
# config.toml
[codeharvest]
roots = ["~/work_projects", "~/personal_code"]
exclude_globs = [".git/**", ".venv/**", "__pycache__/**"]
similarity_threshold = 0.8
```

```bash
uv tool run --from . codeharvest analyze --config config.toml
```
