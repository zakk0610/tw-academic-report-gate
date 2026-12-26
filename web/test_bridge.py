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

    def test_slides_and_drill_shapes(self) -> None:
        sample_slides = """# 個人資料告知義務報告

---

## 報告架構與配時
- 問題意識與架構（2 分鐘）
- 核心判決評析（12 分鐘）
- 結論建議（4 分鐘）
Notes: 今天報告共 20 分鐘，先交代問題再進入判決分析。

---

## 立法沿革回顧
- 民國 84 年電腦處理個人資料保護法
- 民國 99 年全面修正
Notes: 簡要帶過立法沿革，控制在三分鐘內。

---

## 核心爭點：告知義務從嚴認定
- 最高法院 110 年度台上字第 1234 號判決、最高法院 109 年度台上字第 567 號判決、最高法院 108 年度台上字第 89 號判決均認為應從嚴解釋。
Notes: 這頁對照實務見解與本文批評。

---

## 結論與建議
- 明確化告知事項範圍
- 增訂舉證責任規範
Notes: 最後提出具體修法方向。
"""
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = Path(tmp) / "paper.md"
            slides_path = Path(tmp) / "slides.md"
            paper_path.write_text(SAMPLE, encoding="utf-8")
            slides_path.write_text(sample_slides, encoding="utf-8")

            s_out = json.loads(bridge.run_slides(str(slides_path), 20, str(paper_path)))
            self.assertIn(s_out["status"], {"PASS", "FAIL"})
            self.assertEqual(s_out["stats"]["target_minutes"], 20)
            self.assertTrue(s_out["stats"]["paper_crosscheck_enabled"])
            self.assertIn("R5B", {f["rule_id"] for f in s_out["findings"]})
            self.assertEqual(len(s_out["slides_outline"]), 5)
            for item in s_out["slides_outline"]:
                self.assertEqual(set(item), {"index", "title", "role", "char_count", "notes_spoken_units"})

            d_both = json.loads(bridge.run_drill(str(paper_path), str(slides_path), 20))
            self.assertEqual(d_both["target_minutes"], 20)
            plan = d_both["plan"]
            self.assertEqual(len(plan["exam_blueprint"]), 5)
            self.assertTrue(plan["cited_authorities"])
            self.assertTrue(plan["slide_hotspots"]["densest_slide"])

            d_paper = json.loads(bridge.run_drill(str(paper_path), "", 15))
            self.assertEqual(len(d_paper["plan"]["exam_blueprint"]), 5)
            self.assertEqual(d_paper["plan"]["slide_hotspots"], {})

            with self.assertRaises(ValueError):
                bridge.run_drill("", "", 20)


if __name__ == "__main__":
    unittest.main()
