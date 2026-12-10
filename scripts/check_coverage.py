#!/usr/bin/env python3
"""Zero-dependency diff-coverage and rule-coverage gate for verify_report.py.

Uses only Python 3.9+ stdlib (`trace`, `ast`, `unittest`, `subprocess`) to catch:
  1. Unexecuted changed lines (dead code or untested last-minute edits) in `scripts/verify_report.py`.
  2. Defined rule IDs (`Finding(rule_id="R...")`) that are never triggered by any test.
  3. Regressions in overall function-statement coverage below `--min-total`.

Exit codes:
  0  PASS (all unit tests pass, 100% of changed executable statements hit, 100% of unique rule IDs hit, total >= floor)
  1  FAIL (untested diff statements, untested rule IDs, coverage below floor, or test failure)
  2  Runtime error
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
import re
import subprocess
import sys
import trace
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
VERIFY_PATH = (SCRIPTS_DIR / "verify_report.py").resolve()

COMPOUND_STMTS = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)


def collect_function_statements(source: str) -> tuple[list[tuple[int, int]], list[tuple[str, int, int]]]:
    """Return (simple_stmts, finding_rule_sites) inside function bodies, skipping docstrings."""
    tree = ast.parse(source)
    stmts: list[tuple[int, int]] = []
    rule_sites: list[tuple[str, int, int]] = []

    def walk_body(body: list[ast.stmt], in_func: bool) -> None:
        for idx, node in enumerate(body):
            if (
                idx == 0
                and isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk_body(node.body, in_func=True)
                continue
            if isinstance(node, ast.ClassDef):
                walk_body(node.body, in_func=False)
                continue
            if not in_func:
                continue
            if isinstance(node, COMPOUND_STMTS):
                for attr in ("body", "orelse", "finalbody"):
                    sub = getattr(node, attr, None)
                    if sub:
                        walk_body(sub, in_func=True)
                if isinstance(node, ast.Try):
                    for handler in node.handlers:
                        walk_body(handler.body, in_func=True)
            else:
                start = node.lineno
                end = getattr(node, "end_lineno", start) or start
                stmts.append((start, end))
                for subnode in ast.walk(node):
                    if (
                        isinstance(subnode, ast.Call)
                        and isinstance(subnode.func, ast.Name)
                        and subnode.func.id == "Finding"
                    ):
                        for kw in subnode.keywords:
                            if (
                                kw.arg == "rule_id"
                                and isinstance(kw.value, ast.Constant)
                                and isinstance(kw.value.value, str)
                            ):
                                rule_sites.append((kw.value.value, start, end))

    walk_body(tree.body, in_func=False)
    return stmts, rule_sites


def get_changed_lines(repo_root: Path, base_ref: str | None) -> tuple[str, set[int]]:
    """Return (diff_label, changed_line_numbers) for scripts/verify_report.py."""
    rel = "scripts/verify_report.py"

    def parse_diff(cmd: list[str]) -> tuple[bool, set[int]]:
        proc = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            return False, set()
        changed: set[int] = set()
        cur = 0
        for line in proc.stdout.splitlines():
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
            if m:
                cur = int(m.group(1))
                continue
            if line.startswith("+") and not line.startswith("+++"):
                changed.add(cur)
                cur += 1
        return True, changed

    if base_ref:
        ok, lines = parse_diff(["git", "diff", "-U0", base_ref, "--", rel])
        if ok:
            return f"{base_ref}..worktree", lines
        return f"{base_ref} (unavailable)", set()

    # Prefer uncommitted working-tree diff vs HEAD when present
    ok_wt, wt_lines = parse_diff(["git", "diff", "-U0", "HEAD", "--", rel])
    if ok_wt and wt_lines:
        return "working-tree vs HEAD", wt_lines

    # Otherwise check latest commit HEAD~1..HEAD (CI / post-commit)
    ok_prev, prev_lines = parse_diff(["git", "diff", "-U0", "HEAD~1..HEAD", "--", rel])
    if ok_prev:
        return "HEAD~1..HEAD", prev_lines

    return "no git history", set()


def run_traced_tests() -> tuple[unittest.TestResult, set[int]]:
    sys.path.insert(0, str(SCRIPTS_DIR))
    import test_verify_report as tvr  # type: ignore
    import verify_report as vr  # type: ignore

    orig_run_cli = tvr.run_cli

    def inproc_run_cli(*args: str) -> tuple[int, str, str]:
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            try:
                code = vr.main(list(args))
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 2
        return int(code), out_buf.getvalue(), err_buf.getvalue()

    tvr.run_cli = inproc_run_cli
    try:
        tracer = trace.Trace(count=True, trace=False)
        suite = unittest.defaultTestLoader.loadTestsFromModule(tvr)
        runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
        result = tracer.runfunc(runner.run, suite)
    finally:
        tvr.run_cli = orig_run_cli

    counts = tracer.results().counts
    hit_lines = {
        ln
        for (fn, ln), count in counts.items()
        if count > 0 and Path(fn).resolve() == VERIFY_PATH
    }
    return result, hit_lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-dependency diff-coverage & rule-coverage gate for scripts/verify_report.py."
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Git base ref to diff against HEAD (auto-detects working tree or HEAD~1 when omitted).",
    )
    parser.add_argument(
        "--min-total",
        type=float,
        default=80.0,
        help="Minimum overall function-statement coverage percentage (default: 80.0).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    result, hit_lines = run_traced_tests()
    if not result.wasSuccessful():
        print(
            f"FAIL: unit tests failed during coverage run (errors={len(result.errors)}, failures={len(result.failures)})",
            file=sys.stderr,
        )
        for test, tb in result.failures + result.errors:
            print(f"--- {test} ---\n{tb}", file=sys.stderr)
        return 1

    src_text = VERIFY_PATH.read_text(encoding="utf-8")
    src_lines = src_text.splitlines()
    stmts, rule_sites = collect_function_statements(src_text)

    stmt_hits = [(s, e, any(ln in hit_lines for ln in range(s, e + 1))) for s, e in stmts]
    total_stmts = len(stmt_hits)
    covered_stmts = sum(1 for _, _, h in stmt_hits if h)
    total_pct = (covered_stmts / total_stmts * 100.0) if total_stmts else 100.0

    # Unique Finding rule_ids coverage
    by_rule: dict[str, list[bool]] = {}
    for rid, s, e in rule_sites:
        by_rule.setdefault(rid, []).append(any(ln in hit_lines for ln in range(s, e + 1)))
    uncovered_rules = sorted(rid for rid, flags in by_rule.items() if not any(flags))

    # Diff-coverage check on changed executable statements inside functions
    diff_label, changed_lines = get_changed_lines(REPO_ROOT, args.base)
    diff_stmts = [
        (s, e, h)
        for s, e, h in stmt_hits
        if any(ln in changed_lines for ln in range(s, e + 1))
    ]
    missed_diff = [
        {
            "line": s,
            "end_line": e,
            "code": src_lines[s - 1].strip() if 1 <= s <= len(src_lines) else "",
        }
        for s, e, h in diff_stmts
        if not h
    ]

    passed = (
        total_pct >= args.min_total
        and not uncovered_rules
        and not missed_diff
    )

    payload = {
        "status": "PASS" if passed else "FAIL",
        "tests_run": result.testsRun,
        "total_statements": total_stmts,
        "covered_statements": covered_stmts,
        "total_coverage_pct": round(total_pct, 1),
        "min_total_pct": args.min_total,
        "unique_rules": len(by_rule),
        "uncovered_rules": uncovered_rules,
        "diff_scope": diff_label,
        "diff_statements": len(diff_stmts),
        "missed_diff_statements": missed_diff,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if passed else 1

    print(f"=== Coverage & Rule Gate ({payload['status']}) ===")
    print(f"Tests      : {result.testsRun} OK (in-process traced)")
    print(f"Statements : {covered_stmts}/{total_stmts} ({total_pct:.1f}%, floor {args.min_total:.1f}%)")
    print(
        f"Rule IDs   : {len(by_rule) - len(uncovered_rules)}/{len(by_rule)} unique Finding rules hit"
        + (f" | UNCOVERED: {uncovered_rules}" if uncovered_rules else "")
    )
    print(
        f"Diff Gate  : {len(diff_stmts) - len(missed_diff)}/{len(diff_stmts)} changed executable statements hit ({diff_label})"
    )
    if missed_diff:
        print("--- Uncovered Changed Statements (must add test or remove dead code) ---")
        for item in missed_diff:
            span = f"L{item['line']}" if item["line"] == item["end_line"] else f"L{item['line']}-{item['end_line']}"
            print(f"  {span}: {item['code']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
