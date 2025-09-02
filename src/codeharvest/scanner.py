from __future__ import annotations

import ast
import os
from collections import Counter
from pathlib import Path
from typing import Iterable

from .models import FileIndex, FileMeta, HarvestConfig
from .utils import console, glob_excluded, read_safe, sha1_of_bytes, tokenise_python


def _categorize_file(path: Path, text: str, num_classes: int, num_funcs: int, num_imports: int) -> str:
    """Categorize Python files based on filename patterns and content."""
    name = path.name.lower()
    stem = path.stem.lower()
    
    # Test files
    if 'test' in name or stem.startswith('test_') or stem.endswith('_test'):
        return "test"
    
    # Configuration files
    if name in ['setup.py', 'conftest.py', '__init__.py'] or 'config' in stem:
        return "config"
    
    # Script vs module detection
    if text:
        # Look for if __name__ == "__main__": pattern (script)
        if '__name__' in text and '__main__' in text:
            return "script"
        
        # Module with classes/functions
        if num_classes > 0 or num_funcs > 2:
            return "module"
        
        # Simple utility with few imports
        if num_imports <= 2 and num_funcs <= 2:
            return "utility"
    
    return "unknown"


def _calculate_quality_score(num_lines: int, num_classes: int, num_funcs: int, 
                           has_docstring: bool, complexity_score: float, 
                           num_imports: int, category: str) -> float:
    """Calculate a quality score for the file based on various metrics."""
    score = 0.0
    
    # Base score for having content
    if num_lines > 0:
        score += 1.0
    
    # Documentation bonus
    if has_docstring:
        score += 2.0
    
    # Structure bonus
    if num_classes > 0:
        score += 1.5
    if num_funcs > 0:
        score += 1.0
    
    # Complexity penalty (too simple or too complex is bad)
    if 1.0 <= complexity_score <= 10.0:
        score += 1.0
    elif complexity_score > 20.0:
        score -= 0.5  # Overly complex
    
    # Import balance (some imports good, too many bad)
    if 1 <= num_imports <= 10:
        score += 0.5
    elif num_imports > 20:
        score -= 0.5
    
    # Category bonus
    category_scores = {
        "module": 1.0,
        "script": 0.5,
        "test": 0.8,
        "config": 0.3,
        "utility": 0.6,
        "unknown": 0.0
    }
    score += category_scores.get(category, 0.0)
    
    # Size bonus for substantial files
    if num_lines >= 50:
        score += 0.5
    
    return max(0.0, score)


def _stat_file(path: Path, root: Path, cfg: HarvestConfig) -> FileMeta | None:
    try:
        blob = read_safe(path, cfg.max_file_bytes)
        sha1 = sha1_of_bytes(blob)
        text = ""
        try:
            text = blob.decode("utf-8", errors="ignore")
        except Exception:
            pass

        num_lines = text.count("\n") + 1 if text else 0
        num_classes = num_funcs = 0
        num_imports = 0
        complexity_score = 0.0
        has_docstring = False
        category = "unknown"
        tokens: list[str] = []
        
        if text:
            try:
                tree = ast.parse(text)
                # Analyze AST for enhanced metrics
                for n in ast.walk(tree):
                    if isinstance(n, ast.ClassDef):
                        num_classes += 1
                        # Add complexity for nested structures
                        complexity_score += 2.0
                    elif isinstance(n, ast.FunctionDef) or isinstance(n, ast.AsyncFunctionDef):
                        num_funcs += 1
                        complexity_score += 1.0
                        # Add complexity for nested functions
                        if any(isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) 
                               for child in ast.walk(n)):
                            complexity_score += 0.5
                    elif isinstance(n, (ast.Import, ast.ImportFrom)):
                        num_imports += 1
                    elif isinstance(n, (ast.If, ast.For, ast.While, ast.Try)):
                        complexity_score += 0.5
                
                # Check for module docstring
                if (tree.body and isinstance(tree.body[0], ast.Expr) and 
                    isinstance(tree.body[0].value, ast.Constant) and 
                    isinstance(tree.body[0].value.value, str)):
                    has_docstring = True
                
                # Categorize file based on patterns
                category = _categorize_file(path, text, num_classes, num_funcs, num_imports)
                
            except Exception:
                # Syntax errors? That’s fine — still index tokens
                pass
            tokens = tokenise_python(text)
        
        # Calculate quality score
        quality_score = _calculate_quality_score(
            num_lines, num_classes, num_funcs, has_docstring, 
            complexity_score, num_imports, category
        )

        st = path.stat()
        return FileMeta(
            path=path,
            relpath=path.relative_to(root),
            size=st.st_size,
            mtime=st.st_mtime,
            sha1=sha1,
            num_lines=num_lines,
            num_classes=num_classes,
            num_funcs=num_funcs,
            num_defs=num_classes + num_funcs,
            tokens=tokens,
            basename=path.name,
            complexity_score=complexity_score,
            has_docstring=has_docstring,
            num_imports=num_imports,
            category=category,
            quality_score=quality_score,
        )
    except Exception as e:
        console.print(f"[yellow]Skipping {path}: {e}")
        return None


def scan(roots: list[str], cfg: HarvestConfig) -> FileIndex:
    files: list[FileMeta] = []
    for r in roots:
        root = Path(r).expanduser().resolve()
        for dirpath, dirnames, filenames in os.walk(root, followlinks=cfg.follow_symlinks):
            # filter excluded directories at walk-time
            dp = Path(dirpath)
            rel = dp.relative_to(root)
            if rel != Path(".") and any(str(rel).startswith(p.rstrip("/**").rstrip("/*"))
                                        for p in cfg.exclude_globs if p.endswith("/**") or p.endswith("/*")):
                continue
            for fn in filenames:
                if not fn.endswith(".py"):
                    continue
                p = dp / fn
                relpath = p.relative_to(root)
                if glob_excluded(relpath, cfg.exclude_globs):
                    continue
                meta = _stat_file(p, root, cfg)
                if meta:
                    files.append(meta)
    return FileIndex(files=files)