"""Browser bridge: runs verify_report.py inside Pyodide and returns JSON.

Loaded by web/worker.js after verify_report.py has been written to the
in-memory filesystem. Calls the same functions the CLI uses, so the website
always matches `python3 scripts/verify_report.py paper/citations --json`.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import verify_report as vr


def _csv(value: str) -> set[str]:
    return {x.strip().upper() for x in value.split(",") if x.strip()}


def run_check(path: str, profile: str, readable_langs: str, ignore: str) -> str:
    target = Path(path)
    doc = vr.load_paper(target)
    langs = vr.parse_csv_set(readable_langs)
    findings, stats = vr.audit_paper(doc, langs, _csv(ignore), profile=profile)
    citations = vr.extract_citations_inventory(doc)
    return json.dumps(
        {
            "status": "FAIL" if any(f.severity == "BLOCK" for f in findings) else "PASS",
            "stats": stats,
            "findings": [asdict(f) for f in findings],
            "citations": citations,
        },
        ensure_ascii=False,
    )
