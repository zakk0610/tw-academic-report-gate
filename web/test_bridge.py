"""Keeps web/bridge.py in sync with scripts/verify_report.py.

Runs under normal CPython in CI (the browser runs the same code in Pyodide),
so a renamed function or changed JSON shape breaks the build instead of the
live website.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "web"))

import bridge  # noqa: E402

SAMPLE = """# 測試報告

## 壹、前言

本文探討個人資料保護法第8條之告知義務。

## 貳、實務見解

最高法院 110 年度台上字第 1234 號判決、最高法院 109 年度台上字第 567 號判決、最高法院 108 年度台上字第 89 號判決均認為應從嚴解釋。

## 參、結論

告知義務應從嚴認定。惟本文受限於篇幅，未來仍有待進一步研究。
"""


class BridgeTest(unittest.TestCase):
    def run_sample(self, profile: str, ignore: str = "") -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.md"
            path.write_text(SAMPLE, encoding="utf-8")
            return json.loads(bridge.run_check(str(path), profile, "zh,en", ignore))

    def test_shape_matches_frontend(self) -> None:
        out = self.run_sample("law")
        self.assertIn(out["status"], {"PASS", "FAIL"})
        for f in out["findings"]:
            self.assertEqual(set(f), {"rule_id", "severity", "location", "message", "excerpt", "fix"})
        for key in ("authorities", "statutes", "bibliography", "dois", "urls", "foreign_jurisdictions"):
            self.assertIn(key, out["citations"])
        self.assertEqual(out["citations"]["counts"]["authorities"], 3)

    def test_law_flags_stacked_cases(self) -> None:
        rules = {f["rule_id"] for f in self.run_sample("law")["findings"]}
        self.assertIn("R4A", rules)
        self.assertEqual(self.run_sample("law")["status"], "FAIL")

    def test_social_exempts_conclusion_limits(self) -> None:
        rules = {f["rule_id"] for f in self.run_sample("social")["findings"]}
        self.assertNotIn("R6A", rules)

    def test_ignore_is_applied(self) -> None:
        rules = {f["rule_id"] for f in self.run_sample("law", ignore="R4")["findings"]}
        self.assertFalse(any(r.startswith("R4") for r in rules))


if __name__ == "__main__":
    unittest.main()
