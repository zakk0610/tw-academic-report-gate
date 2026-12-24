#!/usr/bin/env python3
"""Unit and CLI tests for scripts/eval_harness.py."""

from __future__ import annotations

import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_harness as eh  # noqa: E402


def run_cli(*args: str) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        try:
            code = eh.main(list(args))
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return int(code), out_buf.getvalue(), err_buf.getvalue()


class EvalHarnessTests(unittest.TestCase):
    def test_normalize_url_strips_tracking_and_canonicalizes(self) -> None:
        u1 = "HTTPS://Example.ORG:443/papers/123/?b=2&utm_source=chatgpt.com&a=1&fbclid=xyz#sec2"
        u2 = "https://example.org/papers/123?a=1&b=2"
        self.assertEqual(eh.normalize_url(u1), u2)
        self.assertEqual(eh.normalize_url("http://example.org:80/"), "http://example.org/")
        self.assertEqual(eh.normalize_url("https://example.org:8443/a/"), "https://example.org:8443/a")

        code, out, _ = run_cli("normalize-url", u1)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), u2)

        with self.assertRaises(ValueError):
            eh.normalize_url("ftp://example.org/file.pdf")

    def test_register_dedup_by_url_content_hash_and_private_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            manifest = tmp / "corpus_manifest.csv"
            private_manifest = tmp / "private_cases.csv"
            doc_a = tmp / "law-pub-001.md"
            doc_a_copy = tmp / "law-pub-002.md"
            doc_priv = tmp / "priv.md"

            doc_a.write_text("# 緒論\n\n依民法第184條規定，本文探討侵權責任之注意義務。\n", encoding="utf-8")
            # Different whitespace only -> identical content hash
            doc_a_copy.write_text("# 緒論\n\n依民法第184條規定，  本文探討侵權責任之注意義務。\n\n", encoding="utf-8")
            doc_priv.write_text("# 緒論\n\n此為私密案例研究檔案內容，不應重複收錄。\n", encoding="utf-8")

            priv_url = "https://secret.example.edu.tw/student/99999.pdf"
            with private_manifest.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=eh.MANIFEST_COLUMNS)
                w.writeheader()
                w.writerow(
                    {
                        "doc_id": "priv-001",
                        "split": "dev",
                        "profile": "law",
                        "domain": "criminal",
                        "source_type": "thesis_public",
                        "year_bucket": "2025-2026",
                        "url_norm": priv_url,
                        "content_sha256": eh.compute_content_sha256(doc_priv),
                        "added_date": "2026-12-19",
                        "notes": "",
                    }
                )

            # 1. First registration succeeds
            code, out, err = run_cli(
                "register",
                "--manifest", str(manifest),
                "--doc-id", "law-pub-001",
                "--split", "dev",
                "--profile", "law",
                "--domain", "civil",
                "--source-type", "journal",
                "--year-bucket", "2025-2026",
                "--url", "https://journal.example.org/p/1/?utm_source=chatgpt.com",
                "--file", str(doc_a),
                "--also-check", str(private_manifest),
            )
            self.assertEqual(code, 0, err)
            self.assertIn("REGISTERED: law-pub-001", out)

            # 2. Duplicate URL (with different query order/tracking) is rejected
            code, _, err = run_cli(
                "register",
                "--manifest", str(manifest),
                "--doc-id", "law-pub-dup-url",
                "--split", "holdout",
                "--profile", "law",
                "--domain", "civil",
                "--source-type", "journal",
                "--year-bucket", "2025-2026",
                "--url", "https://journal.example.org/p/1#top",
            )
            self.assertEqual(code, 1)
            self.assertIn("正規化網址已存在", err)

            # 3. Different URL but identical content hash is rejected
            code, _, err = run_cli(
                "register",
                "--manifest", str(manifest),
                "--doc-id", "law-pub-dup-hash",
                "--split", "holdout",
                "--profile", "law",
                "--domain", "civil",
                "--source-type", "journal",
                "--year-bucket", "2025-2026",
                "--url", "https://mirror.example.org/repost/999",
                "--file", str(doc_a_copy),
            )
            self.assertEqual(code, 1)
            self.assertIn("內容指紋已存在", err)

            # 4. Overlap with private manifest is rejected without echoing private URL
            code, _, err = run_cli(
                "register",
                "--manifest", str(manifest),
                "--doc-id", "law-pub-priv-hit",
                "--split", "holdout",
                "--profile", "law",
                "--domain", "criminal",
                "--source-type", "thesis_public",
                "--year-bucket", "2025-2026",
                "--url", priv_url + "?fbclid=abc",
                "--also-check", str(private_manifest),
            )
            self.assertEqual(code, 1)
            self.assertIn("private_cases.csv", err)
            self.assertNotIn(priv_url, err)

            # 5. check-manifest passes cleanly
            code, out, _ = run_cli("check-manifest", "--manifest", str(manifest), "--also-check", str(private_manifest), "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "PASS")
            self.assertEqual(payload["total_rows"], 1)

    def test_check_manifest_catches_cross_split_leakage_and_bad_rows(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            manifest = Path(td) / "bad.csv"
            sha = "a" * 64
            with manifest.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=eh.MANIFEST_COLUMNS)
                w.writeheader()
                w.writerow(
                    {
                        "doc_id": "d1",
                        "split": "dev",
                        "profile": "law",
                        "domain": "civil",
                        "source_type": "journal",
                        "year_bucket": "2025-2026",
                        "url_norm": "https://a.example.org/1",
                        "content_sha256": sha,
                        "added_date": "2026-12-19",
                        "notes": "",
                    }
                )
                w.writerow(
                    {
                        "doc_id": "h1",
                        "split": "holdout",
                        "profile": "law",
                        "domain": "civil",
                        "source_type": "journal",
                        "year_bucket": "2025-2026",
                        "url_norm": "https://b.example.org/2?utm_source=x",
                        "content_sha256": sha,
                        "added_date": "2026/12/19",
                        "notes": "",
                    }
                )

            code, out, _ = run_cli("check-manifest", "--manifest", str(manifest), "--json")
            self.assertEqual(code, 1)
            payload = json.loads(out)
            joined = "\n".join(payload["issues"])
            self.assertIn("跨 split 資料洩漏", joined)
            self.assertIn("url_norm 未正規化", joined)
            self.assertIn("added_date 格式", joined)

    def test_benchmark_outputs_aggregate_metrics_by_split(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            manifest = tmp / "manifest.csv"
            files_dir = tmp / "files"
            files_dir.mkdir()

            # Clean law doc (0 BLOCK)
            (files_dir / "h-law-clean.md").write_text(
                "# 平台責任探討\n\n## 緒論\n\n本文探討民法第184條在平台交易之適用範圍與研究限制。\n\n"
                "## 本文\n\n觀諸民法第184條規定與最高法院110年度台上字第1234號判決意旨，行為人應負注意義務。本文認為現行實務標準仍有明確化空間。\n\n"
                "## 結論\n\n綜上分析，建議修法明確區分平台之事前審查與事後下架義務。\n",
                encoding="utf-8",
            )
            # Law doc with R6A conclusion-limitation BLOCK and R8D heading colon WARN
            (files_dir / "h-law-block.md").write_text(
                "# 平台責任探討\n\n## 第一章：問題背景\n\n"
                "本文檢視現行規範與實務見解，並提出本文認為可行之審查門檻。\n\n"
                "## 結論\n\n受限於研究時間與樣本範圍，此為本研究限制。\n",
                encoding="utf-8",
            )
            # Dev doc that must be excluded when --split holdout
            (files_dir / "dev-only.md").write_text("# 測試\n\n## 第一章：測試\n\n本文內容。\n", encoding="utf-8")

            with manifest.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=eh.MANIFEST_COLUMNS)
                w.writeheader()
                for row in (
                    ("h-law-clean", "holdout", "law", "https://ex.org/1"),
                    ("h-law-block", "holdout", "law", "https://ex.org/2"),
                    ("h-missing", "holdout", "social", "https://ex.org/3"),
                    ("dev-only", "dev", "law", "https://ex.org/4"),
                ):
                    w.writerow(
                        {
                            "doc_id": row[0],
                            "split": row[1],
                            "profile": row[2],
                            "domain": "civil",
                            "source_type": "journal",
                            "year_bucket": "2025-2026",
                            "url_norm": row[3],
                            "content_sha256": "",
                            "added_date": "2026-12-19",
                            "notes": "",
                        }
                    )

            code, out, err = run_cli(
                "benchmark",
                "--manifest", str(manifest),
                "--files-dir", str(files_dir),
                "--split", "holdout",
                "--json",
            )
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual(res["selected_rows"], 3)
            self.assertEqual(res["parsed_ok"], 2)
            self.assertEqual(res["missing_files"], 1)
            self.assertEqual(res["zero_block_docs"], 1)
            self.assertEqual(res["zero_block_rate_pct"], 50.0)
            rule_ids = {r["rule_id"] for r in res["rule_triggers"]}
            self.assertIn("R6A", rule_ids)
            self.assertIn("R8D", rule_ids)

    def test_anchor_diff_passes_when_preserved_and_fails_when_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            before = tmp / "before.md"
            after_ok = tmp / "after_ok.md"
            after_bad = tmp / "after_bad.md"

            before.write_text(
                "## 本文\n\n依民法第184條第1項與最高法院110年度台上字第1234號判決，"
                "並參見官方說明 https://example.org/legal-guide （最後瀏覽日：2026年12月19日）。\n",
                encoding="utf-8",
            )
            after_ok.write_text(
                "## 本文\n\n觀諸最高法院110年度台上字第1234號判決對民法第184條第1項之闡釋，"
                "本文認為應採嚴格注意義務；相關資料詳見 https://example.org/legal-guide （最後瀏覽日：2026年12月19日）。\n",
                encoding="utf-8",
            )
            after_bad.write_text(
                "## 本文\n\n觀諸實務對侵權責任之闡釋，本文認為應採嚴格注意義務。\n",
                encoding="utf-8",
            )

            code_ok, out_ok, _ = run_cli("anchor-diff", str(before), str(after_ok), "--json")
            self.assertEqual(code_ok, 0)
            p_ok = json.loads(out_ok)
            self.assertEqual(p_ok["status"], "PASS")
            self.assertEqual(p_ok["total_dropped"], 0)
            self.assertEqual(p_ok["preserved_counts"]["statutes"], 1)
            self.assertEqual(p_ok["preserved_counts"]["authorities"], 1)
            self.assertEqual(p_ok["preserved_counts"]["urls"], 1)

            code_bad, out_bad, _ = run_cli("anchor-diff", str(before), str(after_bad), "--json")
            self.assertEqual(code_bad, 1)
            p_bad = json.loads(out_bad)
            self.assertEqual(p_bad["status"], "FAIL")
            self.assertEqual(p_bad["total_dropped"], 3)
            self.assertIn("民法第184條第1項", p_bad["dropped"]["statutes"])
            self.assertTrue(any("110年度台上字第1234號" in a for a in p_bad["dropped"]["authorities"]))
            self.assertIn("https://example.org/legal-guide", p_bad["dropped"]["urls"])

    def test_repo_default_manifest_passes(self) -> None:
        code, out, err = run_cli("check-manifest")
        self.assertEqual(code, 0, err)
        self.assertIn("PASS", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
