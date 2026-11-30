#!/usr/bin/env python3
"""
Interactive CLI tool to detect duplicate definitions (methods, functions, classes)
and structurally identical code blocks across Python files in a project.

Usage examples:
    python cli/check_duplicates.py ui
    python cli/check_duplicates.py . --min-lines 6 --cross-file
    python cli/check_duplicates.py ui --no-interactive
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CodeLocation:
    """Represents a specific AST node range inside a Python file."""
    path: Path
    qualname: str
    start_line: int
    end_line: int


@dataclass
class DuplicateIssue:
    """Represents a detected duplicate definition or similar code block."""
    kind: str  # 'DUPLICATE DEF' | 'DUPLICATE METHOD' | 'SIMILAR BODY'
    locations: list[CodeLocation]

    def format_summary(self) -> str:
        locs = ', '.join(
            f'{loc.path}:L{loc.start_line}-L{loc.end_line} ({loc.qualname})'
            for loc in self.locations
        )
        return f'[{self.kind}] {locs}'


class _AstNormalizer(ast.NodeTransformer):
    """Anonymizes local variable and argument names to detect structural clones."""

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id='_var', ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg='_arg', annotation=None), node)


def _body_hash(nodes: list[ast.stmt]) -> str:
    """Compute a normalized SHA-256 hash of a statement list (ignoring docstrings)."""
    clean = list(nodes)
    if (
        clean
        and isinstance(clean[0], ast.Expr)
        and isinstance(clean[0].value, ast.Constant)
        and isinstance(clean[0].value.value, str)
    ):
        clean = clean[1:]

    normalized = [_AstNormalizer().visit(ast.fix_missing_locations(n)) for n in clean]
    dumped = ';'.join(ast.dump(n, annotate_fields=False) for n in normalized)
    return hashlib.sha256(dumped.encode('utf-8')).hexdigest()


def _line_span(node: ast.AST) -> tuple[int, int]:
    """Return (start_line, end_line) inclusive for an AST node."""
    start = getattr(node, 'lineno', 0)
    end = getattr(node, 'end_lineno', start)
    return start, max(start, end)


def scan_file(
    path: Path,
    min_lines: int,
    body_index: dict[str, list[CodeLocation]],
    issues: list[DuplicateIssue],
) -> None:
    """Parse a single Python file and record duplicate definitions and body hashes."""
    try:
        source = path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(path))
    except (SyntaxError, UnicodeDecodeError) as exc:
        print(f'[PARSE ERROR] {path}: {exc}', file=sys.stderr)
        return

    # 1. Check duplicate top-level functions and classes
    seen_module_defs: dict[str, CodeLocation] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start, end = _line_span(node)
            loc = CodeLocation(path=path, qualname=node.name, start_line=start, end_line=end)
            if node.name in seen_module_defs:
                issues.append(DuplicateIssue('DUPLICATE DEF', [seen_module_defs[node.name], loc]))
            else:
                seen_module_defs[node.name] = loc

        # 2. Check duplicate methods inside each class
        if isinstance(node, ast.ClassDef):
            seen_methods: dict[str, CodeLocation] = {}
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Skip @property / @prop.setter pairs
                    is_setter = any(
                        isinstance(d, ast.Attribute) and d.attr == 'setter'
                        for d in item.decorator_list
                    )
                    if is_setter:
                        continue

                    m_start, m_end = _line_span(item)
                    qual = f'{node.name}.{item.name}'
                    m_loc = CodeLocation(path=path, qualname=qual, start_line=m_start, end_line=m_end)

                    if item.name in seen_methods:
                        issues.append(DuplicateIssue('DUPLICATE METHOD', [seen_methods[item.name], m_loc]))
                    else:
                        seen_methods[item.name] = m_loc

                    if (m_end - m_start + 1) >= min_lines:
                        body_index[_body_hash(item.body)].append(m_loc)

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if (end - start + 1) >= min_lines:
                body_index[_body_hash(node.body)].append(loc)


def iter_py_files(root: Path, ignore_dirs: set[str]):
    """Yield all .py files under root while skipping ignored directories."""
    if root.is_file() and root.suffix == '.py':
        yield root
        return
    for p in sorted(root.rglob('*.py')):
        if any(part in ignore_dirs for part in p.parts):
            continue
        yield p


def print_snippet(loc: CodeLocation, context: int = 1) -> None:
    """Print source lines with line numbers for a given CodeLocation."""
    lines = loc.path.read_text(encoding='utf-8').splitlines()
    from_idx = max(0, loc.start_line - 1 - context)
    to_idx = min(len(lines), loc.end_line + context)
    print(f'\n--- {loc.path} : lines {loc.start_line}..{loc.end_line} ({loc.qualname}) ---')
    for idx in range(from_idx, to_idx):
        marker = '>' if (loc.start_line - 1) <= idx <= (loc.end_line - 1) else ' '
        print(f'{marker} {idx + 1:4d} | {lines[idx]}')


def remove_location_lines(loc: CodeLocation) -> bool:
    """Remove lines [start_line..end_line] from the file after user confirmation."""
    lines = loc.path.read_text(encoding='utf-8').splitlines(keepends=True)
    del lines[loc.start_line - 1 : loc.end_line]
    loc.path.write_text(''.join(lines), encoding='utf-8')
    return True


def run_interactive(issues: list[DuplicateIssue]) -> None:
    """Interactive terminal loop to inspect line snippets or remove duplicate blocks."""
    while issues:
        print('\n=== Duplicate Issues ===')
        for idx, issue in enumerate(issues, start=1):
            print(f'  {idx}. {issue.format_summary()}')
        print('  0. Exit')

        choice = input('\nSelect issue number to inspect (0 to quit): ').strip()
        if choice in ('0', 'q', 'quit', 'exit', ''):
            break
        if not choice.isdigit() or not (1 <= int(choice) <= len(issues)):
            print('Invalid selection.')
            continue

        issue_idx = int(choice) - 1
        issue = issues[issue_idx]

        for loc in issue.locations:
            print_snippet(loc)

        print('\nActions:')
        for i, loc in enumerate(issue.locations, start=1):
            print(f'  d{i} - Delete occurrence #{i} ({loc.path}:L{loc.start_line}-L{loc.end_line})')
        print('  s  - Skip / back to list')

        action = input('Action: ').strip().lower()
        if action.startswith('d') and action[1:].isdigit():
            occ_idx = int(action[1:]) - 1
            if 0 <= occ_idx < len(issue.locations):
                target = issue.locations[occ_idx]
                confirm = input(
                    f'Confirm deleting lines {target.start_line}-{target.end_line} '
                    f'in {target.path}? [y/N]: '
                ).strip().lower()
                if confirm == 'y':
                    remove_location_lines(target)
                    print(f'Removed lines {target.start_line}-{target.end_line} from {target.path}.')
                    issues.pop(issue_idx)
                    print('Note: line numbers in the modified file shifted; re-run scan for fresh offsets.')


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Interactive scanner for duplicate Python definitions and code clones.'
    )
    parser.add_argument(
        'target',
        nargs='?',
        default='.',
        help='Directory or .py file to scan (default: current directory)',
    )
    parser.add_argument(
        '--min-lines',
        type=int,
        default=6,
        help='Minimum line count for structural body comparison (default: 6)',
    )
    parser.add_argument(
        '--cross-file',
        action='store_true',
        help='Report structurally identical functions/methods across different files',
    )
    parser.add_argument(
        '--no-interactive',
        action='store_true',
        help='Print report and exit without interactive prompts',
    )
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f'Path not found: {target}', file=sys.stderr)
        return 2

    ignore_dirs = {'.git', '.venv', 'venv', '__pycache__', '.mypy_cache', '.pytest_cache', 'build', 'dist'}
    body_index: dict[str, list[CodeLocation]] = defaultdict(list)
    issues: list[DuplicateIssue] = []

    files = list(iter_py_files(target, ignore_dirs))
    for py_file in files:
        scan_file(py_file, args.min_lines, body_index, issues)

    for entries in body_index.values():
        if len(entries) < 2:
            continue
        files_involved = {e.path for e in entries}
        if not args.cross_file and len(files_involved) > 1:
            continue
        issues.append(DuplicateIssue('SIMILAR BODY', entries))

    print(f'Scanned files: {len(files)}')
    if not issues:
        print('No duplicates found.')
        return 0

    print(f'Issues found: {len(issues)}\n')
    for idx, issue in enumerate(issues, start=1):
        print(f'{idx}. {issue.format_summary()}')

    if not args.no_interactive and sys.stdin.isatty():
        run_interactive(issues)

    return 1


if __name__ == '__main__':
    raise SystemExit(main())
