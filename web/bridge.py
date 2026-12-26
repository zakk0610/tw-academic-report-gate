"""Browser bridge: runs verify_report.py inside Pyodide and returns JSON.

Loaded by web/worker.js after verify_report.py has been written to the
in-memory filesystem. Calls the same functions the CLI uses, so the website
always matches `python3 scripts/verify_report.py paper/citations/slides/drill --json`.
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


def run_slides(slides_path: str, minutes: int, paper_path: str = "", ignore: str = "") -> str:
    mins = max(1, int(minutes))
    slides = vr.load_slides(Path(slides_path))
    paper_doc = vr.load_paper(Path(paper_path)) if paper_path else None
    paper_paras = paper_doc.paragraphs if paper_doc else None
    findings, stats = vr.audit_slides(slides, mins, paper_paras, _csv(ignore))
    return json.dumps(
        {
            "status": "FAIL" if any(f.severity == "BLOCK" for f in findings) else "PASS",
            "stats": stats,
            "findings": [asdict(f) for f in findings],
            "slides_outline": [
                {
                    "index": s.index,
                    "title": s.title,
                    "role": s.role,
                    "char_count": s.char_count,
                    "notes_spoken_units": s.notes_spoken_units,
                }
                for s in slides
            ],
        },
        ensure_ascii=False,
    )


def run_drill(paper_path: str = "", slides_path: str = "", minutes: int = 20) -> str:
    mins = max(1, int(minutes))
    paper_doc = vr.load_paper(Path(paper_path)) if paper_path else None
    slides = vr.load_slides(Path(slides_path)) if slides_path else None
    if paper_doc is None and slides is None:
        raise ValueError("請至少提供報告或簡報其中一份檔案。")
    plan = vr.extract_drill_targets(paper_doc, slides, mins)
    return json.dumps(
        {
            "target_minutes": mins,
            "plan": plan,
        },
        ensure_ascii=False,
    )
