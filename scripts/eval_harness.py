#!/usr/bin/env python3
"""Zero-dependency validation, corpus deduplication, and anchor-preservation harness.

Supports anti-overfitting validation for tw-academic-report-gate using only Python 3.9+ stdlib:
  normalize-url   Canonicalize a URL (strip tracking params/fragments) for dedup.
  check-manifest  Validate eval/corpus_manifest.csv schema, duplicates, and dev/holdout leakage.
  register        Register a new public validation source after URL & content-hash dedup.
  benchmark       Run verify_report.py across local files and emit aggregate-only rule stats.
  anchor-diff     Verify statutes, authorities, and URLs are preserved across a rewrite.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Sequence
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
DEFAULT_MANIFEST = REPO_ROOT / "eval" / "corpus_manifest.csv"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import verify_report as vr  # noqa: E402

MANIFEST_COLUMNS: tuple[str, ...] = (
    "doc_id",
    "split",
    "profile",
    "domain",
    "source_type",
    "year_bucket",
    "url_norm",
    "content_sha256",
    "added_date",
    "notes",
)
VALID_SPLITS = {"dev", "holdout"}
VALID_PROFILES = {"law", "social"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TRACKING_PARAM_EXACT = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "spm",
    "si",
    "feature",
    "ref",
}
SUPPORTED_DOC_SUFFIXES = (".pdf", ".docx", ".md", ".markdown", ".txt")


def normalize_url(raw: str) -> str:
    """Return a canonical URL string with tracking parameters and fragments removed."""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError(f"無效的 HTTP/HTTPS 網址：{raw}")

    host = parts.hostname.lower()
    port = parts.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443) or port is None:
        netloc = host
    else:
        netloc = f"{host}:{port}"

    path = re.sub(r"/{2,}", "/", parts.path or "")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    kept_params: list[tuple[str, str]] = []
    for k, v in parse_qsl(parts.query, keep_blank_values=False):
        kl = k.lower()
        if kl.startswith("utm_") or kl in TRACKING_PARAM_EXACT:
            continue
        kept_params.append((k, v))
    kept_params.sort(key=lambda item: (item[0].lower(), item[1]))
    query = urlencode(kept_params, doseq=True)

    return urlunsplit((scheme, netloc, path, query, ""))


def compute_content_sha256(path: Path) -> str:
    """Hash whitespace-stripped extracted text so identical papers at different URLs match."""
    suffix = path.suffix.lower()
    if suffix == ".pptx":
        slides = vr.load_slides(path)
        pieces = [f"{s.title}\n{s.body_text}\n{s.notes}" for s in slides]
        combined = "\n".join(pieces)
    else:
        doc = vr.load_paper(path)
        pieces = [doc.doc_title] + [p.text for p in doc.paragraphs] + list(doc.footnotes)
        combined = "\n".join(pieces)
    compact = re.sub(r"\s+", "", combined)
    if not compact:
        raise ValueError(f"檔案未抽出可供雜湊之正文內容：{path}")
    return hashlib.sha256(compact.encode("utf-8")).hexdigest()


def load_manifest_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        raise FileNotFoundError(f"找不到語料清單：{path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = [{k: (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    return fieldnames, rows


def check_manifest(
    manifest_path: Path,
    also_check: Sequence[Path] = (),
) -> dict[str, object]:
    issues: list[str] = []
    fieldnames, rows = load_manifest_rows(manifest_path)

    missing_cols = [c for c in MANIFEST_COLUMNS if c not in fieldnames]
    if missing_cols:
        issues.append(f"缺少必要欄位：{', '.join(missing_cols)}")

    seen_ids: dict[str, int] = {}
    seen_urls: dict[str, tuple[int, str, str]] = {}
    seen_hashes: dict[str, tuple[int, str, str]] = {}

    for row_num, row in enumerate(rows, start=2):
        doc_id = row.get("doc_id", "")
        split = row.get("split", "")
        profile = row.get("profile", "")
        url_norm = row.get("url_norm", "")
        sha = row.get("content_sha256", "").lower()
        added = row.get("added_date", "")

        if not doc_id:
            issues.append(f"第 {row_num} 列缺少 doc_id")
        elif doc_id in seen_ids:
            issues.append(f"第 {row_num} 列 doc_id 重複：{doc_id}（前見於第 {seen_ids[doc_id]} 列）")
        else:
            seen_ids[doc_id] = row_num

        if split not in VALID_SPLITS:
            issues.append(f"第 {row_num} 列（{doc_id}）split 無效：{split!r}（僅允許 dev / holdout）")
        if profile not in VALID_PROFILES:
            issues.append(f"第 {row_num} 列（{doc_id}）profile 無效：{profile!r}（僅允許 law / social）")
        if added and not DATE_RE.match(added):
            issues.append(f"第 {row_num} 列（{doc_id}）added_date 格式須為 YYYY-MM-DD：{added!r}")
        if sha and not SHA256_RE.match(sha):
            issues.append(f"第 {row_num} 列（{doc_id}）content_sha256 格式無效（須為 64 碼小寫 hex）")

        if not url_norm:
            issues.append(f"第 {row_num} 列（{doc_id}）缺少 url_norm")
        else:
            try:
                canonical = normalize_url(url_norm)
            except ValueError as exc:
                issues.append(f"第 {row_num} 列（{doc_id}）{exc}")
                canonical = ""
            if canonical and canonical != url_norm:
                issues.append(
                    f"第 {row_num} 列（{doc_id}）url_norm 未正規化（建議改為 {canonical}）"
                )
            key_url = canonical or url_norm
            if key_url in seen_urls:
                prev_line, prev_id, prev_split = seen_urls[key_url]
                leak = "【跨 split 資料洩漏】" if prev_split != split else ""
                issues.append(
                    f"第 {row_num} 列（{doc_id}）網址與第 {prev_line} 列（{prev_id}）重複{leak}"
                )
            else:
                seen_urls[key_url] = (row_num, doc_id, split)

        if sha and SHA256_RE.match(sha):
            if sha in seen_hashes:
                prev_line, prev_id, prev_split = seen_hashes[sha]
                leak = "【跨 split 資料洩漏】" if prev_split != split else ""
                issues.append(
                    f"第 {row_num} 列（{doc_id}）內容指紋與第 {prev_line} 列（{prev_id}）重複{leak}"
                )
            else:
                seen_hashes[sha] = (row_num, doc_id, split)

    # Check overlap against optional external/private manifests without echoing private URLs
    for ext_path in also_check:
        if not ext_path.is_file():
            issues.append(f"比對清單不存在：{ext_path}")
            continue
        _, ext_rows = load_manifest_rows(ext_path)
        ext_urls: set[str] = set()
        ext_hashes: set[str] = set()
        for erow in ext_rows:
            eu = erow.get("url_norm", "") or erow.get("url", "")
            if eu:
                try:
                    ext_urls.add(normalize_url(eu))
                except ValueError:
                    ext_urls.add(eu)
            eh = erow.get("content_sha256", "").lower()
            if eh:
                ext_hashes.add(eh)
        for row_num, row in enumerate(rows, start=2):
            doc_id = row.get("doc_id", "")
            u = row.get("url_norm", "")
            h = row.get("content_sha256", "").lower()
            if u and u in ext_urls:
                issues.append(f"第 {row_num} 列（{doc_id}）網址與外部清單 {ext_path.name} 重疊")
            if h and h in ext_hashes:
                issues.append(f"第 {row_num} 列（{doc_id}）內容指紋與外部清單 {ext_path.name} 重疊")

    split_counts = {s: sum(1 for r in rows if r.get("split") == s) for s in sorted(VALID_SPLITS)}
    profile_counts = {p: sum(1 for r in rows if r.get("profile") == p) for p in sorted(VALID_PROFILES)}
    return {
        "status": "FAIL" if issues else "PASS",
        "manifest": str(manifest_path),
        "total_rows": len(rows),
        "split_counts": split_counts,
        "profile_counts": profile_counts,
        "issues": issues,
    }


def register_entry(
    manifest_path: Path,
    doc_id: str,
    split: str,
    profile: str,
    domain: str,
    source_type: str,
    year_bucket: str,
    url: str,
    file_path: Path | None = None,
    content_sha256: str = "",
    added_date: str = "",
    notes: str = "",
    also_check: Sequence[Path] = (),
) -> tuple[bool, dict[str, object]]:
    if split not in VALID_SPLITS:
        raise ValueError(f"split 必須為 dev 或 holdout，收到：{split}")
    if profile not in VALID_PROFILES:
        raise ValueError(f"profile 必須為 law 或 social，收到：{profile}")
    if not doc_id.strip():
        raise ValueError("doc_id 不可為空")

    url_norm = normalize_url(url)
    sha = content_sha256.strip().lower()
    if file_path is not None:
        if not file_path.is_file():
            raise FileNotFoundError(f"找不到要計算指紋的檔案：{file_path}")
        sha = compute_content_sha256(file_path)
    if sha and not SHA256_RE.match(sha):
        raise ValueError("content_sha256 須為 64 碼小寫十六進位字串")

    adate = added_date.strip() or date.today().isoformat()
    if not DATE_RE.match(adate):
        raise ValueError(f"added_date 格式須為 YYYY-MM-DD：{adate}")

    if not manifest_path.is_file():
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=MANIFEST_COLUMNS)
            writer.writeheader()

    _, existing_rows = load_manifest_rows(manifest_path)
    conflicts: list[str] = []
    for idx, row in enumerate(existing_rows, start=2):
        if row.get("doc_id") == doc_id:
            conflicts.append(f"doc_id 已存在於第 {idx} 列：{doc_id}")
        if row.get("url_norm") == url_norm:
            conflicts.append(f"正規化網址已存在於第 {idx} 列（{row.get('doc_id')}，split={row.get('split')}）")
        if sha and row.get("content_sha256", "").lower() == sha:
            conflicts.append(f"內容指紋已存在於第 {idx} 列（{row.get('doc_id')}，split={row.get('split')}）")

    for ext_path in also_check:
        if not ext_path.is_file():
            raise FileNotFoundError(f"比對清單不存在：{ext_path}")
        _, ext_rows = load_manifest_rows(ext_path)
        for erow in ext_rows:
            eu = erow.get("url_norm", "") or erow.get("url", "")
            if eu:
                try:
                    eu_norm = normalize_url(eu)
                except ValueError:
                    eu_norm = eu
                if eu_norm == url_norm:
                    conflicts.append(f"網址已出現於外部清單 {ext_path.name}（避免重複使用）")
                    break
            eh = erow.get("content_sha256", "").lower()
            if sha and eh == sha:
                conflicts.append(f"內容指紋已出現於外部清單 {ext_path.name}（避免重複使用）")
                break

    entry = {
        "doc_id": doc_id.strip(),
        "split": split,
        "profile": profile,
        "domain": domain.strip(),
        "source_type": source_type.strip(),
        "year_bucket": year_bucket.strip(),
        "url_norm": url_norm,
        "content_sha256": sha,
        "added_date": adate,
        "notes": notes.strip(),
    }

    if conflicts:
        return False, {"status": "REJECTED", "entry": entry, "conflicts": conflicts}

    with manifest_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MANIFEST_COLUMNS)
        writer.writerow(entry)
    return True, {"status": "REGISTERED", "entry": entry, "conflicts": []}


def _find_doc_file(files_dir: Path, doc_id: str) -> Path | None:
    for suf in SUPPORTED_DOC_SUFFIXES:
        cand = files_dir / f"{doc_id}{suf}"
        if cand.is_file():
            return cand
    return None


def run_benchmark(
    manifest_path: Path,
    files_dir: Path,
    split_filter: str = "all",
    readable_langs: set[str] | None = None,
) -> dict[str, object]:
    """Run aggregate-only rule trigger benchmark over local files listed in a manifest."""
    langs = readable_langs if readable_langs is not None else {"zh", "en"}
    _, rows = load_manifest_rows(manifest_path)
    selected = [r for r in rows if split_filter == "all" or r.get("split") == split_filter]

    found_files = 0
    missing_files = 0
    parsed_ok = 0
    parse_errors = 0
    zero_block = 0

    by_profile: dict[str, dict[str, int]] = {}
    rule_block_docs: dict[str, int] = {}
    rule_warn_docs: dict[str, int] = {}

    for row in selected:
        doc_id = row.get("doc_id", "")
        profile = row.get("profile", "law") if row.get("profile") in VALID_PROFILES else "law"
        fpath = _find_doc_file(files_dir, doc_id)
        if fpath is None:
            missing_files += 1
            continue
        found_files += 1
        try:
            doc = vr.load_paper(fpath)
            findings, _ = vr.audit_paper(doc, langs, set(), profile=profile)
        except Exception:
            parse_errors += 1
            continue

        parsed_ok += 1
        pstat = by_profile.setdefault(profile, {"parsed_ok": 0, "zero_block": 0})
        pstat["parsed_ok"] += 1

        block_rules = {f.rule_id for f in findings if f.severity == "BLOCK"}
        warn_rules = {f.rule_id for f in findings if f.severity == "WARN"}
        if not block_rules:
            zero_block += 1
            pstat["zero_block"] += 1
        for rid in block_rules:
            rule_block_docs[rid] = rule_block_docs.get(rid, 0) + 1
        for rid in warn_rules:
            rule_warn_docs[rid] = rule_warn_docs.get(rid, 0) + 1

    all_rules = sorted(
        set(rule_block_docs) | set(rule_warn_docs),
        key=lambda r: (-rule_block_docs.get(r, 0), -rule_warn_docs.get(r, 0), r),
    )
    rule_summary = [
        {
            "rule_id": rid,
            "block_docs": rule_block_docs.get(rid, 0),
            "block_rate_pct": round(rule_block_docs.get(rid, 0) / parsed_ok * 100.0, 1) if parsed_ok else 0.0,
            "warn_docs": rule_warn_docs.get(rid, 0),
            "warn_rate_pct": round(rule_warn_docs.get(rid, 0) / parsed_ok * 100.0, 1) if parsed_ok else 0.0,
        }
        for rid in all_rules
    ]

    profile_summary = {
        prof: {
            "parsed_ok": st["parsed_ok"],
            "zero_block": st["zero_block"],
            "zero_block_rate_pct": round(st["zero_block"] / st["parsed_ok"] * 100.0, 1) if st["parsed_ok"] else 0.0,
        }
        for prof, st in sorted(by_profile.items())
    }

    return {
        "mode": "benchmark",
        "manifest": str(manifest_path),
        "split": split_filter,
        "selected_rows": len(selected),
        "found_files": found_files,
        "missing_files": missing_files,
        "parsed_ok": parsed_ok,
        "parse_errors": parse_errors,
        "zero_block_docs": zero_block,
        "zero_block_rate_pct": round(zero_block / parsed_ok * 100.0, 1) if parsed_ok else 0.0,
        "by_profile": profile_summary,
        "rule_triggers": rule_summary,
    }


def run_anchor_diff(before_path: Path, after_path: Path) -> dict[str, object]:
    """Compare extracted statutes, authorities, and URLs before vs. after a rewrite."""
    if not before_path.is_file():
        raise FileNotFoundError(f"找不到改寫前檔案：{before_path}")
    if not after_path.is_file():
        raise FileNotFoundError(f"找不到改寫後檔案：{after_path}")

    inv_before = vr.extract_citations_inventory(vr.load_paper(before_path))
    inv_after = vr.extract_citations_inventory(vr.load_paper(after_path))

    def _keys(inv: dict[str, object], section: str, field: str) -> set[str]:
        items = inv.get(section, [])
        assert isinstance(items, list)
        return {str(item[field]) for item in items if isinstance(item, dict) and field in item}

    categories = (
        ("statutes", "statute"),
        ("authorities", "authority"),
        ("urls", "url"),
    )
    dropped: dict[str, list[str]] = {}
    added: dict[str, list[str]] = {}
    preserved_counts: dict[str, int] = {}

    for sec, fld in categories:
        b_set = _keys(inv_before, sec, fld)
        a_set = _keys(inv_after, sec, fld)
        dropped[sec] = sorted(b_set - a_set)
        added[sec] = sorted(a_set - b_set)
        preserved_counts[sec] = len(b_set & a_set)

    total_dropped = sum(len(v) for v in dropped.values())
    return {
        "mode": "anchor-diff",
        "before": str(before_path),
        "after": str(after_path),
        "status": "FAIL" if total_dropped else "PASS",
        "total_dropped": total_dropped,
        "preserved_counts": preserved_counts,
        "dropped": dropped,
        "added": added,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validation, corpus deduplication, and anchor-preservation harness for tw-academic-report-gate."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_norm = sub.add_parser("normalize-url", help="Canonicalize a URL for deduplication")
    p_norm.add_argument("url", help="Raw HTTP/HTTPS URL")

    p_chk = sub.add_parser("check-manifest", help="Check manifest schema, duplicates, and dev/holdout leakage")
    p_chk.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to corpus manifest CSV")
    p_chk.add_argument(
        "--also-check",
        type=Path,
        action="append",
        default=[],
        help="Optional additional manifest CSV (e.g. private case-study list) to guard against overlap",
    )
    p_chk.add_argument("--json", action="store_true", help="Emit JSON output")

    p_reg = sub.add_parser("register", help="Register a public validation document with URL & content-hash dedup")
    p_reg.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to corpus manifest CSV")
    p_reg.add_argument("--doc-id", required=True, help="Unique document ID (e.g. law-pub-001)")
    p_reg.add_argument("--split", choices=("dev", "holdout"), required=True, help="Validation split")
    p_reg.add_argument("--profile", choices=("law", "social"), required=True, help="Discipline profile")
    p_reg.add_argument("--domain", required=True, help="Sub-discipline (e.g. constitutional, sociology)")
    p_reg.add_argument("--source-type", required=True, help="Source type (e.g. journal, gov_report, thesis_public)")
    p_reg.add_argument("--year-bucket", required=True, help="Year bucket (e.g. pre-2022, 2025-2026)")
    p_reg.add_argument("--url", required=True, help="Public source URL")
    p_reg.add_argument("--file", type=Path, default=None, help="Optional local file to hash extracted text")
    p_reg.add_argument("--sha256", default="", help="Optional precomputed 64-hex content SHA-256")
    p_reg.add_argument("--added-date", default="", help="YYYY-MM-DD (defaults to today)")
    p_reg.add_argument("--notes", default="", help="Short non-PII note")
    p_reg.add_argument(
        "--also-check",
        type=Path,
        action="append",
        default=[],
        help="Optional external manifest CSV to guard against overlap",
    )
    p_reg.add_argument("--json", action="store_true", help="Emit JSON output")

    p_bm = sub.add_parser("benchmark", help="Run aggregate-only rule trigger statistics over local corpus files")
    p_bm.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Path to corpus manifest CSV")
    p_bm.add_argument("--files-dir", type=Path, required=True, help="Directory holding <doc_id>.<ext> files")
    p_bm.add_argument("--split", choices=("dev", "holdout", "all"), default="holdout", help="Split to evaluate")
    p_bm.add_argument("--readable-langs", default="zh,en", help="Comma-separated readable languages (default: zh,en)")
    p_bm.add_argument("--json", action="store_true", help="Emit JSON output")

    p_ad = sub.add_parser("anchor-diff", help="Check that statutes, authorities, and URLs survive a rewrite")
    p_ad.add_argument("before", type=Path, help="Report before rewrite")
    p_ad.add_argument("after", type=Path, help="Report after rewrite")
    p_ad.add_argument("--json", action="store_true", help="Emit JSON output")

    args = parser.parse_args(argv)

    try:
        if args.command == "normalize-url":
            print(normalize_url(args.url))
            return 0

        if args.command == "check-manifest":
            res = check_manifest(args.manifest, args.also_check)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"=== Corpus Manifest Check ({res['status']}) ===")
                print(
                    f"Rows   : {res['total_rows']} "
                    f"(dev {res['split_counts']['dev']} / holdout {res['split_counts']['holdout']}) | "
                    f"law {res['profile_counts']['law']} / social {res['profile_counts']['social']}"
                )
                for idx, msg in enumerate(res["issues"], start=1):
                    print(f"  {idx}. {msg}")
            return 0 if res["status"] == "PASS" else 1

        if args.command == "register":
            ok, res = register_entry(
                manifest_path=args.manifest,
                doc_id=args.doc_id,
                split=args.split,
                profile=args.profile,
                domain=args.domain,
                source_type=args.source_type,
                year_bucket=args.year_bucket,
                url=args.url,
                file_path=args.file,
                content_sha256=args.sha256,
                added_date=args.added_date,
                notes=args.notes,
                also_check=args.also_check,
            )
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            elif ok:
                ent = res["entry"]
                print(f"REGISTERED: {ent['doc_id']} ({ent['split']}/{ent['profile']}) -> {ent['url_norm']}")
            else:
                print(f"REJECTED: {args.doc_id}", file=sys.stderr)
                for c in res["conflicts"]:
                    print(f"  - {c}", file=sys.stderr)
            return 0 if ok else 1

        if args.command == "benchmark":
            langs = vr.parse_csv_set(args.readable_langs)
            res = run_benchmark(args.manifest, args.files_dir, args.split, langs)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"=== Aggregate Benchmark (split={res['split']}) ===")
                print(
                    f"Docs   : {res['parsed_ok']}/{res['selected_rows']} parsed "
                    f"(missing={res['missing_files']}, errors={res['parse_errors']}) | "
                    f"0-BLOCK PASS: {res['zero_block_docs']}/{res['parsed_ok']} ({res['zero_block_rate_pct']}%)"
                )
                for rt in res["rule_triggers"]:
                    print(
                        f"  {rt['rule_id']:4s}  BLOCK {rt['block_docs']:3d} ({rt['block_rate_pct']:5.1f}%) | "
                        f"WARN {rt['warn_docs']:3d} ({rt['warn_rate_pct']:5.1f}%)"
                    )
            return 0

        if args.command == "anchor-diff":
            res = run_anchor_diff(args.before, args.after)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"=== Anchor Preservation Diff ({res['status']}) ===")
                pc = res["preserved_counts"]
                print(
                    f"Preserved : 法條 {pc['statutes']} | 裁判／法源 {pc['authorities']} | 網址 {pc['urls']} | "
                    f"遺失合計 {res['total_dropped']}"
                )
                for label, key in (("遺失法條", "statutes"), ("遺失裁判／法源", "authorities"), ("遺失網址", "urls")):
                    items = res["dropped"][key]
                    if items:
                        print(f"  {label}: {', '.join(items)}")
            return 0 if res["status"] == "PASS" else 1

    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    sys.exit(main())
