#!/usr/bin/env python3
"""End-to-end behavioral test suite for verify_report.py and lint_docs.py.

Uses 100% original synthetic fixtures across .md, .txt, .docx, and .pptx to verify:
- True positives for all rule families (R0-R9) and doc lint rules (D1-D5)
- True negatives on realistic Taiwan legal/social-science prose, footnotes, styles, and slide tables
- CLI flags & boundaries (--readable-langs, --minutes, --paper, --strict, --ignore, --json, drill, doctor)
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent / "verify_report.py"


def run_cli(*args: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def build_minimal_docx(
    path: Path,
    blocks: list[tuple[str | None, str, bool]],
    tables: list[list[list[str]]] | None = None,
) -> None:
    """Create a valid minimal .docx where each block is (style_name, text, is_bullet) and optional tables are rows of cells."""
    def esc(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    body_xml: list[str] = []
    for style, text, is_bullet in blocks:
        ppr_parts: list[str] = []
        if style:
            ppr_parts.append(f'<w:pStyle w:val="{style}"/>')
        if is_bullet:
            ppr_parts.append('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>')
        ppr = f"<w:pPr>{''.join(ppr_parts)}</w:pPr>" if ppr_parts else ""
        body_xml.append(f"<w:p>{ppr}<w:r><w:t>{esc(text)}</w:t></w:r></w:p>")

    for tbl in tables or []:
        tr_xml: list[str] = []
        for row in tbl:
            tc_xml: list[str] = []
            for cell in row:
                cell_ps = "".join(
                    f"<w:p><w:r><w:t>{esc(part)}</w:t></w:r></w:p>"
                    for part in cell.splitlines()
                ) or "<w:p/>"
                tc_xml.append(f"<w:tc>{cell_ps}</w:tc>")
            tr_xml.append(f"<w:tr>{''.join(tc_xml)}</w:tr>")
        body_xml.append(f"<w:tbl>{''.join(tr_xml)}</w:tbl>")

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(body_xml)}</w:body>"
        "</w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


def build_minimal_pptx(path: Path, slides: list[tuple[str, list[str], str]]) -> None:
    """Create a valid minimal .pptx where each slide is (title, bullets, notes)."""
    ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    pres_rels: list[str] = []
    sld_ids: list[str] = []

    with zipfile.ZipFile(path, "w") as zf:
        for i, (title, bullets, notes) in enumerate(slides, start=1):
            rid = f"rId{i}"
            sld_ids.append(f'<p:sldId id="{255 + i}" r:id="{rid}"/>')
            pres_rels.append(
                f'<Relationship Id="{rid}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
                f'Target="slides/slide{i}.xml"/>'
            )

            bullet_xml = "".join(
                f"<a:p><a:r><a:t>{esc(b)}</a:t></a:r></a:p>" for b in bullets
            )
            slide_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:sld xmlns:p="{ns_p}" xmlns:a="{ns_a}">'
                "<p:cSld><p:spTree>"
                '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                f"<p:txBody><a:p><a:r><a:t>{esc(title)}</a:t></a:r></a:p></p:txBody></p:sp>"
                "<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr>"
                f"<p:txBody>{bullet_xml}</p:txBody></p:sp>"
                '<p:sp><p:nvSpPr><p:nvPr><p:ph type="sldNum"/></p:nvPr></p:nvSpPr>'
                f"<p:txBody><a:p><a:r><a:t>{i}</a:t></a:r></a:p></p:txBody></p:sp>"
                "</p:spTree></p:cSld></p:sld>"
            )
            zf.writestr(f"ppt/slides/slide{i}.xml", slide_xml)

            if notes:
                notes_xml = (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    f'<p:notes xmlns:p="{ns_p}" xmlns:a="{ns_a}">'
                    "<p:cSld><p:spTree>"
                    '<p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr>'
                    f"<p:txBody><a:p><a:r><a:t>{esc(notes)}</a:t></a:r></a:p></p:txBody></p:sp>"
                    "</p:spTree></p:cSld></p:notes>"
                )
                zf.writestr(f"ppt/notesSlides/notesSlide{i}.xml", notes_xml)
                slide_rel = (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    f'<Relationships xmlns="{ns_rel}">'
                    '<Relationship Id="rId1" '
                    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" '
                    f'Target="../notesSlides/notesSlide{i}.xml"/>'
                    "</Relationships>"
                )
                zf.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", slide_rel)

        pres_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:presentation xmlns:p="{ns_p}" xmlns:r="{ns_r}">'
            f"<p:sldIdLst>{''.join(sld_ids)}</p:sldIdLst>"
            "</p:presentation>"
        )
        zf.writestr("ppt/presentation.xml", pres_xml)
        pres_rel_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{ns_rel}">{"".join(pres_rels)}</Relationships>'
        )
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rel_xml)


BAD_PAPER_MD = """# 外送平台外送員勞雇關係認定之研究

## 壹、緒論

近年來數位平台經濟快速成長，外送員是否受勞動基準法保障引發諸多實務爭議。

## 貳、我國實務見解與學說爭議

外送員未必屬於勞工。商業經營型態日益多元，實務審查時應留意產業彈性。隨著零工經濟發展，傳統規範面臨諸多挑戰。不過，單一判決尚不足以代表整體司法趨勢。

針對外送員是否具備從屬性，最高法院109年度台上字第1111號判決、最高法院110年度台上字第2222號判決、臺灣高等法院111年度勞上字第33號判決以及110年高等法院法律座談會民事類提案第8號均有所論及。

學說上就演算法派單是否構成指揮監督分為肯定說與否定說，甲說主張評分與停權即屬人格從屬，乙說主張自由上線即屬承攬，雙方各有優缺點。

## 參、比較法觀察：他國法制簡述

比較德國法與我國法時，兩國的立法背景不同，因此規範模式存在差異。此外，巴西法對零工經濟亦有相關規定，值得參考。德國實務對勞動契約認定十分細緻，德國學說亦多所討論，其在司法實踐上強調頂層設計與底層邏輯，違者甚至面臨民事起訴書追訴與高額罰款。

- **一、平台彈性：** 業者強調自主接單之營運特色。
- **二、勞權困境：** 外送員面臨職災保障不足之挑戰。
- **三、修法方向：** 不僅需要保護勞工，更是要兼顧產業創新。
- **四、司法標準：** 不是全面納保，而是應視實際運作決定。

## 肆、結論

綜上所述，外送員之法律定性仍有待進一步釐清。受限於篇幅與研究時間，本文未能納入歐盟平台工作指令進行全面檢視，此為本文之研究限制，有待後續研究進一步補足。
"""


GOOD_PAPER_MD = """# 外送平台外送員從屬性認定與分層保障研究

## 壹、緒論

### 一、問題意識與研究動機

隨著外送平台以演算法進行自動派單、動態計酬與評分停權，我國實務對於外送員究屬勞動基準法第2條第6款之勞工抑或民法承攬人，各級法院與行政機關見解歧異甚鉅。

### 二、研究範圍與限制

受限於篇幅與原文查核能力，本文以我國勞動基準法及最高行政法院、普通法院之代表裁判為核心，比較法部分僅選取能直接查核英文一手文獻且具「第三類工作者」制度對照價值之英國法（Employment Rights Act 1996）作為比較對象；至於德國法、日本法與法國法制，非屬本文討論範圍。

## 貳、我國實務代表判決之深度評析

實務上針對外送平台與外送員間是否成立勞動契約，核心爭點在於平台之演算法派單與懲戒停權機制是否具備人格從屬性。細繹最高行政法院110年度上字第999號虛擬示範判決意旨，法院除檢視外送員能否自主決定上線時段外，更進一步評價拒單降權與單方費率調整對工作自主性之實質拘束。本文以為，該判決突破形式「自由上線」外觀而直指演算法控制核心，方向固值肯認，然其未就「專職依賴單一平台」與「兼職跨平台接單」之經濟從屬性強弱劃分明確審查門檻，在論證上恐造成同類案件裁判結果難以預測。

針對學說上就「自由決定上線時間是否即排除人格從屬性」所分之肯定說與否定說，肯定說著重傳統工時指揮監督概念，主張得以任意離線即欠缺服從義務；否定說則回歸勞動基準法保護弱勢給付勞務者之保護法益，主張一旦上線即受演算法即時監控與停權威嚇，即屬實質從屬。本文採取修正否定說之立場，理由在於若採肯定說僅憑上線彈性即一概排除勞工身分，恐使雇主藉由拆散排班制度規避勞動基準法第2條與第59條職災補償責任，實質架空強行法規範目的。

惟上開修正否定說之適用並非無條件擴張；依現行勞動基準法第2條第6款規範意旨，若純屬開放式媒合平台且未設派單懲罰、亦允許接案者自主議價與轉包第三人，係因平台已退居單純交易仲介角色，故本見解之從屬性認定射程僅及於具演算法單方控制與懲戒機制之平台。

## 參、比較法對照──以英國第三類工作者制度為中心

之所以選擇英國法作為比較對象，係因英國法於二元勞雇分類外建立分層保障架構，恰可與我國全有或全無之勞動基準法適用門檻形成制度對照。相較於我國現行實務須先認定構成勞動基準法第2條之勞工方得適用最低工資與職災保障，英國法於 Employment Rights Act 1996, s. 230(3) 下，明文就「構成要件」區分受僱人（employee）與第三類工作者（worker），前者享有完整不當解僱救濟與資遣費，後者於符合「親自給付勞務且相對人非其商業客戶」之法定要件時，即法定享有最低工資與帶薪休假保障（參見 Uber BV v. Aslam [2021] UKSC 5）。本文認為，英國法透過構成要件分層配置基礎保障，能有效緩解我國法院面臨「全有或全無」抉擇時之裁量僵化問題。

## 肆、結論

回顧全文分析，我國實務於認定外送員法律身分時，若僅聚焦上線時段之形式彈性而忽略演算法派單與停權機制之實質控制，將導致勞務提供者落入保障真空。本文建議司法實務於審查從屬性時，應將演算法懲戒權、單方定價權與經濟依賴程度並列為核心審查指標；立法論上則宜參酌英國法分層保障設計，於專法中針對具演算法控制之平台工作者明定職災保險、報酬透明與停權申訴程序等最低保護門檻。
"""


class VerifyReportTests(unittest.TestCase):
    def test_doctor_ready(self) -> None:
        code, out, err = run_cli("doctor")
        self.assertEqual(code, 0, msg=err)
        self.assertIn("Status: READY", out)

    def test_bad_paper_catches_all_failure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.md"
            p.write_text(BAD_PAPER_MD, encoding="utf-8")
            code, out, err = run_cli("paper", str(p), "--json")
            self.assertEqual(code, 1, msg=err)
            data = json.loads(out)
            self.assertEqual(data["status"], "FAIL")

            rule_ids = {f["rule_id"] for f in data["findings"]}
            block_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "BLOCK"}
            warn_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "WARN"}

            for expected in ("R1A", "R2A", "R3A", "R4A", "R4B", "R4C", "R6A", "R7A", "R7B", "R8C"):
                self.assertIn(expected, block_ids, msg=f"Missing expected BLOCK {expected}; got {block_ids}")
            # R8D (colon heading) is calibrated to WARN under --profile law to avoid blocking pure-human reports
            self.assertIn("R8D", warn_ids, msg=f"Missing expected WARN R8D; got {warn_ids}")
            self.assertNotIn("R8D", block_ids)
            # Mainland terms + TW legal precision traps (民事起訴書, 罰款) should WARN under R8A
            self.assertIn("R8A", rule_ids)
            r8a_msgs = " ".join(f["message"] for f in data["findings"] if f["rule_id"] == "R8A")
            self.assertIn("民事起訴書", r8a_msgs)
            self.assertIn("罰款", r8a_msgs)

    def test_good_paper_has_zero_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "good.md"
            p.write_text(GOOD_PAPER_MD, encoding="utf-8")
            code, out, err = run_cli("paper", str(p), "--json")
            data = json.loads(out)
            blocks = [f for f in data["findings"] if f["severity"] == "BLOCK"]
            self.assertEqual(code, 0, msg=f"Unexpected blocks on good paper: {blocks}")
            self.assertEqual(blocks, [])
            self.assertEqual(data["status"], "PASS")
            # Scope exclusions in intro ("至於德國法、日本法與法國法制，非屬本文討論範圍") must not trigger R7A
            self.assertNotIn("R7A", {f["rule_id"] for f in data["findings"]})

    def test_readable_langs_unblocks_verified_german(self) -> None:
        md_anchored = """## 壹、緒論
本文選取德國法作為比較對象，係因我國勞動法繼受脈絡與德國相近，且作者已核對德文原文。
## 貳、比較法分析
相較於我國勞動基準法第2條，德國法於 BGB § 611a 明文規定勞動契約之構成要件與人格從屬審查標準。本文認為德國法之要件設計較我國明確，值得立法參考。
"""
        md_unanchored = """## 壹、緒論
本文選取德國法作為比較對象，係因我國勞動法繼受脈絡與德國相近。
## 貳、比較法分析
相較於我國勞動基準法第2條，德國實務就勞動契約認定標準相當嚴格，德國學說亦多所討論。本文認為值得立法參考。
"""
        with tempfile.TemporaryDirectory() as tmp:
            p_anc = Path(tmp) / "de_anchored.md"
            p_anc.write_text(md_anchored, encoding="utf-8")
            p_unanc = Path(tmp) / "de_unanchored.md"
            p_unanc.write_text(md_unanchored, encoding="utf-8")

            # Anchored German law -> WARN under default zh,en, fails under --strict, clears under zh,en,de
            code_w, out_w, _ = run_cli("paper", str(p_anc), "--readable-langs", "zh,en", "--json")
            self.assertEqual(code_w, 0, msg=out_w)
            self.assertIn("R7A", {f["rule_id"] for f in json.loads(out_w)["findings"] if f["severity"] == "WARN"})
            code_strict, _, _ = run_cli("paper", str(p_anc), "--readable-langs", "zh,en", "--strict", "--json")
            self.assertEqual(code_strict, 1)
            code_ok, out_ok, _ = run_cli("paper", str(p_anc), "--readable-langs", "zh,en,de", "--json")
            self.assertEqual(code_ok, 0, msg=out_ok)
            self.assertNotIn("R7A", {f["rule_id"] for f in json.loads(out_ok)["findings"]})

            # Unanchored substantive German law -> BLOCK under zh,en, clears under zh,en,de
            code_b, out_b, _ = run_cli("paper", str(p_unanc), "--readable-langs", "zh,en", "--json")
            self.assertEqual(code_b, 1, msg=out_b)
            self.assertIn("R7A", {f["rule_id"] for f in json.loads(out_b)["findings"] if f["severity"] == "BLOCK"})
            code_b_ok, out_b_ok, _ = run_cli("paper", str(p_unanc), "--readable-langs", "zh,en,de", "--json")
            self.assertEqual(code_b_ok, 0, msg=out_b_ok)
            self.assertNotIn("R7A", {f["rule_id"] for f in json.loads(out_b_ok)["findings"]})

    def test_docx_parser_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "report.docx"
            build_minimal_docx(
                docx_path,
                [
                    ("Title", "平台外送員從屬性爭議研究", False),
                    ("Heading1", "壹、緒論", False),
                    (None, "本文探討外送員與平台之勞動基準法爭議。", False),
                    ("Heading1", "貳、實務分析", False),
                    (None, "外送員未必屬於勞工。商業實務運作繁複，應避免一概而論。不過，單一判決尚不足以代表整體司法趨勢。", False),
                    ("Heading1", "參、結論", False),
                    (None, "本研究受限於篇幅與時間，未能納入日本法，此乃研究限制。", False),
                ],
            )
            code, out, err = run_cli("paper", str(docx_path), "--json")
            self.assertEqual(code, 1, msg=err)
            block_ids = {f["rule_id"] for f in json.loads(out)["findings"] if f["severity"] == "BLOCK"}
            self.assertTrue({"R1A", "R2A", "R6A"}.issubset(block_ids), msg=f"Got {block_ids}")

    def test_bad_pptx_catches_wall_of_text_history_bloat_and_paper_dump(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = Path(tmp) / "paper.md"
            paper_path.write_text(GOOD_PAPER_MD, encoding="utf-8")

            long_verbatim = (
                "細繹最高行政法院110年度上字第999號虛擬示範判決意旨，法院除檢視外送員能否自主決定上線時段外，"
                "更進一步評價拒單降權與單方費率調整對工作自主性之實質拘束。本文以為，該判決突破形式自由上線外觀"
                "而直指演算法控制核心，方向固值肯認，然其未就專職依賴單一平台與兼職跨平台接單之經濟從屬性強弱劃分"
                "明確審查門檻，在論證上恐造成同類案件裁判結果難以預測。"
            )
            pptx_path = Path(tmp) / "bad_deck.pptx"
            build_minimal_pptx(
                pptx_path,
                [
                    ("外送員勞雇關係研究報告", ["報告人：某生"], ""),
                    ("勞動基準法立法沿革（一）：民國73年制定", ["介紹早期工廠法與勞基法制定背景"], "沿革說明" * 400),
                    ("勞動基準法立法沿革（二）：歷次修法", ["整理工時與彈性勞動歷次修正經過"], "修法說明" * 400),
                    ("勞動法制史（三）：數位平台興起沿革", ["介紹過去十年零工經濟與法制發展歷程"], "歷史說明" * 400),
                    ("研究背景與文獻回顧", ["整理過去二十年從屬性認定相關文獻"], "文獻說明" * 400),
                    ("制度張力與治理框架", [long_verbatim], ""),
                    ("實務見解", ["最高行政法院判決重點整理"], ""),
                ],
            )
            code, out, err = run_cli(
                "slides", str(pptx_path), "--minutes", "20", "--paper", str(paper_path), "--json"
            )
            self.assertEqual(code, 1, msg=err)
            data = json.loads(out)
            block_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "BLOCK"}
            all_ids = {f["rule_id"] for f in data["findings"]}
            for expected in ("R5A", "R5B", "R5D", "R5E"):
                self.assertIn(expected, block_ids, msg=f"Missing BLOCK {expected}; got {data['findings']}")
            self.assertIn("R5F", all_ids)

    def test_good_pptx_passes_20_min_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = Path(tmp) / "paper.md"
            paper_path.write_text(GOOD_PAPER_MD, encoding="utf-8")

            pptx_path = Path(tmp) / "good_deck.pptx"
            slides = [
                ("外送員從屬性認定與分層保障", ["期末口頭報告｜20 分鐘"], "開場點出核心研究問題（1分鐘）"),
                ("研究架構與時間分配", ["1. 問題意識（3分）", "2. 實務評析（7分）", "3. 英國法對照（6分）", "4. 結論建議（4分）"], "說明架構與各節配時（1分鐘）"),
                ("研究背景與勞基法第2條沿革", ["演算法派單與職災保障斷層", "現行二元認定門檻爭議"], "三分鐘內交代完畢，不細念法制史（2分鐘）"),
                ("核心爭點：自由上線 vs. 演算法控制", ["拒單降權與停權懲戒機制", "形式彈性是否排除人格從屬？"], "對比形式契約與實質控制差異（2.5分鐘）"),
                ("代表判決評析：最高行政法院見解", ["法院肯認演算法實質控制", "本文批評：未區分專職與兼職依賴度"], "拆解判決理由與本文批評（3分鐘）"),
                ("學說檢討與本文立場", ["肯定說：重工時指揮卻忽略架空風險", "本文採修正否定說：聚焦演算法控制"], "說明立場與純媒合平台界線（2.5分鐘）"),
                ("英國法對照：ERA 1996 第三類工作者", ["employee / worker / 承攬三層分類", "最低工資與帶薪休假法定門檻"], "具體比較保護項目與要件差異（3分鐘）"),
                ("對我國司法與立法之啟示", ["司法：並列懲戒、定價、依賴度指標", "立法：專法明定職災與停權申訴"], "銜接比較法到本土建議（2分鐘）"),
                ("研究結論與核心建議", ["回應問題：應回歸演算法實質控制", "建立分層保護取代全有或全無"], "收束結論並保留兩分鐘緩衝（2分鐘）"),
            ]
            build_minimal_pptx(pptx_path, slides)
            code, out, err = run_cli(
                "slides", str(pptx_path), "--minutes", "20", "--paper", str(paper_path), "--json"
            )
            data = json.loads(out)
            blocks = [f for f in data["findings"] if f["severity"] == "BLOCK"]
            self.assertEqual(code, 0, msg=f"Unexpected failure on good deck: {data['findings']} {err}")
            self.assertEqual(blocks, [])

    def test_scope_exclusion_does_not_false_positive_r7a(self) -> None:
        md = """## 壹、緒論
### 一、研究範圍與限制
受限於語言與篇幅，本文未納入德國法與日本法之探討，法國法亦非屬本文討論範圍。
## 貳、我國實務評析
實務上針對勞動基準法第2條之解釋，細繹最高行政法院110年度上字第999號判決意旨，本文認為其尚未區分專職與兼職依賴度，論證上尚有待補強之處。
## 參、結論
本文主張應將演算法懲戒機制列為核心審查基準。
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "excl.md"
            p.write_text(md, encoding="utf-8")
            code, out, err = run_cli("paper", str(p), "--json")
            data = json.loads(out)
            self.assertEqual(code, 0, msg=f"Unexpected failure: {data['findings']} {err}")
            self.assertNotIn("R7A", {f["rule_id"] for f in data["findings"]})

    def test_markdown_slides_and_cli_flags(self) -> None:
        slides_md = """# 外送員從屬性研究
- 期末口頭報告
<!-- notes: 開場說明問題意識，預計一分鐘。 -->

---

## 研究架構與時間分配
- 背景（3分）
- 實務評析（10分）
- 結論建議（5分）
<!-- notes: 交代研究架構與時間控制，預計一分鐘。 -->

---

## 研究背景與條文核心
- 勞動基準法第2條與從屬性標準
<!-- notes: 快速說明條文背景，不細念立法沿革，預計兩分鐘。 -->

---

## 代表判決深度評析
- 爭點：演算法派單是否構成人格從屬？
- 本文批評：缺乏經濟依賴度分級指標
<!-- notes: 深入剖析判決理由與本文立場，預計五分鐘。 -->

---

## 研究結論與修法建議
- 納入演算法懲戒與定價控制指標
- 增訂平台工作者分層基礎保障
<!-- notes: 總結核心結論與政策建議，留兩分鐘緩衝。 -->
"""
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "slides.md"
            sp.write_text(slides_md, encoding="utf-8")
            code, out, err = run_cli("slides", str(sp), "--minutes", "20")
            self.assertEqual(code, 0, msg=f"{out}\n{err}")
            self.assertIn("Status : PASS", out)

            warn_md = """## 壹、緒論
本文檢討勞動基準法實務爭議。
## 貳、分析
實務上就勞動基準法第2條在司法實踐上多採從寬認定，本文認為該見解仍應區分演算法控制程度。
## 參、結論
本文主張應建立明確審查指標。
"""
            wp = Path(tmp) / "warn.md"
            wp.write_text(warn_md, encoding="utf-8")
            code_normal, _, _ = run_cli("paper", str(wp))
            self.assertEqual(code_normal, 0)
            code_strict, _, _ = run_cli("paper", str(wp), "--strict")
            self.assertEqual(code_strict, 1)
            code_ignored, _, _ = run_cli("paper", str(wp), "--strict", "--ignore", "R8A")
            self.assertEqual(code_ignored, 0)

    def test_r8d_heading_colon_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Empty parent heading with full-width colon + subheading with half-width colon
            bad_md = """# 外送平台外送員從屬性：以演算法為中心

## 壹、緒論
本文探討勞動基準法之從屬性認定。

## 貳、實務分析：總論

### 一、核心爭點: 演算法控制
實務上針對勞動基準法第2條之解釋，本文認為應重視演算法懲戒權。

## 參、結論
本文主張納入分層保障。
"""
            bp = Path(tmp) / "colon.md"
            bp.write_text(bad_md, encoding="utf-8")
            code, out, err = run_cli("paper", str(bp), "--json")
            self.assertEqual(code, 0, msg=f"R8D should WARN (non-blocking) under default law profile: {out}\n{err}")
            r8d = [f for f in json.loads(out)["findings"] if f["rule_id"] == "R8D"]
            self.assertEqual(len(r8d), 2, msg=f"Expected 2 R8D findings (parent + child, excluding cover H1); got {r8d}")
            self.assertTrue(all(f["severity"] == "WARN" for f in r8d), msg=f"Expected all R8D findings to be WARN: {r8d}")

            # --strict still blocks R8D WARN; --ignore R8D suppresses it cleanly
            code_strict, out_strict, _ = run_cli("paper", str(bp), "--strict", "--json")
            self.assertEqual(code_strict, 1, msg=f"--strict must fail on R8D WARN: {out_strict}")
            code_ign, out_ign, _ = run_cli("paper", str(bp), "--strict", "--ignore", "R8D", "--json")
            self.assertEqual(code_ign, 0, msg=f"--ignore R8D must skip R8D findings: {out_ign}")
            self.assertNotIn("R8D", {f["rule_id"] for f in json.loads(out_ign)["findings"]})

            # Clean headings with dash subtitle and numeric ratio must pass R8D
            ok_md = """# 外送平台外送員從屬性：以演算法為中心

## 壹、緒論
本文探討勞動基準法之從屬性認定。

## 貳、實務分析──以 1:2 抽樣裁判為中心
實務上針對勞動基準法第2條之解釋，本文認為應重視演算法懲戒權。

## 參、結論
本文主張納入分層保障。
"""
            op = Path(tmp) / "clean_heading.md"
            op.write_text(ok_md, encoding="utf-8")
            code_ok, out_ok, err_ok = run_cli("paper", str(op), "--json")
            self.assertEqual(code_ok, 0, msg=f"{out_ok}\n{err_ok}")
            self.assertNotIn("R8D", {f["rule_id"] for f in json.loads(out_ok)["findings"]})

    def test_drill_extracts_real_targets_for_paper_and_slides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = Path(tmp) / "good.md"
            paper_path.write_text(GOOD_PAPER_MD, encoding="utf-8")
            pptx_path = Path(tmp) / "deck.pptx"
            build_minimal_pptx(
                pptx_path,
                [
                    ("外送員從屬性認定研究", ["期末口頭報告"], "開場"),
                    ("研究架構與時間分配", ["1. 背景", "2. 實務", "3. 英國法", "4. 結論"], "架構"),
                    ("勞動基準法立法沿革", ["第2條修正背景與從屬性爭議"], "背景"),
                    ("代表判決評析：演算法控制", ["最高行政法院見解拆解", "經濟從屬性門檻缺漏"], "核心分析"),
                    ("英國法第三類工作者對照", ["ERA 1996 s.230(3)", "最低工資與帶薪休假分層保障"], "比較法"),
                    ("研究結論與建議", ["建立演算法懲戒與定價審查指標"], "結論"),
                ],
            )
            # Paper + slides combined drill
            code, out, err = run_cli(
                "drill", str(paper_path), "--slides", str(pptx_path), "--minutes", "20", "--json"
            )
            self.assertEqual(code, 0, msg=err)
            data = json.loads(out)
            self.assertEqual(data["mode"], "drill")
            self.assertEqual(len(data["exam_blueprint"]), 5)
            # Must extract the real cited judgment
            auths = [a["authority"] for a in data["cited_authorities"]]
            self.assertTrue(any("110年度上字第999號" in a for a in auths), msg=auths)
            # Must extract UK/English law and NOT excluded German/Japanese/French law
            jurs = [f["jurisdiction"] for f in data["foreign_jurisdictions"]]
            self.assertIn("英美／歐盟法", jurs)
            self.assertNotIn("德國法", jurs)
            self.assertNotIn("日本法", jurs)
            # Must extract densest slide & background slide
            self.assertIsNotNone(data["slide_hotspots"]["densest_slide"])
            self.assertTrue(len(data["slide_hotspots"]["background_slides"]) >= 1)

            # Slides-only drill also works cleanly
            code_s, out_s, err_s = run_cli("drill", str(pptx_path), "--minutes", "15")
            self.assertEqual(code_s, 0, msg=err_s)
            self.assertIn("=== TW Academic Report Gate (drill) ===", out_s)

    def test_lint_docs_catches_translationese_and_passes_clean_repo(self) -> None:
        lint_script = SCRIPT_PATH.parent / "lint_docs.py"
        # 1. Real repository must pass
        proc_ok = subprocess.run(
            [sys.executable, "-B", str(lint_script)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stdout + proc_ok.stderr)

            # 2. Synthetic bad README + bad reference heading must fail D1-D5
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SKILL.md").write_text("---\nname: demo\ndescription: demo\n---\n# Demo\n", encoding="utf-8")
            (root / "references").mkdir()
            (root / "references" / "sample.md").write_text("## 一、禁止冒號：卻自用冒號\n採用按需製作協議。\n", encoding="utf-8")
            (root / "README.md").write_text(
                "# Demo\n\n給台灣法律報告用的工具。經你確認後解壓使用，外語只有中文。完全不需要懂程式，避免擅自洗稿。\n",
                encoding="utf-8",
            )
            proc_bad = subprocess.run(
                [sys.executable, "-B", str(lint_script), "--root", str(root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 1)
            for code_tag in ("[D1]", "[D2]", "[D3]", "[D4]", "[D5]"):
                self.assertIn(code_tag, proc_bad.stdout, msg=proc_bad.stdout)

    def test_r9_citation_hygiene_r8e_title_and_short_talk_minutes(self) -> None:
        md = """# 外送員勞雇關係之研究

## 壹、緒論
本文探討外送員勞動身分認定。

## 第二章 實務分析
在這個議題上，首先討論演算法控制，首先檢視評分機制，首先比較停權處罰，首先檢討報酬計算。在這個議題上，從某種程度上而言，政策落地與可持續機制至關重要，不可或缺的框架在框架內顯得至關重要。本文認為應建立明確審查標準。

## 參考文獻
王小明（1001）。論數位平台勞動權益。法學期刊，第12期。
李大華（2025）。演算法治理研究。月旦法學期刊，第300期。
勞動部新聞稿：https://www.mol.gov.tw/example
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r9.md"
            p.write_text(md, encoding="utf-8")
            code, out, err = run_cli("paper", str(p), "--json")
            self.assertEqual(code, 1, msg=err)
            data = json.loads(out)
            block_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "BLOCK"}
            all_ids = {f["rule_id"] for f in data["findings"]}
            # R9A must BLOCK hallucinated year 1001
            self.assertIn("R9A", block_ids)
            # R8A (可持續/政策落地), R8B (首先/方向填充/偏好詞), R8E (之研究), R9B (瀏覽日/頁碼), R9C (壹 vs 第二章) must WARN
            for expected in ("R8A", "R8B", "R8E", "R9B", "R9C"):
                self.assertIn(expected, all_ids, msg=f"Missing {expected}; got {all_ids}")

            # Regression test for H7: --minutes 5 must NOT output inverted slide range like "8–5 頁"
            slides_md = "\n---\n".join(
                [f"## 第 {i} 頁核心分析\n- 重點 {i}" for i in range(1, 10)]
            )
            sp = Path(tmp) / "short_talk.md"
            sp.write_text(slides_md, encoding="utf-8")
            code_s, out_s, _ = run_cli("slides", str(sp), "--minutes", "5")
            self.assertEqual(code_s, 1)
            self.assertNotIn("8–5 頁", out_s)
            self.assertIn("3–5 頁", out_s)

    def test_realworld_false_positive_and_parser_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)

            # P0-1: Legitimate historical years (1689/1787/1789) beside journal cues must NOT trigger R9A
            p_hist = t / "hist.md"
            p_hist.write_text(
                "# 憲法財產權保障之歷史脈絡\n\n"
                "## 壹、緒論\n"
                "現代憲政財產權保障可追溯至英國權利法案（1689年）、美國聯邦憲法（1787年）與法國人權宣言（1789年），"
                "詳參臺大法學論叢第50卷第2期，頁12-40。本文分析該演變對我國憲法第15條之影響。\n\n"
                "## 貳、核心分析\n"
                "細繹司法院釋字第709號解釋，本文認為憲法財產權保障包含程序保障功能。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p_hist), "--json")
            self.assertEqual(c, 0, msg=f"P0-1 false positive: {out}\n{err}")

            # P0-2: Non-comparative legal prose with "產生一定程度的限制" must NOT BLOCK under R3A
            p_r3 = t / "r3_single.md"
            p_r3.write_text(
                "# 演算法派單之勞動契約審查\n\n"
                "## 壹、實務見解分析\n"
                "實務上針對外送平台單方停權條款是否侵害勞務自主性，細繹最高行政法院110年度上字第999號判決理由，"
                "演算法拒單懲罰機制確實對外送員的接單彈性產生一定程度的限制。本文認為此類單方懲戒已具備高度人格從屬性。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p_r3), "--json")
            self.assertEqual(c, 0, msg=f"P0-2 false positive: {out}\n{err}")

            # P0-3a: Single case multi-instance history WITH explicit analysis must NOT BLOCK under R4A
            p_r4a = t / "r4a_inst.md"
            p_r4a.write_text(
                "# 演算法停權事件歷審評析\n\n"
                "## 壹、本案歷審演變與本文評析\n"
                "本案原經臺灣臺北地方法院109年度勞訴字第100號判決駁回原告請求，嗣經臺灣高等法院110年度勞上字第200號判決廢棄改判，"
                "最終由最高法院111年度台上字第300號判決維持二審見解。本文認為最高法院著重演算法單方扣款之實質控制，值得肯定，但未就跨平台接單比例劃定審查標準，仍有未盡周延之處。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p_r4a), "--json")
            self.assertEqual(c, 0, msg=f"P0-3a false positive: {out}\n{err}")

            # P0-3b: Two-paragraph doctrinal split followed by author stance in 3rd paragraph must NOT BLOCK under R4B
            p_r4b = t / "r4b_gap.md"
            p_r4b.write_text(
                "# 學說爭議分析\n\n"
                "## 壹、學說見解分歧\n"
                "學說上就演算法派單是否構成人格從屬，分為肯定說與否定說兩大陣營。\n\n"
                "肯定說著重平台對接單費率與評分停權之單方決定權；否定說則著重外送員得隨時自由上下線。\n\n"
                "本文認為應採肯定說，因形式上線自由無法消弭上線後所受之實質指揮監督。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p_r4b), "--json")
            self.assertEqual(c, 0, msg=f"P0-3b false positive: {out}\n{err}")

            # P0-4: Multiple Taiwanese secondary citations ("轉引自" / "參見…著") of German doctrine must WARN, not BLOCK
            p_r7 = t / "r7_secondary.md"
            p_r7.write_text(
                "# 我國民法第184條保護客體檢討\n\n"
                "## 壹、民法侵權行為架構\n"
                "我國現行民法第184條立法時係繼受德國法體系（轉引自王澤鑑，《侵權行為法》，頁55）。"
                "依國內學說介紹，德國實務就純粹經濟上損失採取嚴格區分立場（參見王澤鑑著，頁60）。本文認為我國應維持權利與利益二分。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p_r7), "--readable-langs", "zh,en", "--json")
            self.assertEqual(c, 0, msg=f"P0-4 false positive: {out}\n{err}")

            # P0-5: Compact 4x3 comparison table in .pptx must NOT trigger R5A bullet-count BLOCK
            ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
            ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
            ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"
            rows_data = [
                ["比較項目", "我國勞基法", "英國 ERA"],
                ["適用門檻", "二元認定", "三層分級"],
                ["最低工資", "限勞工", "含 Worker"],
                ["解僱保護", "限勞工", "限 Employee"],
            ]
            tr_xml = "".join(
                "<a:tr>"
                + "".join(f"<a:tc><a:txBody><a:p><a:r><a:t>{cell}</a:t></a:r></a:p></a:txBody></a:tc>" for cell in row)
                + "</a:tr>"
                for row in rows_data
            )
            table_pptx = t / "table_deck.pptx"
            deck_spec = [
                ("演算法從屬性之比較分析", ["報告人：王小明"], "開場說明研究問題。"),
                ("研究架構與問題意識", ["核心爭點", "比較對照", "結論建議"], "說明架構與時間分配。"),
                ("台英分層保障制度對照表", None, "本表整理台英分層保障差異。"),
                ("核心爭點評析", ["演算法派單控制", "單方費率調整", "評分停權懲戒"], "說明核心評析。"),
                ("研究結論與修法建議", ["納入演算法控制指標", "增設專法基礎保障"], "收束結論建議。"),
            ]
            with zipfile.ZipFile(table_pptx, "w") as zf:
                pres_rels, sld_ids = [], []
                for i, (title, bullets, notes) in enumerate(deck_spec, start=1):
                    rid = f"rId{i}"
                    sld_ids.append(f'<p:sldId id="{255 + i}" r:id="{rid}"/>')
                    pres_rels.append(
                        f'<Relationship Id="{rid}" '
                        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
                        f'Target="slides/slide{i}.xml"/>'
                    )
                    if bullets is None:
                        body_xml = f"<p:graphicFrame><a:graphic><a:graphicData><a:tbl>{tr_xml}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
                    else:
                        bxml = "".join(f"<a:p><a:r><a:t>{b}</a:t></a:r></a:p>" for b in bullets)
                        body_xml = f"<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr><p:txBody>{bxml}</p:txBody></p:sp>"
                    zf.writestr(
                        f"ppt/slides/slide{i}.xml",
                        f'<p:sld xmlns:p="{ns_p}" xmlns:a="{ns_a}"><p:cSld><p:spTree>'
                        f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                        f'<p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>'
                        f"{body_xml}</p:spTree></p:cSld></p:sld>",
                    )
                    zf.writestr(
                        f"ppt/notesSlides/notesSlide{i}.xml",
                        f'<p:notes xmlns:p="{ns_p}" xmlns:a="{ns_a}"><p:cSld><p:spTree>'
                        '<p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr>'
                        f'<p:txBody><a:p><a:r><a:t>{notes}</a:t></a:r></a:p></p:txBody></p:sp>'
                        "</p:spTree></p:cSld></p:notes>",
                    )
                    zf.writestr(
                        f"ppt/slides/_rels/slide{i}.xml.rels",
                        f'<Relationships xmlns="{ns_rel}">'
                        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" '
                        f'Target="../notesSlides/notesSlide{i}.xml"/></Relationships>',
                    )
                zf.writestr(
                    "ppt/presentation.xml",
                    f'<p:presentation xmlns:p="{ns_p}" xmlns:r="{ns_r}"><p:sldIdLst>{"".join(sld_ids)}</p:sldIdLst></p:presentation>',
                )
                zf.writestr(
                    "ppt/_rels/presentation.xml.rels",
                    f'<Relationships xmlns="{ns_rel}">{"".join(pres_rels)}</Relationships>',
                )
            c, out, err = run_cli("slides", str(table_pptx), "--minutes", "20", "--json")
            self.assertEqual(c, 0, msg=f"P0-5 table slide false positive: {out}\n{err}")

            # P0-6: .docx must read word/styles.xml (styleId="1" -> heading 1) and word/footnotes.xml
            docx_fn = t / "tw_word_styles_footnotes.docx"
            with zipfile.ZipFile(docx_fn, "w") as zf:
                zf.writestr(
                    "word/styles.xml",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:style w:type="paragraph" w:styleId="1"><w:name w:val="heading 1"/></w:style>'
                    "</w:styles>",
                )
                zf.writestr(
                    "word/document.xml",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                    '<w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>前言與背景</w:t></w:r></w:p>'
                    '<w:p><w:r><w:t>本文之所以選擇英國法作為比較對象，係因英國法於平台勞動具對照價值，英國普通法之代表判決見腳註一，本文認為英國法值得參酌。</w:t></w:r></w:p>'
                    '<w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>核心分析：冒號違規標題</w:t></w:r></w:p>'
                    '<w:p><w:r><w:t>本文細繹相關裁判意旨並檢驗引註，詳見腳註二。</w:t></w:r></w:p>'
                    "</w:body></w:document>",
                )
                zf.writestr(
                    "word/footnotes.xml",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:footnote w:id="1"><w:p><w:r><w:t>Uber BV v. Aslam [2021] UKSC 5; Employment Rights Act 1996.</w:t></w:r></w:p></w:footnote>'
                    '<w:footnote w:id="2"><w:p><w:r><w:t>王大明，平台勞動研究（西元1001年），月旦法學雜誌第99期。</w:t></w:r></w:p></w:footnote>'
                    "</w:footnotes>",
                )
            c, out, err = run_cli("paper", str(docx_fn), "--json")
            data = json.loads(out)
            self.assertEqual(c, 1)
            self.assertEqual(data["stats"]["total_headings"], 2, msg=data["stats"])
            block_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "BLOCK"}
            warn_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "WARN"}
            all_ids = {f["rule_id"] for f in data["findings"]}
            self.assertIn("R8D", warn_ids, msg=f"Missed zh-TW styleId='1' colon heading WARN: {data['findings']}")
            self.assertNotIn("R8D", block_ids)
            self.assertIn("R9A", block_ids, msg=f"Missed hallucinated year in footnotes.xml: {data['findings']}")
            self.assertNotIn("R7C", all_ids, msg=f"Footnote English anchor should satisfy R7C: {data['findings']}")

            # P1-7: Shorthand TW judgments ("110年台上字第1111號", "109台上4444") must trigger R4A & drill
            p_short = t / "shorthand_cites.md"
            p_short.write_text(
                "## 壹、實務見解\n"
                "最高法院110年台上字第1111號判決、最高法院111年台上字第2222號判決、"
                "臺灣高等法院112年勞上字第33號判決與最高法院109台上4444皆有討論。\n",
                encoding="utf-8",
            )
            c, out, _ = run_cli("paper", str(p_short), "--json")
            self.assertEqual(c, 1, msg=out)
            self.assertIn("R4A", {f["rule_id"] for f in json.loads(out)["findings"] if f["severity"] == "BLOCK"})
            c_d, out_d, _ = run_cli("drill", str(p_short), "--json")
            self.assertEqual(c_d, 0)
            self.assertGreaterEqual(len(json.loads(out_d)["cited_authorities"]), 3)

            # P1-8: Constructive future-work sentence in Conclusion must NOT trigger R6A BLOCK
            p_fut = t / "future_work.md"
            p_fut.write_text(
                "## 壹、緒論\n本文探討外送員勞動身分。\n\n"
                "## 貳、分析\n本文認為演算法停權具人格從屬性。\n\n"
                "## 參、結論\n本文主張增訂演算法透明義務；此外，後續研究可進一步深入探討跨國遠距工作者之準據法適用問題。\n",
                encoding="utf-8",
            )
            c, out, _ = run_cli("paper", str(p_fut), "--json")
            self.assertEqual(c, 0, msg=f"P1-8 future-work false positive: {out}")

            # P1-9: CLI boundaries (empty paper BLOCK, --minutes <= 0 exit 2, drill on .md slides, Big5 .txt)
            p_empty = t / "empty.md"
            p_empty.write_text("", encoding="utf-8")
            c_e, out_e, _ = run_cli("paper", str(p_empty), "--json")
            self.assertEqual(c_e, 1, msg=f"Empty paper must FAIL, got: {out_e}")

            c_m, _, err_m = run_cli("slides", str(table_pptx), "--minutes", "-5")
            self.assertEqual(c_m, 2, msg=f"Negative minutes must exit 2, got {c_m}: {err_m}")

            p_md_slides = t / "slides_only.md"
            p_md_slides.write_text(
                "# 封面\n\n---\n\n## 研究架構\n- 爭點\n- 結論\n\n---\n\n## 核心分析\n- 最高法院110年台上字第999號判決\n\n---\n\n## 結論\n- 修法建議\n",
                encoding="utf-8",
            )
            c_ds, out_ds, _ = run_cli("drill", str(p_md_slides), "--json")
            self.assertEqual(c_ds, 0)
            self.assertTrue(bool(json.loads(out_ds)["slide_hotspots"]), msg=out_ds)

            p_big5 = t / "big5.txt"
            p_big5.write_bytes("壹、緒論\n本文探討台灣勞動法。\n".encode("cp950"))
            c_b5, out_b5, err_b5 = run_cli("paper", str(p_big5), "--json")
            self.assertEqual(c_b5, 0, msg=f"CP950/Big5 text must load cleanly: {out_b5}\n{err_b5}")

            # P1-10: lint_docs.py must catch D1/D3/D4 defects inside ```text prompt blocks in README.md
            lint_script = SCRIPT_PATH.parent / "lint_docs.py"
            fake_repo = t / "fake_repo"
            fake_repo.mkdir()
            (fake_repo / "SKILL.md").write_text("---\nname: demo\ndescription: demo\n---\n# Demo\n", encoding="utf-8")
            (fake_repo / "README.md").write_text(
                "# Demo\n\n```text\n請先解壓，我會的外語只有：中文、英文。請經你確認後幫我洗稿。\n```\n",
                encoding="utf-8",
            )
            proc_l = subprocess.run(
                [sys.executable, "-B", str(lint_script), "--root", str(fake_repo)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_l.returncode, 1, msg=f"lint_docs missed defects inside ```text prompt: {proc_l.stdout}")
            for tag in ("[D1]", "[D3]", "[D4]"):
                self.assertIn(tag, proc_l.stdout, msg=proc_l.stdout)

    def test_round2_realworld_corpus_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)

            # 1. Spaced TW court/constitutional citations ("110 年度簡上字第573 號", "釋字第509 號", "111 年憲判字第12 號")
            p_spaced = t / "spaced_cites.md"
            p_spaced.write_text(
                "## 壹、實務見解\n"
                "臺灣桃園地方法院110 年度簡上字第573 號刑事判決、司法院釋字第509 號解釋與111 年憲判字第12 號判決皆涉及言論自由審查。\n",
                encoding="utf-8",
            )
            c, out, _ = run_cli("paper", str(p_spaced), "--json")
            self.assertEqual(c, 1, msg=f"Spaced citations must trigger R4A BLOCK: {out}")
            self.assertIn("R4A", {f["rule_id"] for f in json.loads(out)["findings"] if f["severity"] == "BLOCK"})
            c_d, out_d, _ = run_cli("drill", str(p_spaced), "--json")
            self.assertEqual(c_d, 0)
            self.assertGreaterEqual(len(json.loads(out_d)["cited_authorities"]), 3, msg=out_d)

            # 2. TW humanities/social-science section headings ("參考書目", "註腳", "小結")
            p_sec = t / "tw_headings.md"
            p_sec.write_text(
                "# 網路社群研究\n\n"
                "## 壹、分析\n"
                "本文檢視台灣網路論壇互動特性並提出觀察。\n\n"
                "## 貳、小結\n"
                "受限於篇幅與時間，本文未能納入跨境訪談，此為研究限制。\n\n"
                "## 參考書目\n"
                "黃厚銘、林意仁(2013)。〈流動的群聚〉。《新聞學研究》第115期，頁1-50。\n\n"
                "## 註腳\n"
                "張三(2024)。網路文化研究。https://example.org/test\n",
                encoding="utf-8",
            )
            c, out, _ = run_cli("paper", str(p_sec), "--json")
            data = json.loads(out)
            self.assertEqual(c, 1, msg=out)
            self.assertEqual(data["stats"]["conclusion_paragraphs"], 1, msg=data["stats"])
            block_ids = {f["rule_id"] for f in data["findings"] if f["severity"] == "BLOCK"}
            all_ids = {f["rule_id"] for f in data["findings"]}
            self.assertIn("R6A", block_ids, msg=f"'小結' must be classified as conclusion for R6A: {data['findings']}")
            self.assertNotIn("R1B", all_ids, msg=f"'參考書目' entries must NOT trigger R1B: {data['findings']}")

            # 3. Cover slide with '評析' in thesis title + '研究架構與時間分配' outline slide excluded from content_slides
            p_cover = t / "cover_role.pptx"
            build_minimal_pptx(
                p_cover,
                [
                    ("公然侮辱罪合憲性限縮評析", ["113年憲判字第3號研討報告｜15 分鐘"], "開場。"),
                    ("研究架構與時間分配", ["1. 背景（2分）", "2. 評析（10分）", "3. 結論（2分）"], "說明架構。"),
                    ("刑法309條沿革", ["民國24年制定背景"], "背景。"),
                    ("核心爭點評析", ["表意脈絡審查基準"], "核心。"),
                    ("原因案件比較", ["鄰里衝突與公共思辯"], "比較。"),
                    ("研究結論與建議", ["建立脈絡檢核基準"], "結論。"),
                ],
            )
            c, out, _ = run_cli("slides", str(p_cover), "--minutes", "15", "--json")
            data_s = json.loads(out)
            self.assertEqual(c, 0, msg=out)
            self.assertEqual(data_s["stats"]["content_slides"], 4, msg=data_s["stats"])

            # 4. R1A catches legal verb "未必享有"
            p_r1 = t / "r1_verb.md"
            p_r1.write_text(
                "## 壹、實務分析\n"
                "演算法創作未必享有著作權。科技演進快速，實務仍存高度爭議。\n",
                encoding="utf-8",
            )
            c, out, _ = run_cli("paper", str(p_r1), "--json")
            self.assertEqual(c, 1, msg=out)
            self.assertIn("R1A", {f["rule_id"] for f in json.loads(out)["findings"] if f["severity"] == "BLOCK"})

            # 5. PPTX single table cell with >60-char prose dump BLOCKs under R5A even WITHOUT --paper
            ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
            ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
            ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"
            p_tbl_dump = t / "tbl_prose_dump.pptx"
            prose = (
                "憲法第11條規定人民之言論自由應予保障，其目的在保障言論之自由流通，使人民得以從自主多元之言論市場獲得充分資訊，"
                "並使人民得以有效監督政府，從而健全民主政治之發展，國家自應給予最大限度之保障。"
            )
            with zipfile.ZipFile(p_tbl_dump, "w") as zf:
                zf.writestr(
                    "ppt/slides/slide1.xml",
                    f'<p:sld xmlns:p="{ns_p}" xmlns:a="{ns_a}"><p:cSld><p:spTree>'
                    '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                    '<p:txBody><a:p><a:r><a:t>表格文字牆測試</a:t></a:r></a:p></p:txBody></p:sp>'
                    '<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr>'
                    f'<a:tc><a:txBody><a:p><a:r><a:t>{prose}</a:t></a:r></a:p></a:txBody></a:tc>'
                    "</a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
                    "</p:spTree></p:cSld></p:sld>",
                )
                zf.writestr(
                    "ppt/presentation.xml",
                    f'<p:presentation xmlns:p="{ns_p}" xmlns:r="{ns_r}"><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>',
                )
                zf.writestr(
                    "ppt/_rels/presentation.xml.rels",
                    f'<Relationships xmlns="{ns_rel}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>',
                )
            c, out, _ = run_cli("slides", str(p_tbl_dump), "--minutes", "20", "--json")
            self.assertEqual(c, 1, msg=out)
            self.assertIn("R5A", {f["rule_id"] for f in json.loads(out)["findings"] if f["severity"] == "BLOCK"})

    def test_profiles_false_positive_fixes_and_citations_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)

            # 1. Social-science empirical paper: topic sentence + colon heading + empirical prose + limitations in conclusion
            social_md = (
                "# 數位落差與青年政治參與\n\n"
                "## 壹、緒論\n"
                "本研究探討社群媒體使用頻率對台灣青年投票意願的影響。\n\n"
                "## 貳、實證分析：網路動員與投票意願\n"
                "社群媒體使用頻率未必等於實際投票行動。依 2024 年民調迴歸結果顯示，高頻使用者的政治效能感顯著提升，但投票率差異未達統計顯著水準。\n\n"
                "既有研究對網路動員效果存有分歧，早期文獻採樂觀看法，近年調查則指出同溫層效應。本研究發現台灣青年族群呈現雙軌現象，與既有文獻相比更能解釋地方選舉的低投票率。\n\n"
                "## 參、結論與討論\n"
                "本研究證實社群動員主要影響議題關注而非直接轉化為投票行為。受限於樣本與研究時間，本研究未能納入長期追蹤資料，此為研究限制，未來研究可進一步補足縱貫調查。\n\n"
                "## 參考文獻\n"
                "王小明（2024）。〈數位政治參與研究〉，《政治學報》，第40期，頁1-30。https://example.org/pol2024\n"
            )
            p_soc = t / "social_paper.md"
            p_soc.write_text(social_md, encoding="utf-8")

            # Under --profile social: 0 BLOCKs (R6A exempt, R1A/R8D non-blocking, empirical analysis recognized)
            c_s, out_s, err_s = run_cli("paper", str(p_soc), "--profile", "social", "--json")
            self.assertEqual(c_s, 0, msg=f"Social profile should PASS with 0 BLOCKs: {out_s}\n{err_s}")
            data_s = json.loads(out_s)
            self.assertEqual(data_s["stats"]["profile"], "social")
            self.assertEqual([f for f in data_s["findings"] if f["severity"] == "BLOCK"], [])
            self.assertNotIn("R6A", {f["rule_id"] for f in data_s["findings"]})
            self.assertIn("R8D", {f["rule_id"] for f in data_s["findings"] if f["severity"] == "WARN"})
            self.assertGreaterEqual(data_s["stats"]["analysis_paragraphs"], 1)

            # Same file under default law profile still enforces R6A BLOCK while R8D is calibrated to WARN
            c_l, out_l, _ = run_cli("paper", str(p_soc), "--profile", "law", "--json")
            self.assertEqual(c_l, 1, msg=out_l)
            law_findings = json.loads(out_l)["findings"]
            law_blocks = {f["rule_id"] for f in law_findings if f["severity"] == "BLOCK"}
            law_warns = {f["rule_id"] for f in law_findings if f["severity"] == "WARN"}
            self.assertIn("R6A", law_blocks)
            self.assertIn("R8D", law_warns)
            self.assertNotIn("R8D", law_blocks)

            # 1b. IRAC / Anglo-American legal memo workflow (--profile law --ignore R1):
            # Precondition: same paper triggers both R1A (BLOCK) and R1B (WARN) without --ignore R1
            irac_md = (
                "## 壹、實務見解與分析\n"
                "平台派單演算法無疑構成勞動從屬性。科技演進迅速，司法機關亦密切關注新型態勞務契約之定性。\n\n"
                "契約定性取決實質控制。平台單方訂定報酬與評分停權規則。勞工對此幾乎無議價空間。\n\n"
                "## 貳、結論\n"
                "綜上分析，本文認為平台演算法懲戒權應納入從屬性核心審查指標。\n"
            )
            p_irac = t / "irac_memo.md"
            p_irac.write_text(irac_md, encoding="utf-8")
            c_irac_raw, out_irac_raw, _ = run_cli("paper", str(p_irac), "--profile", "law", "--json")
            self.assertEqual(c_irac_raw, 1, msg=out_irac_raw)
            irac_raw_ids = {f["rule_id"] for f in json.loads(out_irac_raw)["findings"]}
            self.assertIn("R1A", irac_raw_ids, msg=f"Precondition failed: expected R1A; got {irac_raw_ids}")
            self.assertIn("R1B", irac_raw_ids, msg=f"Precondition failed: expected R1B; got {irac_raw_ids}")
            c_irac_ign, out_irac_ign, err_irac_ign = run_cli(
                "paper", str(p_irac), "--profile", "law", "--ignore", "R1", "--json"
            )
            self.assertEqual(c_irac_ign, 0, msg=f"--profile law --ignore R1 should PASS on IRAC memo: {out_irac_ign}\n{err_irac_ign}")
            irac_ign_ids = {f["rule_id"] for f in json.loads(out_irac_ign)["findings"]}
            self.assertNotIn("R1A", irac_ign_ids)
            self.assertNotIn("R1B", irac_ign_ids)

            # 2. Law mode false-positive fixes:
            # (a) R1A with explicit legal reasoning in same paragraph -> WARN, not BLOCK
            # (b) R4A same-case procedural history across 4 instances -> WARN, not BLOCK
            # (c) Case-study colon heading "案例一：..." -> exempt from R8D BLOCK
            law_edge = (
                "## 壹、緒論\n"
                "本文檢討演算法派單之勞動從屬性認定標準。\n\n"
                "## 貳、案例一：平台外送員歷審裁判評析\n"
                "演算法派單未必構成僱傭關係。理由在於依勞動基準法第2條第6款規定，仍須綜合檢視人格、經濟與組織從屬性，法院認為單純時間彈性尚難逕予認定。\n\n"
                "本案歷審經過如下：一審臺灣臺北地方法院109年度勞訴字第10號判決駁回原告之訴，二審臺灣高等法院110年度勞上字第20號判決維持原判，三審最高法院111年度台上字第30號裁定發回更審，更一審臺灣高等法院112年度勞上更一字第4號判決始改認成立僱傭關係。\n\n"
                "本文認為，更一審判決正確回歸演算法停權懲戒對勞務自主權之實質拘束，較一審形式認定更具說服力。\n\n"
                "## 參、結論\n"
                "司法實務審查平台從屬性應聚焦演算法懲戒與定價控制，以落實勞動基準法第2條保護意旨。\n"
            )
            p_law = t / "law_edge.md"
            p_law.write_text(law_edge, encoding="utf-8")
            c_le, out_le, err_le = run_cli("paper", str(p_law), "--profile", "law", "--json")
            self.assertEqual(c_le, 0, msg=f"Law false-positive edge cases must not BLOCK: {out_le}\n{err_le}")
            le_findings = json.loads(out_le)["findings"]
            self.assertEqual([f for f in le_findings if f["severity"] == "BLOCK"], [])
            le_warns = {f["rule_id"] for f in le_findings if f["severity"] == "WARN"}
            self.assertIn("R1A", le_warns)
            self.assertIn("R4A", le_warns)

            # (d) R7A footnote secondary citation for German law in .docx -> WARN, not BLOCK
            p_fn_r7 = t / "footnote_r7.docx"
            ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            with zipfile.ZipFile(p_fn_r7, "w") as zf:
                zf.writestr(
                    "word/styles.xml",
                    f'<w:styles xmlns:w="{ns}"><w:style w:type="paragraph" w:styleId="1"><w:name w:val="heading 1"/></w:style></w:styles>',
                )
                zf.writestr(
                    "word/document.xml",
                    f'<w:document xmlns:w="{ns}"><w:body>'
                    '<w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>壹、實務與學說檢討</w:t></w:r></w:p>'
                    '<w:p><w:r><w:t>我國刑法客觀歸責理論源自德國法之危險實現概念，本文認為實務引用時仍應回到我國刑法第15條構成要件檢驗。</w:t></w:r></w:p>'
                    "</w:body></w:document>",
                )
                zf.writestr(
                    "word/footnotes.xml",
                    f'<w:footnotes xmlns:w="{ns}"><w:footnote w:id="1">'
                    '<w:p><w:r><w:t>德國法此項見解轉引自林鈺雄著，《新刑法總則》，2023年，頁180。</w:t></w:r></w:p>'
                    "</w:footnote></w:footnotes>",
                )
            c_fn, out_fn, err_fn = run_cli("paper", str(p_fn_r7), "--readable-langs", "zh,en", "--json")
            self.assertEqual(c_fn, 0, msg=f"Footnote secondary attribution should WARN R7A, not BLOCK: {out_fn}\n{err_fn}")
            fn_warns = {f["rule_id"] for f in json.loads(out_fn)["findings"] if f["severity"] == "WARN"}
            self.assertIn("R7A", fn_warns)

            # (e) Slides: verbatim quoted statute in 「...」 exempt from R5B + '未來展望與改革建議' recognized as conclusion
            paper_for_slide = t / "statute_paper.md"
            paper_for_slide.write_text(
                "## 壹、法條分析\n"
                "依民法第184條第1項前段規定：「因故意或過失，不法侵害他人之權利者，負損害賠償責任。故意以背於善良風俗之方法，加損害於他人者亦同。」"
                "本文認為演算法損害亦應檢視主觀歸責要件。\n",
                encoding="utf-8",
            )
            slide_quote = t / "quote_slide.md"
            slide_quote.write_text(
                "# 侵權責任要件評析\n- 課程報告｜15 分鐘\n<!-- notes: 開場。 -->\n\n---\n\n"
                "## 研究架構與大綱\n- 1. 爭點\n- 2. 條文分析\n- 3. 展望\n<!-- notes: 介紹架構。 -->\n\n---\n\n"
                "## 核心條文分析\n"
                "- 民法第184條第1項前段：「因故意或過失，不法侵害他人之權利者，負損害賠償責任。故意以背於善良風俗之方法，加損害於他人者亦同。」\n"
                "- 爭點：AI 自主決策如何認定過失\n"
                "<!-- notes: 投影核心條文原文並口頭說明爭點。 -->\n\n---\n\n"
                "## 實務審查標準\n- 預見可能性與結果避免義務\n- 舉證責任分配\n<!-- notes: 說明審查標準。 -->\n\n---\n\n"
                "## 未來展望與改革建議\n- 增訂高風險系統無過失責任\n- 建立事故紀錄保存義務\n<!-- notes: 收束展望與具體建議。 -->\n",
                encoding="utf-8",
            )
            c_sq, out_sq, err_sq = run_cli(
                "slides", str(slide_quote), "--minutes", "15", "--paper", str(paper_for_slide), "--json"
            )
            self.assertEqual(c_sq, 0, msg=f"Quoted statute and '未來展望與改革建議' slide must PASS: {out_sq}\n{err_sq}")
            sq_data = json.loads(out_sq)
            self.assertEqual(sq_data["stats"]["conclusion_slides"], 1, msg=sq_data["stats"])
            self.assertNotIn("R5B", {f["rule_id"] for f in sq_data["findings"]})

            # 3. `citations` subcommand extracts authorities, statutes, bib entries, URLs & foreign jurisdictions
            c_cit, out_cit, err_cit = run_cli("citations", str(p_law), "--json")
            self.assertEqual(c_cit, 0, msg=f"citations subcommand failed: {err_cit}")
            cit_data = json.loads(out_cit)
            self.assertEqual(cit_data["mode"], "citations")
            self.assertGreaterEqual(len(cit_data["authorities"]), 4, msg=cit_data)
            statute_names = [s["statute"] for s in cit_data["statutes"]]
            self.assertTrue(any("勞動基準法第2條" in s for s in statute_names), msg=statute_names)

            c_cit2, out_cit2, err_cit2 = run_cli("citations", str(p_soc), "--json")
            self.assertEqual(c_cit2, 0, msg=err_cit2)
            cit2 = json.loads(out_cit2)
            self.assertEqual(len(cit2["urls"]), 1, msg=cit2)
            self.assertFalse(cit2["urls"][0]["has_access_date"])
            self.assertGreaterEqual(len(cit2["bibliography"]), 1, msg=cit2)

            # Text output of citations renders cleanly
            c_cit_txt, out_cit_txt, err_cit_txt = run_cli("citations", str(p_fn_r7))
            self.assertEqual(c_cit_txt, 0, msg=err_cit_txt)
            self.assertIn("TW Academic Report Gate (citations)", out_cit_txt)
            self.assertIn("刑法第15條", out_cit_txt)

    def test_stress_136_realworld_regressions(self) -> None:
        """Regression guard for all 6 real-world false positives proven on 136 Taiwan legal/social docs."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)

            # 1. R8D exempts formal metadata headings ("一、題目：..."), statute headings ("第一條：目標"), and trailing lead-in colons
            # 2. R9A exempts future policy target years (2030/2050) in body prose, while still blocking future bib years
            # 3. R2A exempts mid-sentence problem statements & concessive clauses ("仍有待進一步觀察，本文試以...", "雖未必代表...但亦是...")
            # 4. R4C recognizes policy/objective analysis verbs ("建議主管機關", "爰建議", "癥結在於") on >=4 body paras
            ly_style = t / "ly_realworld.md"
            ly_style.write_text(
                "# 氣候調適與國民法官制度研析\n\n"
                "## 一、題目：法國運動政策與氣候變遷調適整合機制之研析\n\n"
                "### 第一條：目標\n"
                "法國體育部於 2024 年公布「第一期國家運動氣候變遷調適計畫（2024-2030 年）」。"
                "本計畫邀集各大學專家研商，預計於 2026 年完成 50% 培訓，2030 年達 100%。\n\n"
                "### 二、問題爭點\n"
                "制度施行至今，國民法官是否發揮實質作用，仍有待進一步觀察，本文試以施行數據檢驗並提出建議。"
                "此外，處罰輕重未必反映實際風險，而係取決於所適用之條文，其根源在於法律定性尚有疑義。\n\n"
                "實務見解指出相關裁罰標準分歧，學說上亦對依氣候變遷因應法第18條規定之授權範圍多所討論。\n\n"
                "另依緊急應變法第5條與食安法第8條第1項，規範核心癥結在於主管機關權責分散，"
                "評議過程之保密與觀察方式本法第85條與本法第5條及該法第1條亦僅作原則宣示，"
                "另氣候變遷因應法第18條與屬醫材法第19條第2項均待整合，爰建議主管機關評估修正相關子法並明定分級裁罰基準。\n\n"
                "### 三、依據上述說明檢討結論：\n"
                "綜合研析，應於專法明定分級裁罰標準以回應實務需求。\n",
                encoding="utf-8",
            )
            c1, out1, err1 = run_cli("paper", str(ly_style), "--profile", "law", "--json")
            self.assertEqual(c1, 0, msg=f"LY-style real-world legal report must PASS with 0 BLOCKs: {out1}\n{err1}")
            d1 = json.loads(out1)
            b1 = [f for f in d1["findings"] if f["severity"] == "BLOCK"]
            self.assertEqual(b1, [], msg=f"Unexpected BLOCKs: {b1}")
            self.assertGreaterEqual(d1["stats"]["body_paragraphs"], 4, msg=d1["stats"])
            self.assertGreaterEqual(d1["stats"]["analysis_paragraphs"], 1, msg=d1["stats"])

            # R9A must STILL BLOCK an actual future publication year in references!
            fake_future_ref = t / "fake_future_ref.md"
            fake_future_ref.write_text(
                "## 壹、緒論\n本文探討氣候法制。\n\n"
                "## 參考文獻\n王大明（2035）。〈未來氣候法論〉，《月旦法學雜誌》，第999期，頁1-20。\n",
                encoding="utf-8",
            )
            c_ff, out_ff, _ = run_cli("paper", str(fake_future_ref), "--json")
            self.assertEqual(c_ff, 1, msg=out_ff)
            self.assertIn("R9A", {f["rule_id"] for f in json.loads(out_ff)["findings"] if f["severity"] == "BLOCK"})

            # 5. R3A must NOT block non-comparative descriptive "各具特色" and R2A must NOT block concessive "雖未必代表...但亦是..."
            #    and R4C must NOT block long social essay with only 2/10 incidental statute/citation paragraphs
            soc_real = t / "soc_realworld.md"
            filler_paras = "\n\n".join(
                f"第{i}段田野訪談紀錄描述台灣地方跑團成員週末晨跑與社群互動的日常實踐脈絡，呈現身體經驗與地方空間的連結。"
                for i in range(1, 9)
            )
            soc_real.write_text(
                "# 跑步的運動社會學分析\n\n"
                "## 壹、運動社群實踐\n"
                "每個人跑起來的機緣迥異，因此形塑出形形色色、各具特色的跑步自我。有競技選手，也有休閒跑者。\n\n"
                "上述轉變，雖未必代表地方政治生態將立即翻轉，但亦是觀察公民參與的重要指標，值得留意。\n\n"
                "依國民體育法第44條規定，地方政府應推動全民運動；學者亦曾依相關條文探討公共空間配置。\n\n"
                "另外，實務見解指出公園使用管理須兼顧不同族群權益。\n\n"
                f"{filler_paras}\n",
                encoding="utf-8",
            )
            c2, out2, err2 = run_cli("paper", str(soc_real), "--profile", "social", "--json")
            self.assertEqual(c2, 0, msg=f"Real social-science patterns must PASS: {out2}\n{err2}")
            b2 = [f for f in json.loads(out2)["findings"] if f["severity"] == "BLOCK"]
            self.assertEqual(b2, [], msg=f"Unexpected social BLOCKs: {b2}")

            # 6. `citations` filters anaphoric stubs (本法/該法/同法/...本法), trims single-char prefixes (另/屬), and keeps 緊急應變法 intact
            c_cit, out_cit, err_cit = run_cli("citations", str(ly_style), "--json")
            self.assertEqual(c_cit, 0, msg=err_cit)
            statutes = [s["statute"] for s in json.loads(out_cit)["statutes"]]
            self.assertIn("氣候變遷因應法第18條", statutes, msg=statutes)
            self.assertIn("食安法第8條第1項", statutes, msg=statutes)
            self.assertIn("醫材法第19條第2項", statutes, msg=statutes)
            self.assertIn("緊急應變法第5條", statutes, msg=statutes)
            for bad in (
                "本法第5條",
                "該法第1條",
                "評議過程之保密與觀察方式本法第85條",
                "變法第5條",
                "另氣候變遷因應法第18條",
                "屬醫材法第19條第2項",
            ):
                self.assertNotIn(bad, statutes, msg=f"Dirty/anaphoric statute leaked: {statutes}")

    def test_warn_rules_r1b_r2b_r3b_and_coverage_branches(self) -> None:
        """Cover R1B/R2B/R3B/R4C-WARN, statute fallback, and R9A distant-cue body year branch."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            p = t / "warn_and_branch.md"
            p.write_text(
                "# 平台監理與創新法制分析\n\n"
                "## 壹、實務與學說檢討\n"
                # R1B: short bare assertion (<=18 chars, no comma, >=3 sentences) + R2B: hedge opener with concrete scope anchor
                "演算法監理勢在必行。各國近年持續修正數位服務規範以回應市場變化。實務運作亦逐步建立合規審查機制。"
                "不過，依現行行政程序法第9條之規定，該結論僅及於高風險系統要件，尚難一概而論。\n\n"
                # R3B (paired contrast + concrete anchor) + R3B (unanchored degree hedge in next para)
                "比較台美制度時，兩國的制度設計不同；相較於我國採事後裁罰構成要件，美國則偏重事前揭露門檻。\n\n"
                "此一現象在一定程度上反映產業生態轉變，值得後續持續觀察。\n\n"
                # 5 summary paras + 1 analysis para (6 body paras total -> analysis ratio 1/6 = 17% < 20% -> R4C WARN)
                "實務見解認為平台應負善良管理人注意義務。\n\n"
                "學說上對責任分配分為多數說與少數說，各依不同理論基礎展開討論。\n\n"
                "最高法院110年度台上字第100號判決亦曾針對交易安全義務提出說明。\n\n"
                "最高法院111年度台上字第200號判決進一步討論平台揭露資訊之範圍。\n\n"
                # R9A distant-cue branch: academic cue ('大學') > 35 chars away from future year (2030年)
                "本節先回顧各大專校院與大學既有討論背景，再檢視相關產業轉型藍圖與淨零路徑規劃之長期影響，該藍圖排定（2030年）起分階段落實。"
                "產業創新條例第10條提供研發補助法源，本文認為主管機關應同步強化法遵稽核。\n",
                encoding="utf-8",
            )
            c, out, err = run_cli("paper", str(p), "--profile", "law", "--json")
            self.assertEqual(c, 0, msg=f"WARN-only document should PASS with 0 BLOCKs: {out}\n{err}")
            data = json.loads(out)
            blocks = [f for f in data["findings"] if f["severity"] == "BLOCK"]
            warns = {f["rule_id"] for f in data["findings"] if f["severity"] == "WARN"}
            self.assertEqual(blocks, [], msg=f"Unexpected BLOCKs: {blocks}")
            # Precondition assertions to prevent false-green passes
            self.assertGreaterEqual(data["stats"]["body_paragraphs"], 6, msg=data["stats"])
            self.assertGreaterEqual(data["stats"]["summary_or_authority_paragraphs"], 4, msg=data["stats"])
            self.assertEqual(data["stats"]["analysis_paragraphs"], 1, msg=data["stats"])
            for expected_warn in ("R1B", "R2B", "R3B", "R4C"):
                self.assertIn(expected_warn, warns, msg=f"Missing {expected_warn} in {warns}")

            # Verify statute fallback branch (unlisted law name without clause prefix)
            c_cit, out_cit, err_cit = run_cli("citations", str(p), "--json")
            self.assertEqual(c_cit, 0, msg=err_cit)
            statutes = [s["statute"] for s in json.loads(out_cit)["statutes"]]
            self.assertIn("產業創新條例第10條", statutes, msg=statutes)


class PdfInputTests(unittest.TestCase):
    def setUp(self) -> None:
        sys.path.insert(0, str(SCRIPT_PATH.parent))
        import verify_report as vr

        self.vr = vr

    def test_reflow_joins_wrapped_lines_and_drops_page_numbers(self) -> None:
        raw = (
            "壹、緒論\n"
            "本文探討個人資料保護法第二十條之目的外利用，並檢討行政機關\n"
            "之合理利用範圍與比例原則審查標準。\n"
            "\n"
            "- 3 -\n"
            "\f貳、本文\n"
            "● 第一點說明。\n"
            "第 2 頁\n"
        )
        out = self.vr.reflow_pdf_text(raw)
        self.assertIn("本文探討個人資料保護法第二十條之目的外利用，並檢討行政機關之合理利用範圍", out)
        self.assertNotIn("- 3 -", out)
        self.assertNotIn("第 2 頁", out)
        self.assertIn("- 第一點說明。", out)
        doc = self.vr.load_paper_text(out)
        self.assertEqual([h.title for h in doc.headings], ["壹、緒論", "貳、本文"])

    def test_load_paper_pdf_routes_and_rejects_scanned(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "r.pdf"
            pdf.write_bytes(b"%PDF-1.4")
            body = "壹、緒論\n" + "本研究分析刑法第三百二十條竊盜罪之構成要件與實務見解。\n" * 5
            with mock.patch.object(self.vr, "extract_pdf_text", return_value=body):
                doc = self.vr.load_paper(pdf)
            self.assertTrue(doc.paragraphs)
            with mock.patch.object(self.vr, "extract_pdf_text", return_value="\f\f"):
                with self.assertRaises(ValueError):
                    self.vr.load_paper(pdf)

    def test_extract_without_tools_gives_install_hint(self) -> None:
        from unittest import mock

        def no_mod(name, *a, **k):
            raise ImportError(name)

        with mock.patch("shutil.which", return_value=None), mock.patch("importlib.import_module", no_mod):
            with self.assertRaises(ValueError) as cm:
                self.vr.extract_pdf_text(Path("x.pdf"))
        self.assertIn("poppler", str(cm.exception))
        self.assertIn(".txt", str(cm.exception))

    def test_extract_falls_back_to_pypdf2_then_pdfplumber(self) -> None:
        from unittest import mock
        import types

        page = mock.Mock()
        page.extract_text.return_value = "頁"
        legacy = types.ModuleType("PyPDF2")
        legacy.PdfReader = lambda _p: mock.Mock(pages=[page])
        plumber = types.ModuleType("pdfplumber")
        ctx = mock.MagicMock()
        ctx.__enter__.return_value = mock.Mock(pages=[page, page])
        plumber.open = lambda _p: ctx

        def only(avail):
            def imp(name, *a, **k):
                if name in avail:
                    return avail[name]
                raise ImportError(name)
            return imp

        with mock.patch("shutil.which", return_value=None):
            with mock.patch("importlib.import_module", only({"PyPDF2": legacy})):
                self.assertEqual(self.vr.extract_pdf_text(Path("x.pdf")), "頁")
            with mock.patch("importlib.import_module", only({"pdfplumber": plumber})):
                self.assertEqual(self.vr.extract_pdf_text(Path("x.pdf")), "頁\f頁")

    def test_extract_pdftotext_and_pypdf_paths(self) -> None:
        from unittest import mock
        import types

        ok = mock.Mock(returncode=0, stdout="報告 English text".encode(), stderr=b"")
        bad = mock.Mock(returncode=1, stdout=b"", stderr=b"boom")
        with mock.patch("shutil.which", return_value="/usr/bin/pdftotext"):
            with mock.patch("subprocess.run", return_value=ok):
                self.assertEqual(self.vr.extract_pdf_text(Path("x.pdf")), "報告 English text")
            with mock.patch("subprocess.run", return_value=bad):
                with self.assertRaises(ValueError):
                    self.vr.extract_pdf_text(Path("x.pdf"))
        page = mock.Mock()
        page.extract_text.return_value = "第一頁"
        fake = types.ModuleType("pypdf")
        fake.PdfReader = lambda _p: mock.Mock(pages=[page, page])
        with mock.patch("shutil.which", return_value=None), mock.patch.dict(sys.modules, {"pypdf": fake}):
            self.assertEqual(self.vr.extract_pdf_text(Path("x.pdf")), "第一頁\f第一頁")

    def test_reflow_joins_latin_with_space_and_rejects_unknown_suffix(self) -> None:
        out = self.vr.reflow_pdf_text("GDPR Article\n17 applies here and continues on line two.")
        self.assertIn("GDPR Article 17", out)
        with self.assertRaises(ValueError):
            self.vr.load_paper(Path("x.rtf"))

    def test_r8d_figure_table_abstract_exemptions_and_ai_warn(self) -> None:
        exempt_headings = [
            "圖1：各年度案件統計",
            "圖 1-2：流程對照",
            "圖一: 系統架構",
            "表2：各國法制比較",
            "附圖一：審查流程",
            "附表二: 裁判整理",
            "摘要：本文檢討個人資料保護法之適用範圍",
            "關鍵詞：個人資料、比例原則",
            "關鍵字: 平台勞工、從屬性",
        ]
        ai_headings = [
            "貳、人工智慧監管：挑戰與對策",
            "圖利罪：構成要件之檢討",
            "表見代理：要件與效果",
            "關鍵爭點：演算法透明義務",
        ]
        exempt_md = "# 測試報告\n\n" + "\n\n".join(
            f"## {h}\n本段說明該部分之制度背景與具體條文分析，並說明本文之檢討立場。"
            for h in exempt_headings
        )
        doc_ok = self.vr.load_paper_text(exempt_md)
        # Precondition: every exempt heading actually entered doc.headings and contains a colon
        self.assertEqual([h.title for h in doc_ok.headings], exempt_headings)
        for h in doc_ok.headings:
            self.assertTrue(
                self.vr.R8_HEADING_COLON_RE.search(h.title),
                msg=f"Precondition failed: heading should contain colon: {h.title}",
            )
        findings_ok, _ = self.vr.audit_paper(doc_ok, {"zh", "en"}, set(), profile="law")
        r8d_ok = [f for f in findings_ok if f.rule_id == "R8D"]
        self.assertEqual(r8d_ok, [], msg=f"Legitimate captions/abstract should not trigger R8D: {r8d_ok}")

        ai_md = "# 測試報告\n\n" + "\n\n".join(
            f"## {h}\n本段說明相關規範爭議與本文之檢討理由。"
            for h in ai_headings
        )
        doc_bad = self.vr.load_paper_text(ai_md)
        self.assertEqual([h.title for h in doc_bad.headings], ai_headings)
        findings_bad, _ = self.vr.audit_paper(doc_bad, {"zh", "en"}, set(), profile="law")
        r8d_warn = [f for f in findings_bad if f.rule_id == "R8D" and f.severity == "WARN"]
        r8d_block = [f for f in findings_bad if f.rule_id == "R8D" and f.severity == "BLOCK"]
        self.assertEqual(r8d_block, [], msg=f"R8D should not BLOCK under calibrated law profile: {r8d_block}")
        self.assertEqual(
            [f.excerpt for f in r8d_warn],
            ai_headings,
            msg=f"Non-exempt colon headings and near-misses must still WARN under law profile: {r8d_warn}",
        )

    def test_doctor_pdf_backend_reporting(self) -> None:
        import contextlib
        import io
        from unittest import mock

        def run_doc() -> tuple[int, str]:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = self.vr.run_doctor()
            return code, buf.getvalue()

        # Case 1: pdftotext + pypdf available
        with mock.patch("shutil.which", return_value="/usr/bin/pdftotext"), mock.patch(
            "importlib.util.find_spec",
            side_effect=lambda name: object() if name == "pypdf" else None,
        ):
            code, out = run_doc()
        self.assertEqual(code, 0)
        self.assertIn("[OK] pdf_backend: pdftotext, pypdf", out)
        self.assertIn("Status: READY", out)

        # Case 2: fallback Python backends only (PyPDF2 + pdfplumber)
        with mock.patch("shutil.which", return_value=None), mock.patch(
            "importlib.util.find_spec",
            side_effect=lambda name: object() if name in {"PyPDF2", "pdfplumber"} else None,
        ):
            code, out = run_doc()
        self.assertEqual(code, 0)
        self.assertIn("[OK] pdf_backend: PyPDF2, pdfplumber", out)
        self.assertIn("Status: READY", out)

        # Case 3: no PDF backend installed -> [INFO] hint, still READY with exit code 0
        with mock.patch("shutil.which", return_value=None), mock.patch(
            "importlib.util.find_spec", return_value=None
        ):
            code, out = run_doc()
        self.assertEqual(code, 0)
        self.assertIn("[INFO] pdf_backend: none", out)
        self.assertIn(".txt/.docx", out)
        self.assertNotIn("[FAIL]", out)
        self.assertIn("Status: READY", out)

    def test_reflow_strips_repeated_pdf_headers_and_footers(self) -> None:
        raw = (
            "台灣法學評論 1\n"
            "壹、緒論\n"
            "本文檢討個人資料保護法第20條之目的外利用，並分析行政機關\n"
            "國立臺灣大學法律學院期中報告\n"
            "- 1 -\n"
            "\f台灣法學評論 2\n"
            "之合理利用範圍與比例原則審查基準。\n"
            "國立臺灣大學法律學院期中報告\n"
            "- 2 -\n"
            "\f台灣法學評論 3\n"
            "貳、本文\n"
            "實務見解認為應衡酌蒐集目的與公益關聯，避免過度侵害資訊隱私。\n"
            "國立臺灣大學法律學院期中報告\n"
            "- 3 -\n"
            "\f台灣法學評論 4\n"
            "參、結論\n"
            "綜合以上分析，應強化目的外利用之事前評估與事後救濟機制。\n"
            "國立臺灣大學法律學院期中報告\n"
            "- 4 -\n\f"
        )
        out = self.vr.reflow_pdf_text(raw)
        self.assertNotIn("台灣法學評論", out)
        self.assertNotIn("國立臺灣大學法律學院期中報告", out)
        self.assertIn("並分析行政機關之合理利用範圍與比例原則審查基準。", out)
        doc = self.vr.load_paper_text(out)
        self.assertEqual([h.title for h in doc.headings], ["壹、緒論", "貳、本文", "參、結論"])

        # Anti-false-positive: unique first/last lines across 4 pages must NOT be stripped
        unique_pages = "\f".join(
            f"第{i}頁獨立首句說明規範背景。\n第{i}頁獨立尾句呈現分析結果。" for i in range(1, 5)
        )
        out_unique = self.vr.reflow_pdf_text(unique_pages)
        for i in range(1, 5):
            self.assertIn(f"第{i}頁獨立首句說明規範背景。", out_unique)
            self.assertIn(f"第{i}頁獨立尾句呈現分析結果。", out_unique)

        # Anti-false-positive: <3 pages must NOT strip matching lines
        two_pages = "固定抬頭\n第一段內容說明。\n\f固定抬頭\n第二段內容說明。"
        self.assertIn("固定抬頭", self.vr.reflow_pdf_text(two_pages))

    def test_pdf_slides_audit_and_drill_end_to_end(self) -> None:
        import contextlib
        import io
        from unittest import mock

        def run_inproc(*argv: str) -> tuple[int, str, str]:
            out_buf, err_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                code = self.vr.main(list(argv))
            return code, out_buf.getvalue(), err_buf.getvalue()

        good_slides_pdf_text = "\f".join(
            [
                "外送員勞動身分認定研究\n報告人：研究生\n2025 法學專題簡報\n1 / 6",
                "研究架構與時間分配\n● 問題意識與背景（3分鐘）\n- 核心爭點與實務評析（12分鐘）\n● 結論與修法建議（5分鐘）\n2025 法學專題簡報\n2 / 6",
                "研究背景與立法沿革\n● 零工經濟興起與派單演算法\n● 現行勞動基準法適用爭議\n2025 法學專題簡報\n3 / 6",
                "核心爭點：演算法控制是否構成從屬性\n● 人格從屬性：派單與停權懲戒\n● 經濟從屬性：單方定價與抽成\n2025 法學專題簡報\n4 / 6",
                "實務見解評析與比較法\n● 法院過分著重上線時段形式彈性\n● 英國法分層保障模式參考價值\n2025 法學專題簡報\n5 / 6",
                "結論與建議\n● 納入演算法控制作為從屬性審查指標\n● 訂定平台工作者最低職災與申訴保障\n2025 法學專題簡報\n6 / 6",
                "",  # trailing form-feed like real pdftotext output
            ]
        )

        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            deck_pdf = t / "deck.pdf"
            deck_pdf.write_bytes(b"%PDF-1.4")
            report_md = t / "report.md"
            report_md.write_text(GOOD_PAPER_MD, encoding="utf-8")

            with mock.patch.object(self.vr, "extract_pdf_text", return_value=good_slides_pdf_text):
                # 1. slides --json: PASS with R5C skipped & notes_supported=False & footer stripped
                c_json, out_json, err_json = run_inproc("slides", str(deck_pdf), "--minutes", "20", "--json")
                self.assertEqual(c_json, 0, msg=f"{out_json}\n{err_json}")
                data = json.loads(out_json)
                self.assertEqual(data["status"], "PASS")
                self.assertEqual(data["stats"]["total_slides"], 6)
                self.assertFalse(data["stats"]["notes_supported"])
                self.assertNotIn("R5C", {f["rule_id"] for f in data["findings"]})
                loaded = self.vr.load_slides(deck_pdf)
                self.assertTrue(all("2025 法學專題簡報" not in s.body_text for s in loaded))

                # 2. slides text output shows explicit PDF notes notice
                c_txt, out_txt, _ = run_inproc("slides", str(deck_pdf), "--minutes", "20")
                self.assertEqual(c_txt, 0)
                self.assertIn("PDF 不含備忘稿欄位，略過 R5C", out_txt)

                # 3. drill report.md --slides deck.pdf
                c_d1, out_d1, _ = run_inproc("drill", str(report_md), "--slides", str(deck_pdf), "--json")
                self.assertEqual(c_d1, 0)
                d1 = json.loads(out_d1)
                self.assertTrue(d1["cited_authorities"])
                self.assertEqual(d1["slide_hotspots"]["total_slides"], 6)

                # 4. drill deck.pdf --paper report.md (primary file is PDF slides)
                c_d2, out_d2, _ = run_inproc("drill", str(deck_pdf), "--paper", str(report_md), "--json")
                self.assertEqual(c_d2, 0)
                d2 = json.loads(out_d2)
                self.assertTrue(d2["cited_authorities"])
                self.assertEqual(d2["slide_hotspots"]["total_slides"], 6)

                # 5. drill deck.pdf standalone -> auto-detected as PDF slides
                c_d3, out_d3, _ = run_inproc("drill", str(deck_pdf), "--json")
                self.assertEqual(c_d3, 0)
                d3 = json.loads(out_d3)
                self.assertEqual(d3["slide_hotspots"]["total_slides"], 6)

            # 6. drill dense multi-page report.pdf standalone -> must stay routed as paper, NOT slides
            dense_report_pdf = t / "report.pdf"
            dense_report_pdf.write_bytes(b"%PDF-1.4")
            dense_page = (
                "依最高法院 112 年度台上字第 999 號判決意旨，演算法派單與停權機制涉及人格從屬性與經濟從屬性之綜合判斷，"
                "實務審查上不應僅以工作時段是否具形式彈性作為唯一否定依據，仍須檢視平台單方定價與懲戒權限之實質控制程度。"
                * 3
            )
            dense_text = f"壹、緒論\n{dense_page}\f貳、本文\n{dense_page}\f參、結論\n{dense_page}\f"
            with mock.patch.object(self.vr, "extract_pdf_text", return_value=dense_text):
                c_d4, out_d4, _ = run_inproc("drill", str(dense_report_pdf), "--json")
                self.assertEqual(c_d4, 0)
                d4 = json.loads(out_d4)
                self.assertEqual(d4["slide_hotspots"], {})
                self.assertTrue(d4["cited_authorities"])

            # 7. _looks_like_pdf_slides returns False for non-PDF and <3 page PDF
            self.assertFalse(self.vr._looks_like_pdf_slides(report_md))
            with mock.patch.object(self.vr, "extract_pdf_text", return_value="第一頁\f第二頁"):
                self.assertFalse(self.vr._looks_like_pdf_slides(deck_pdf))

            # 8. PDF slides + --paper catches verbatim copy-paste (R5B BLOCK)
            copied_pdf_text = "\f".join(
                [
                    "外送員勞動身分認定研究\n報告人：研究生",
                    "研究架構\n● 問題意識與核心爭點",
                    "核心爭點\n隨著外送平台以演算法進行自動派單、動態計酬與評分停權，我國實務對於外送員究屬勞動基準法第2條第6款之勞工抑或民法承攬人，各級法院與行政機關見解歧異甚鉅。",
                    "結論與建議\n● 專法保障",
                ]
            )
            with mock.patch.object(self.vr, "extract_pdf_text", return_value=copied_pdf_text):
                c_r5b, out_r5b, _ = run_inproc(
                    "slides", str(deck_pdf), "--minutes", "20", "--paper", str(report_md), "--json"
                )
                self.assertEqual(c_r5b, 1, msg=out_r5b)
                r5b_blocks = {
                    f["rule_id"] for f in json.loads(out_r5b)["findings"] if f["severity"] == "BLOCK"
                }
                self.assertIn("R5B", r5b_blocks)

            # 9. Scanned image-only PDF slides & unsupported slide suffix raise ValueError
            with mock.patch.object(self.vr, "extract_pdf_text", return_value="\f\f"):
                with self.assertRaises(ValueError) as cm:
                    self.vr.load_slides(deck_pdf)
                self.assertIn("純圖片", str(cm.exception))
            with self.assertRaises(ValueError):
                self.vr.load_slides(Path("deck.key"))

    def test_docx_tables_in_citations_and_r7_without_prose_false_positives(self) -> None:
        blocks = [
            ("Title", "平台工作者分層保障之比較法研究", False),
            ("Heading1", "壹、緒論", False),
            (
                None,
                "之所以選擇英國法作為比較對象，係因英國法於二元勞雇分類外建立分層保障制度，有助對照我國實務適用困境。",
                False,
            ),
            ("Heading1", "貳、我國實務與英國法比較分析", False),
            (
                None,
                "我國實務判斷外送員是否具備從屬性時，常陷入全有或全無之保障斷層。反觀英國法就親自給付勞務且非獨立商業者給予基礎工資與休假保障，本文認為英國法此種分層設計值得我國立法參酌。",
                False,
            ),
            (
                None,
                "綜合上述實務脈絡與英國法對照，本文主張應以演算法實質控制程度作為核心審查指標，而非僅看形式上線彈性。",
                False,
            ),
            ("Heading1", "參、結論", False),
            (
                None,
                "回顧全文分析，我國應於專法明定平台工作者之職災保險與停權申訴程序，以填補現行保障真空。",
                False,
            ),
        ]
        tables = [
            [
                ["比較項目", "我國法與裁判", "外國法原文條文", "參考來源"],
                [
                    "勞工定義",
                    "勞動基準法第2條\n最高法院 111 年度台上字第 5678 號判決",
                    "Employment Rights Act 1996, s. 230(3)\nUber BV v. Aslam [2021] UKSC 5",
                    "https://www.legislation.gov.uk/ukpga/1996/18/section/230（最後瀏覽日：2025/05/01）",
                ],
                [
                    "表格內正文規則反例",
                    "總而言之，本案司法實踐仍有待進一步觀察。",
                    "BGB § 823",
                    "https://example.org/missing-date",
                ],
            ]
        ]

        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            no_tbl = t / "no_table.docx"
            with_tbl = t / "with_table.docx"
            build_minimal_docx(no_tbl, blocks)
            build_minimal_docx(with_tbl, blocks, tables=tables)

            # Precondition: without the table, UK law has >=3 mentions and NO original anchor -> R7C WARN fires
            doc_base = self.vr.load_paper(no_tbl)
            findings_base, _ = self.vr.audit_paper(doc_base, {"zh", "en"}, set(), profile="law")
            self.assertIn(
                "R7C",
                {f.rule_id for f in findings_base},
                msg=f"Precondition failed: baseline docx without table should trigger R7C: {findings_base}",
            )

            # With table: R7C is resolved by table's English anchors, AND prose rules (R1/R2/R8) do NOT fire on table cells
            doc_tbl = self.vr.load_paper(with_tbl)
            self.assertEqual(len(doc_tbl.table_texts), 1)
            findings_tbl, _ = self.vr.audit_paper(doc_tbl, {"zh", "en"}, set(), profile="law")
            rule_ids_tbl = {f.rule_id for f in findings_tbl}
            self.assertNotIn("R7C", rule_ids_tbl, msg=f"Table original anchor should satisfy R7C: {findings_tbl}")
            for forbidden in ("R1A", "R2A", "R8A", "R8B"):
                self.assertNotIn(
                    forbidden,
                    rule_ids_tbl,
                    msg=f"Prose rule {forbidden} must not fire on DOCX table cells: {findings_tbl}",
                )

            # citations extracts authority, TW/foreign statutes, per-row URL access dates, and R7 anchor from table
            inv = self.vr.extract_citations_inventory(doc_tbl)
            auths = {a["authority"]: a["location"] for a in inv["authorities"]}
            self.assertEqual(auths.get("最高法院 111 年度台上字第 5678 號判決"), "表格 #1")
            statutes = {s["statute"]: s["location"] for s in inv["statutes"]}
            self.assertEqual(statutes.get("勞動基準法第2條"), "表格 #1")
            self.assertEqual(statutes.get("BGB § 823"), "表格 #1")
            urls_by_href = {u["url"]: u for u in inv["urls"]}
            self.assertTrue(urls_by_href["https://www.legislation.gov.uk/ukpga/1996/18/section/230"]["has_access_date"])
            self.assertFalse(urls_by_href["https://example.org/missing-date"]["has_access_date"])
            self.assertEqual(urls_by_href["https://example.org/missing-date"]["location"], "表格 #1")
            uk_cit = [j for j in inv["foreign_jurisdictions"] if j["jurisdiction"] == "英美／歐盟法"]
            self.assertTrue(uk_cit and uk_cit[0]["has_original_anchor"])

            # drill also reflects table original anchor
            plan = self.vr.extract_drill_targets(doc_tbl, None, 20)
            uk_drill = [j for j in plan["foreign_jurisdictions"] if j["jurisdiction"] == "英美／歐盟法"]
            self.assertTrue(uk_drill and uk_drill[0]["has_original_anchor"])

    def test_hidden_hyperlinks_docx_pdf_and_r9d_tracking_reminder(self) -> None:
        from unittest import mock
        import zlib

        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            # 1. DOCX with hidden external hyperlinks in document.xml.rels and footnotes.xml.rels
            docx_path = t / "hidden_links.docx"
            build_minimal_docx(
                docx_path,
                [
                    ("Heading1", "壹、緒論", False),
                    (None, "本文檢討個人資料保護法第20條之實務見解與公開來源。", False),
                    ("Heading1", "貳、結論", False),
                    (None, "綜合以上分析，應補強相關告知程序。", False),
                ],
            )
            doc_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                'Target="https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=B0000001&amp;utm_source=chatgpt.com" TargetMode="External"/>'
                '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                'Target="https://doi.org/10.1016/j.clsr.2024.105999" TargetMode="External"/>'
                '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                'Target="mailto:test@example.org" TargetMode="External"/>'
                "</Relationships>"
            )
            fn_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                'Target="https://example.org/footnote-hidden" TargetMode="External"/>'
                "</Relationships>"
            )
            with zipfile.ZipFile(docx_path, "a") as zf:
                zf.writestr("word/_rels/document.xml.rels", doc_rels)
                zf.writestr("word/_rels/footnotes.xml.rels", fn_rels)

            doc_dx = self.vr.load_paper(docx_path)
            self.assertEqual(len(doc_dx.hyperlinks), 3)
            inv_dx = self.vr.extract_citations_inventory(doc_dx)
            url_map = {u["url"]: u for u in inv_dx["urls"]}
            self.assertIn("https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=B0000001&utm_source=chatgpt.com", url_map)
            self.assertTrue(
                url_map["https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=B0000001&utm_source=chatgpt.com"]["has_ai_tracking"]
            )
            self.assertEqual(url_map["https://example.org/footnote-hidden"]["location"], "DOCX 註腳隱藏超連結")
            self.assertEqual([d["doi"] for d in inv_dx["dois"]], ["10.1016/j.clsr.2024.105999"])
            cit_txt = self.vr.format_citations_report(str(docx_path), inv_dx)
            self.assertIn("--- 學術 DOI ---", cit_txt)
            self.assertIn("含 AI 來源參數，請核對一手頁面", cit_txt)

            findings_dx, _ = self.vr.audit_paper(doc_dx, {"zh", "en"}, set(), profile="law")
            r9d_dx = [f for f in findings_dx if f.rule_id == "R9D"]
            self.assertEqual(len(r9d_dx), 1)
            self.assertEqual(r9d_dx[0].severity, "WARN")
            self.assertIn("不代表代寫", r9d_dx[0].message)
            self.assertIn("AI 使用揭露規定", r9d_dx[0].fix)

            # 2. PDF with literal (/URI (...)), escaped parens, hex (/URI <...>), Flate-compressed ObjStm, and non-zlib stream
            pdf_path = t / "hidden_links.pdf"
            hex_url = "https://example.org/hex-link".encode("ascii").hex().encode("ascii")
            comp_objstm = zlib.compress(b"<</S /URI /URI (https://example.org/compressed-objstm)>>")
            pdf_bytes = (
                b"%PDF-1.5\n"
                b"1 0 obj <</Type /Annot /Subtype /Link /A <</S /URI /URI (https://example.org/src?utm_source=perplexity)>> >> endobj\n"
                b"2 0 obj <</S /URI /URI (https://en.wikipedia.org/wiki/Law_\\(Taiwan\\))>> endobj\n"
                b"3 0 obj <</S /URI /URI <" + hex_url + b">>> endobj\n"
                b"4 0 obj <</Filter /FlateDecode>>\nstream\n" + comp_objstm + b"\nendstream\nendobj\n"
                b"5 0 obj\nstream\nnot-zlib-binary-bytes\nendstream\nendobj\n"
            )
            pdf_path.write_bytes(pdf_bytes)
            body_text = "壹、緒論\n" + "本文檢討個人資料保護法第二十條目的外利用與實務見解，並說明合理審查基準。\n" * 4
            with mock.patch.object(self.vr, "extract_pdf_text", return_value=body_text):
                doc_pdf = self.vr.load_paper(pdf_path)
            extracted_urls = [u for u, _ in doc_pdf.hyperlinks]
            self.assertEqual(
                extracted_urls,
                [
                    "https://example.org/src?utm_source=perplexity",
                    "https://en.wikipedia.org/wiki/Law_(Taiwan)",
                    "https://example.org/hex-link",
                    "https://example.org/compressed-objstm",
                ],
            )
            findings_pdf, _ = self.vr.audit_paper(doc_pdf, {"zh", "en"}, set(), profile="law")
            self.assertIn("R9D", {f.rule_id for f in findings_pdf if f.severity == "WARN"})

            # 3. Anti-false-positive: normal UTM params & citing OpenAI/ChatGPT official pages must NOT trigger R9D
            clean_docx = t / "clean_urls.docx"
            build_minimal_docx(
                clean_docx,
                [
                    ("Heading1", "壹、人工智慧法制資料來源", False),
                    (None, "本文參考 OpenAI 研究報告 https://openai.com/research/gpt-4 與 https://chatgpt.com 官方說明。", False),
                    (None, "另參新聞報導 https://example.org/news?utm_source=google&utm_medium=cpc（最後瀏覽日：2025/05/01）。", False),
                ],
                tables=[[["表格連結", "https://example.org/table?utm_source=newsletter"]]],
            )
            with zipfile.ZipFile(clean_docx, "a") as zf:
                zf.writestr(
                    "word/footnotes.xml",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:footnote w:id="1"><w:p><w:r><w:t>參見 https://example.org/fn?ref=homepage</w:t></w:r></w:p></w:footnote>'
                    "</w:footnotes>",
                )
            doc_clean = self.vr.load_paper(clean_docx)
            inv_clean = self.vr.extract_citations_inventory(doc_clean)
            # Precondition: URLs from body, footnote, and table were all scanned
            self.assertGreaterEqual(inv_clean["counts"]["urls"], 5)
            self.assertEqual(inv_clean["counts"]["urls_with_ai_tracking"], 0)
            findings_clean, _ = self.vr.audit_paper(doc_clean, {"zh", "en"}, set(), profile="law")
            self.assertNotIn("R9D", {f.rule_id for f in findings_clean})

            # Bodyless DOCX still returns empty PaperDoc cleanly without crashing
            empty_docx = t / "nobody.docx"
            with zipfile.ZipFile(empty_docx, "w") as zf:
                zf.writestr(
                    "word/document.xml",
                    '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
                )
            self.assertEqual(self.vr.load_paper(empty_docx).paragraphs, [])

    def test_r4_constitutional_ruling_precedent_and_doi_citations(self) -> None:
        md = (
            "# 憲法訴訟與實務見解分析\n\n"
            "## 壹、實務整理\n\n"
            "本段並列憲法法庭 112 年憲裁字第 45 號裁定、憲裁字第 12 號與最高法院 70 年台上字第 1234 號判例，"
            "另參最高法院 68 台上 321 號判例。\n\n"
            "## 參考文獻\n\n"
            "Smith, J. (2024). AI Liability. Journal of Law, 12(1), 1-20. doi: 10.1093/idpl/ipab012.\n\n"
            "Lee, K. (2023). Empirical Study (10.1038/s41586-023-06291-2) and legacy 10.1002/(SICI)1097-0258(1998)。\n\n"
            "註：樣本比例為 10.5% / 20% 並非 DOI。\n"
        )
        doc = self.vr.load_paper_text(md)
        inv = self.vr.extract_citations_inventory(doc)
        auth_names = [a["authority"] for a in inv["authorities"]]
        self.assertIn("憲法法庭 112 年憲裁字第 45 號裁定", auth_names)
        self.assertIn("憲裁字第 12 號", auth_names)
        self.assertIn("最高法院 70 年台上字第 1234 號判例", auth_names)
        self.assertIn("最高法院 68 台上 321 號判例", auth_names)

        doi_names = [d["doi"] for d in inv["dois"]]
        self.assertEqual(
            doi_names,
            [
                "10.1093/idpl/ipab012",
                "10.1038/s41586-023-06291-2",
                "10.1002/(SICI)1097-0258(1998)",
            ],
        )

        # R4A recognizes 憲裁字 + 判例 in authority-stacking paragraph
        findings, _ = self.vr.audit_paper(doc, {"zh", "en"}, set(), profile="law")
        self.assertIn("R4A", {f.rule_id for f in findings if f.severity == "BLOCK"})

    def test_r8a_expanded_terms_quotes_and_prc_context_annotation(self) -> None:
        # 1. Normal TW prose with all 6 newly added terms -> all 6 WARN without PRC context note
        bad_md = (
            "## 壹、本文\n\n"
            "本案涉及訴訟時效、過錯責任、法人代表權限與勞動合同爭議，且當事人未經授權存取數據庫內個人信息。\n"
        )
        doc_bad = self.vr.load_paper_text(bad_md)
        findings_bad, _ = self.vr.audit_paper(doc_bad, {"zh", "en"}, set(), profile="law")
        r8a_bad = [f for f in findings_bad if f.rule_id == "R8A"]
        self.assertEqual(len(r8a_bad), 6, msg=r8a_bad)
        for term in ("訴訟時效", "過錯責任", "法人代表", "合同", "數據庫", "信息"):
            self.assertTrue(any(term in f.message for f in r8a_bad), msg=f"Missing {term} in {r8a_bad}")
        self.assertTrue(all("中國大陸法制" not in f.message for f in r8a_bad))

        # 2. Anti-FP hard exclusions: 合同行為, 信息素, and quoted/book-title citations must NOT trigger R8A
        safe_md = (
            "## 壹、本文\n\n"
            "王澤鑑指出社團設立屬合同行為而非契約行為，生物學上另有信息素概念；"
            "另如《中華人民共和國合同法》條文與「訴訟時效與過錯責任」、『數據庫信息』等原文引述皆應保留原貌。\n"
        )
        doc_safe = self.vr.load_paper_text(safe_md)
        # Precondition: body paragraph entered and contains the raw substrings
        self.assertEqual(len(doc_safe.paragraphs), 1)
        self.assertIn("合同行為", doc_safe.paragraphs[0].text)
        self.assertIn("訴訟時效", doc_safe.paragraphs[0].text)
        findings_safe, _ = self.vr.audit_paper(doc_safe, {"zh", "en"}, set(), profile="law")
        self.assertEqual([f for f in findings_safe if f.rule_id == "R8A"], [])

        # 3. PRC legal context: still WARN (no silent miss) with explicit annotation so user decides
        prc_md = (
            "## 壹、兩岸法制比較\n\n"
            "中國大陸民法典就訴訟時效與過錯責任之規範架構，與我國現行民法消滅時效規定有所不同。\n"
        )
        doc_prc = self.vr.load_paper_text(prc_md)
        findings_prc, _ = self.vr.audit_paper(doc_prc, {"zh", "en"}, set(), profile="law")
        r8a_prc = [f for f in findings_prc if f.rule_id == "R8A"]
        self.assertEqual(len(r8a_prc), 2, msg=r8a_prc)
        for f in r8a_prc:
            self.assertEqual(f.severity, "WARN")
            self.assertIn("本段似涉及中國大陸法制", f.message)
            self.assertIn("可略過", f.fix)

    def test_batch_mode_mixed_directory_zip_fault_tolerance_and_empty_dir(self) -> None:
        import contextlib
        import io

        def run_inproc(*argv: str) -> tuple[int, str, str]:
            out_buf, err_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                code = self.vr.main(list(argv))
            return code, out_buf.getvalue(), err_buf.getvalue()

        flagged_md = (
            "# 比較法報告\n\n"
            "## 壹、本文：德國法分析\n\n"
            "本質上德國法制度與我國不同，德國實務亦多所討論，德國學說亦持相似見解，綜上所述仍有待觀察。\n\n"
            "## 參考文獻\n\n"
            "https://example.org/source?utm_source=chatgpt.com\n"
        )

        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            # 1. Mixed directory: good + bad + corrupt docx + ignored files (hidden, ~$, __MACOSX, unsupported)
            cls_dir = t / "class_submissions"
            (cls_dir / "student_a").mkdir(parents=True)
            (cls_dir / "__MACOSX").mkdir()
            (cls_dir / "student_a" / "01_good.md").write_text(GOOD_PAPER_MD, encoding="utf-8")
            (cls_dir / "02_flagged.md").write_text(flagged_md, encoding="utf-8")
            (cls_dir / "03_corrupt.docx").write_bytes(b"not-a-valid-zip-docx")
            (cls_dir / ".hidden.md").write_text(GOOD_PAPER_MD, encoding="utf-8")
            (cls_dir / "~$lock.docx").write_bytes(b"lock")
            (cls_dir / "__MACOSX" / "junk.md").write_text(GOOD_PAPER_MD, encoding="utf-8")
            (cls_dir / "notes.csv").write_text("a,b\n1,2\n", encoding="utf-8")

            c_json, out_json, err_json = run_inproc("batch", str(cls_dir), "--profile", "law", "--json")
            self.assertEqual(c_json, 0, msg=err_json)
            data = json.loads(out_json)
            self.assertEqual(data["mode"], "batch")
            summary = data["summary"]
            self.assertEqual(summary["total_files"], 3)
            self.assertEqual(summary["ok_files"], 2)
            self.assertEqual(summary["error_files"], 1)
            self.assertEqual(summary["files_with_blocks"], 1)
            self.assertEqual(summary["files_with_missing_access_date"], 1)
            self.assertEqual(summary["files_with_ai_tracking_urls"], 1)
            self.assertEqual(summary["files_with_unanchored_foreign_law"], 1)
            self.assertIn("僅供人工複查與約談提問參考", summary["readonly_notice"])
            for forbidden_key in ("score", "rank", "ai_probability", "plagiarism"):
                self.assertNotIn(forbidden_key, summary)

            by_file = {r["file"]: r for r in data["files"]}
            self.assertEqual(by_file["student_a/01_good.md"]["status"], "OK")
            self.assertEqual(by_file["student_a/01_good.md"]["block_count"], 0)
            self.assertEqual(by_file["student_a/01_good.md"]["review_hints"], ["無待優先抽查項目"])
            self.assertEqual(by_file["02_flagged.md"]["status"], "OK")
            self.assertGreater(by_file["02_flagged.md"]["block_count"], 0)
            self.assertEqual(by_file["02_flagged.md"]["foreign_without_anchor"], ["德國法"])
            self.assertEqual(by_file["03_corrupt.docx"]["status"], "ERROR")
            self.assertTrue(by_file["03_corrupt.docx"]["error"])

            # Markdown text report includes table, readonly notice, and error section
            c_txt, out_txt, _ = run_inproc("batch", str(cls_dir), "--profile", "law")
            self.assertEqual(c_txt, 0)
            self.assertIn("=== TW Academic Report Gate (batch) ===", out_txt)
            self.assertIn("| 檔名 | 狀態 | BLOCK | WARN |", out_txt)
            self.assertIn("僅供人工複查與約談提問參考", out_txt)
            self.assertIn("--- 解析失敗檔案（未中斷其餘掃描） ---", out_txt)
            self.assertIn("03_corrupt.docx", out_txt)

            # 2. ZIP archive (UTF-8 + genuine legacy CP950 Chinese name + legacy ASCII + dir entry + __MACOSX + path traversal + non-report) + corrupt ZIP + direct files
            good_zip = t / "all_class.zip"
            cp950_target = "學生甲/民法報告.md".encode("cp950")
            cp950_placeholder = (b"z" * (len(cp950_target) - 3) + b".md").decode("ascii")
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("sub/", "")
                zf.writestr("sub/utf8_報告.md", GOOD_PAPER_MD.encode("utf-8"))
                # Placeholder with flag_bits=0 patched to raw CP950 bytes below (authentic Windows Explorer ZIP)
                cp950_info = zipfile.ZipInfo(cp950_placeholder)
                cp950_info.flag_bits = 0
                zf.writestr(cp950_info, GOOD_PAPER_MD.encode("utf-8"))
                # Legacy ASCII/UTF-8 with flag_bits=0
                ascii_info = zipfile.ZipInfo("plain.txt")
                ascii_info.flag_bits = 0
                zf.writestr(ascii_info, GOOD_PAPER_MD.encode("utf-8"))
                # Ignored entries inside ZIP
                zf.writestr("__MACOSX/._ghost.md", b"junk")
                zf.writestr("../escape.md", GOOD_PAPER_MD.encode("utf-8"))
                zf.writestr("cover.png", b"\x89PNG")
            good_zip.write_bytes(good_zip.read_bytes().replace(cp950_placeholder.encode("ascii"), cp950_target))

            bad_zip = t / "broken.zip"
            bad_zip.write_bytes(b"corrupted-zip-bytes")
            direct_bad = t / "unsupported.rtf"
            direct_bad.write_text("{\\rtf1 hello}", encoding="utf-8")

            c_mix, out_mix, err_mix = run_inproc(
                "batch", str(good_zip), str(bad_zip), str(direct_bad), "--json"
            )
            self.assertEqual(c_mix, 0, msg=err_mix)
            mix_data = json.loads(out_mix)
            self.assertEqual(mix_data["summary"]["total_files"], 5)
            self.assertEqual(mix_data["summary"]["ok_files"], 3)
            self.assertEqual(mix_data["summary"]["error_files"], 2)
            mix_names = [r["file"] for r in mix_data["files"]]
            self.assertIn("all_class.zip!sub/utf8_報告.md", mix_names)
            self.assertIn("all_class.zip!學生甲/民法報告.md", mix_names)
            self.assertIn("all_class.zip!plain.txt", mix_names)
            self.assertIn("broken.zip", mix_names)
            self.assertIn("unsupported.rtf", mix_names)
            self.assertFalse(any("escape.md" in n or "__MACOSX" in n or "cover.png" in n for n in mix_names))

            # 3. Empty directory -> exit 0 with clean notice
            empty_dir = t / "empty_class"
            empty_dir.mkdir()
            c_emp, out_emp, _ = run_inproc("batch", str(empty_dir))
            self.assertEqual(c_emp, 0)
            self.assertIn("共 0 份", out_emp)
            self.assertIn("未找到可掃描的報告檔案", out_emp)

            # 4. Nonexistent path -> exit 2
            c_miss, _, err_miss = run_inproc("batch", str(t / "does_not_exist"))
            self.assertEqual(c_miss, 2)
            self.assertIn("Path not found", err_miss)

    def test_batch5_corpus_calibrated_r7_and_r4a_guards(self) -> None:
        # 1. R7A: lexical boundary guards (瑞士法郎, 法國法雷奧, 俄羅斯法國) must not fire R7A or R7B
        md_lex = (
            "# 跨國專利規費分析\n\n"
            "## 壹、費用與市場統計\n\n"
            "申請案須以瑞士法郎繳納規費；跨國申請人含法國法雷奧公司，全球統計涵蓋西班牙俄羅斯法國荷蘭等地。\n"
        )
        doc_lex = self.vr.load_paper_text(md_lex)
        self.assertGreaterEqual(len(doc_lex.paragraphs), 1)
        f_lex, _ = self.vr.audit_paper(doc_lex, {"zh", "en"}, set(), profile="law")
        self.assertNotIn("R7A", {f.rule_id for f in f_lex}, msg=f_lex)
        self.assertNotIn("R7B", {f.rule_id for f in f_lex}, msg=f_lex)

        # 2. R7A: passing 1-2 mentions without dedicated heading -> WARN, not BLOCK
        md_pass = (
            "# 民法侵權行為檢討\n\n"
            "## 壹、我國法制脈絡\n\n"
            "我國侵權責任體系歷史上雖受德國法影響，惟本文仍回歸我國民法第184條與實務見解進行檢討。\n"
        )
        doc_pass = self.vr.load_paper_text(md_pass)
        f_pass, _ = self.vr.audit_paper(doc_pass, {"zh", "en"}, set(), profile="law")
        self.assertIn("R7A", {f.rule_id for f in f_pass if f.severity == "WARN"}, msg=f_pass)
        self.assertNotIn("R7A", {f.rule_id for f in f_pass if f.severity == "BLOCK"}, msg=f_pass)

        # 3. R7B: topic-country exemption (paper about India SEP litigation) -> no R7B finding
        md_topic = (
            "# 標準必要專利於新興市場之訴訟實務──以印度為例\n\n"
            "## 壹、實務觀察\n\n"
            "印度法院在多起標準必要專利紛爭中核發禁制令，本文認為印度法制之實務演變值得我國產業關注。\n"
        )
        doc_topic = self.vr.load_paper_text(md_topic)
        self.assertIn("印度", doc_topic.doc_title)
        f_topic, _ = self.vr.audit_paper(doc_topic, {"zh", "en"}, set(), profile="law")
        self.assertNotIn("R7B", {f.rule_id for f in f_topic}, msg=f_topic)

        # 3b. R7B: PDF-style untitled text (doc_title == "") with country in preamble -> exempted
        pdf_topic = (
            "越南外資法制與台商投資保障研究\n\n"
            "壹、前言\n\n"
            "近年越南法對外資股權上限進行調整，本文梳理其修正重點。\n"
        )
        doc_pdf_topic = self.vr.load_paper_text(pdf_topic)
        self.assertEqual(doc_pdf_topic.doc_title, "")
        f_pdf_topic, _ = self.vr.audit_paper(doc_pdf_topic, {"zh", "en"}, set(), profile="law")
        self.assertNotIn("R7B", {f.rule_id for f in f_pdf_topic}, msg=f_pdf_topic)

        # 4. R7B: non-topic outlier under --profile social -> WARN; under --profile law -> BLOCK
        md_soc = (
            "# 民主轉型與文武關係比較\n\n"
            "## 壹、比較分析\n\n"
            "相較於既有東亞經驗，印尼憲法修正案對軍方議席之退場設計提供另一組制度對照，本研究發現文人統治機制仍具關鍵作用。\n"
        )
        doc_soc = self.vr.load_paper_text(md_soc)
        f_soc, _ = self.vr.audit_paper(doc_soc, {"zh", "en"}, set(), profile="social")
        self.assertIn("R7B", {f.rule_id for f in f_soc if f.severity == "WARN"}, msg=f_soc)
        self.assertNotIn("R7B", {f.rule_id for f in f_soc if f.severity == "BLOCK"}, msg=f_soc)
        f_soc_law, _ = self.vr.audit_paper(doc_soc, {"zh", "en"}, set(), profile="law")
        self.assertIn("R7B", {f.rule_id for f in f_soc_law if f.severity == "BLOCK"}, msg=f_soc_law)

        # 5. R4A: repeated identical docket + accompanying 大法庭裁定 + verb 法務部函請 -> deduplicated, no R4A
        md_dedup = (
            "# 憲法法庭量刑見解評析\n\n"
            "## 壹、實務解析\n\n"
            "憲法法庭112年憲判字第13號判決確立特別減刑標準；審理法院於具體個案適用憲法法庭112年度憲判字第13號判決時，"
            "仍須審酌憲法法庭112年憲判字第13號判決射程。此外，法務部自106年函請檢察機關配合緩起訴處遇，並參考最高法院109年度台上大字第1869號刑事裁定（下稱本件大法庭裁定、大法庭見解）。\n"
        )
        doc_dedup = self.vr.load_paper_text(md_dedup)
        raw_auths = self.vr.R4_AUTHORITY_RE.findall(doc_dedup.paragraphs[0].text)
        self.assertGreaterEqual(len(raw_auths), 4, msg=f"Precondition failed: {raw_auths}")
        self.assertEqual(len(self.vr._unique_authority_keys(raw_auths)), 2)
        f_dedup, _ = self.vr.audit_paper(doc_dedup, {"zh", "en"}, set(), profile="law")
        self.assertNotIn("R4A", {f.rule_id for f in f_dedup}, msg=f_dedup)

        # 6. R4A: bare 大法庭裁定 without a 大字第 docket still counts toward unique authorities (BLOCK)
        md_gc_bare = (
            "## 壹、實務整理\n\n"
            "本案爭點在最高法院109年度台上字第1111號判決、最高法院110年度台上字第2222號判決與大法庭裁定皆有提及。\n"
        )
        doc_gc = self.vr.load_paper_text(md_gc_bare)
        f_gc, _ = self.vr.audit_paper(doc_gc, {"zh", "en"}, set(), profile="law")
        self.assertIn("R4A", {f.rule_id for f in f_gc if f.severity == "BLOCK"}, msg=f_gc)

        # 7. R4A: PDF footnote-like citation paragraph & long substantive 3-case paragraph -> WARN, not BLOCK
        long_body = (
            "針對販賣毒品減刑標準之演變，實務上先於最高法院109年度台上字第1111號刑事判決就情輕法重要件進行細部界定，"
            "詳述犯罪動機、交易數量、行為人主觀惡性、是否具反覆營利結構以及社區危害程度等綜合衡量因素，並強調審判法院不得僅憑法定刑度高低逕自排除減輕空間，"
            "應就全案卷證資料逐項審酌行為人坦承犯行與配合追查上游之具體情節；"
            "嗣後臺灣高等法院110年度上訴字第2222號刑事判決進一步檢視基層轉讓與職業販賣之事實結構差異，釐清主觀犯意、交易對象範圍與客觀獲利間之比例關聯，"
            "說明個案量刑須逐一比對被告涉案深度、組織分工定位與社會危害程度，避免將單純代購或偶發無償協助混同於常業營利行為；"
            "近來最高法院111年度台上字第3333號刑事判決更補充指出量刑裁量須交代具體理由與罪刑相當性脈絡，"
            "避免同類事實卻出現懸殊宣告刑度，以維司法裁判之一致性、透明性與可預測性，可見實務正逐步建立分層審查脈絡。"
        )
        # Ensure precondition: no R4_ANALYSIS_RE marker so we exercise the long-paragraph WARN branch
        self.assertFalse(bool(self.vr.R4_ANALYSIS_RE.search(long_body)))
        self.assertGreaterEqual(self.vr.count_cjk_and_words(long_body) / 3, 110)
        md_warn_r4 = (
            "# 實務見解整理\n\n"
            "## 壹、實務演變\n\n"
            "參見最高法院109年度台上字第1111號刑事判決、最高法院110年度台上字第2222號刑事判決、最高法院111年度台上字第3333號刑事判決。\n\n"
            f"{long_body}\n"
        )
        doc_w4 = self.vr.load_paper_text(md_warn_r4)
        f_w4, _ = self.vr.audit_paper(doc_w4, {"zh", "en"}, set(), profile="law")
        r4_warns = [f for f in f_w4 if f.rule_id == "R4A" and f.severity == "WARN"]
        r4_blocks = [f for f in f_w4 if f.rule_id == "R4A" and f.severity == "BLOCK"]
        self.assertEqual(len(r4_warns), 2, msg=f_w4)
        self.assertEqual(r4_blocks, [], msg=f_w4)

        # 8. R4A: dense 4+ unique authorities WITH analysis marker (<85 chars/auth) -> BLOCK;
        #    compact 3 unique authorities WITH analysis marker (<75 chars/auth) -> WARN
        md_dense_r4 = (
            "# 實務比較\n\n"
            "## 壹、實務整理\n\n"
            "本文認為最高法院109年度台上字第1111號判決、最高法院110年度台上字第2222號判決、"
            "最高法院111年度台上字第3333號判決與最高法院112年度台上字第4444號判決值得商榷。\n\n"
            "本文認為最高法院109年度台上字第1111號判決、最高法院110年度台上字第2222號判決與最高法院111年度台上字第3333號判決仍有疑義。\n"
        )
        doc_d4 = self.vr.load_paper_text(md_dense_r4)
        f_d4, _ = self.vr.audit_paper(doc_d4, {"zh", "en"}, set(), profile="law")
        self.assertEqual(len([f for f in f_d4 if f.rule_id == "R4A" and f.severity == "BLOCK"]), 1, msg=f_d4)
        self.assertEqual(len([f for f in f_d4 if f.rule_id == "R4A" and f.severity == "WARN"]), 1, msg=f_d4)

    def test_r9e_tw_legal_bounds_and_case_commentary_tolerance(self) -> None:
        # 1. _parse_tw_number covers Arabic, Chinese numerals, and invalid mixed tokens
        self.assertEqual(self.vr._parse_tw_number("184"), 184)
        self.assertEqual(self.vr._parse_tw_number("一百八十四"), 184)
        self.assertEqual(self.vr._parse_tw_number("十"), 10)
        self.assertEqual(self.vr._parse_tw_number("零"), 0)
        self.assertIsNone(self.vr._parse_tw_number("1百"))

        # 2. R9E catches impossible statute articles, J.Y. Interp > 813, and Const Court < 111 / future / 0
        md_bad_bounds = (
            "# 台灣法源邊界測試\n\n"
            "## 壹、前言\n\n"
            "本文檢視依民法第1500條與刑法第四百條所生爭議，並討論憲法增修條文第15條與個資法第60條。\n\n"
            "## 貳、實務與釋憲\n\n"
            "依民法第1500條重複提及不應重複報錯。實務常誤引釋字第814號、司法院釋字第0號、"
            "109年憲判字第3號、150年憲裁字第1號與112年憲判字第0號。\n\n"
            "[^1]: 註腳內出現洗錢防制法第99條。\n"
        )
        doc_bad = self.vr.load_paper_text(md_bad_bounds)
        doc_bad.table_texts.append("表格內出現商標法第300條。")
        f_bad, _ = self.vr.audit_paper(doc_bad, {"zh", "en"}, set(), profile="law")
        r9e_blocks = [f for f in f_bad if f.rule_id == "R9E" and f.severity == "BLOCK"]
        r9e_msgs = "\n".join(f.message for f in r9e_blocks)
        for expected in (
            "民法第1500條",
            "刑法第四百條",
            "憲法增修條文第15條",
            "個資法第60條",
            "洗錢防制法第99條",
            "商標法第300條",
            "釋字第814號",
            "釋字第0號",
            "109年憲判字第3號",
            "150年憲裁字第1號",
            "112年憲判字第0號",
        ):
            self.assertIn(expected, r9e_msgs, msg=r9e_msgs)
        # Deduplication: 民法第1500條 appears twice in prose but should emit once
        self.assertEqual(sum(1 for f in r9e_blocks if "民法第1500條" in f.message), 1)

        # 3. Anti-false-positive & comparative-law context guards (calibrated on 200 Dev Taiwan law papers)
        md_valid_bounds = (
            "# 合法台灣與比較法引註\n\n"
            "## 壹、前言\n\n"
            "本文探討民法第1225條、刑法第339條之4、憲法第23條、憲法增修條文第12條、釋字第813號與111年憲判字第1號。\n\n"
            "## 貳、比較法與特別法\n\n"
            "相較於我國規定，德國民法第1500條、德國「民法第1500條」、美國聯邦行政程序法第556條、"
            "日本現行公司法第967條、加州刑法第832條、俄羅斯民法第1385條、陸海空軍刑法第500條與本法第999條皆不屬我國一般法典條號上限。\n\n"
            "USPTO 審查指出本案不符合專利法第171條設計定義，CAFC 亦曾引用專利法第252條論述中介權。\n\n"
            "前揭實務標準強調申請標的須符合專利法第171條之裝飾性要件。\n\n"
            "## 參、美國設計專利實務\n\n"
            "實務見解依專利法第289條計算全部利潤損害賠償。\n"
        )
        doc_ok = self.vr.load_paper_text(md_valid_bounds)
        # Preconditions: verify raw STATUTE_TW_RE captured foreign statutes and cleaned statutes entered R9E guards
        raw_statutes = [
            m.group(0)
            for p in doc_ok.paragraphs
            for m in self.vr.STATUTE_TW_RE.finditer(p.text)
        ]
        for raw_tok in ("美國聯邦行政程序法第556條", "日本現行公司法第967條", "加州刑法第832條", "俄羅斯民法第1385條"):
            self.assertIn(raw_tok, raw_statutes, msg=raw_statutes)
        cleaned_statutes = [self.vr._clean_tw_statute(s) for s in raw_statutes]
        for tok in ("民法第1500條", "專利法第171條", "專利法第252條", "專利法第289條"):
            self.assertIn(tok, cleaned_statutes, msg=cleaned_statutes)
        self.assertIn(("專利法", 171), self.vr._collect_doc_foreign_statute_keys(doc_ok))
        f_ok, _ = self.vr.audit_paper(doc_ok, {"zh", "en", "de"}, set(), profile="law")
        self.assertEqual([f for f in f_ok if f.rule_id == "R9E"], [], msg=f_ok)

        # 3b. Domestic switch-back and explicit ROC prefix MUST still trigger R9E even after foreign context
        md_switch_back = (
            "# 比較法切回我國法測試\n\n"
            "## 壹、比較分析\n\n"
            "相較於美國與德國規範，我國刑法第999條、中華民國刑法第998條及我國「公司法第999條」顯屬超出上限之條號。\n"
        )
        doc_sb = self.vr.load_paper_text(md_switch_back)
        f_sb, _ = self.vr.audit_paper(doc_sb, {"zh", "en", "de"}, set(), profile="law")
        sb_msgs = "\n".join(f.message for f in f_sb if f.rule_id == "R9E")
        self.assertIn("刑法第999條", sb_msgs, msg=sb_msgs)
        self.assertIn("刑法第998條", sb_msgs, msg=sb_msgs)
        self.assertIn("公司法第999條", sb_msgs, msg=sb_msgs)

        # 4. Case commentary fault tolerance: case-summary sections & evaluative phrasing & metadata headings
        md_case_note = (
            "# 平台外送員從屬性之認定\n\n"
            "## 評析對象：最高法院112年度台上字第1234號民事判決\n\n"
            "## 壹、案例事實\n\n"
            "本案關鍵在於演算法派單控制。原告起訴主張僱傭關係存在，先後經臺灣臺北地方法院110年度勞訴字第100號判決、"
            "臺灣高等法院111年度勞上字第200號判決及最高法院112年度台上字第1234號判決審理。\n\n"
            "## 貳、裁判要旨\n\n"
            "契約名稱未必決定實質法律關係。法院從人格從屬性與經濟從屬性兩端逐一檢視派單制度。本案最後廢棄發回。\n\n"
            "## 參、判決評析\n\n"
            "就人格從屬性之審查密度而言，原審過於拘泥外觀簽約形式，本判決並未採納單一形式標準，誠值肯定；"
            "然就演算法懲戒與評分停權之舉證責任分配，本判決容有疑義，尚難贊同。\n\n"
            "## 肆、結論\n\n"
            "數位平台勞務契約應回歸實質從屬性判斷，並由立法者明定演算法透明義務。\n"
        )
        doc_cn = self.vr.load_paper_text(md_case_note)
        f_cn, stats_cn = self.vr.audit_paper(doc_cn, {"zh", "en"}, set(), profile="law")
        # Preconditions: colon heading parsed, case-commentary analysis recognized
        self.assertTrue(any(h.title.startswith("評析對象：") for h in doc_cn.headings))
        self.assertGreaterEqual(stats_cn["analysis_paragraphs"], 1)
        block_ids = [f.rule_id for f in f_cn if f.severity == "BLOCK"]
        self.assertEqual(block_ids, [], msg=f_cn)
        # R8D must exempt 評析對象：...
        self.assertNotIn("R8D", {f.rule_id for f in f_cn}, msg=f_cn)
        # R1A and R4A in 案例事實/裁判要旨 should be WARN (not BLOCK), and R1B skipped
        self.assertIn("R4A", {f.rule_id for f in f_cn if f.severity == "WARN"}, msg=f_cn)
        self.assertIn("R1A", {f.rule_id for f in f_cn if f.severity == "WARN"}, msg=f_cn)
        self.assertNotIn("R1B", {f.rule_id for f in f_cn}, msg=f_cn)

    def test_authority_year_truncation_dedup_and_drill_q1_q2_distinct(self) -> None:
        # 1. Regression from live test on law-cprc-0022: 2011年司法院釋字第687號 must not truncate to 011年...
        md_auth = (
            "# 法人犯罪與罪責原則\n\n"
            "## 壹、實務見解\n\n"
            "2011年司法院釋字第687號解釋確立無責任即無處罰原則，後續非常上訴（最高法院104年度台非字第269號判決）"
            "質疑智慧財產法院103年度刑智上易字第13號判決違背釋字第687號解釋意旨，並提及大法庭見解。\n\n"
            "本文認為應區分自然人罪責與法人組織歸責基礎。\n"
        )
        doc_auth = self.vr.load_paper_text(md_auth)
        inv = self.vr.extract_citations_inventory(doc_auth)
        auth_labels = [a["authority"] for a in inv["authorities"]]
        self.assertFalse(any("011年" in a for a in auth_labels), msg=auth_labels)
        self.assertEqual(sum(1 for a in auth_labels if "687" in a), 1, msg=auth_labels)
        self.assertIn("智慧財產法院103年度刑智上易字第13號判決", auth_labels, msg=auth_labels)
        self.assertEqual(self.vr._authority_dedup_key("大法庭"), "大法庭")

        plan_auth = self.vr.extract_drill_targets(doc_auth, [], 20)
        drill_auths = [a["authority"] for a in plan_auth["cited_authorities"]]
        self.assertFalse(any("011年" in a for a in drill_auths), msg=drill_auths)
        self.assertEqual(sum(1 for a in drill_auths if "687" in a), 1, msg=drill_auths)

        # 2. When cited_authorities and doctrinal_splits are empty, Q1 & Q2 must not duplicate author_claims[0]
        md_one_claim = (
            "# 單一主張無判決測試\n\n"
            "## 壹、分析\n\n"
            "本文認為現行制度在實務執行層面欠缺明確標準，應建立更透明之審查流程。\n"
        )
        plan_one = self.vr.extract_drill_targets(self.vr.load_paper_text(md_one_claim), [], 20)
        slots_one = plan_one["exam_blueprint"]
        self.assertNotEqual(slots_one[0]["target"], slots_one[1]["target"], msg=slots_one)
        self.assertEqual(slots_one[1]["target"], "全文核心論點")

        md_two_claims = (
            "# 雙主張無判決測試\n\n"
            "## 壹、分析\n\n"
            "本文認為第一項核心主張應聚焦於事前揭露義務。\n\n"
            "筆者主張第二項核心觀點應強化事後救濟與舉證責任轉換。\n"
        )
        plan_two = self.vr.extract_drill_targets(self.vr.load_paper_text(md_two_claims), [], 20)
        slots_two = plan_two["exam_blueprint"]
        self.assertIn("第一項核心主張", slots_two[0]["target"])
        self.assertIn("第二項核心觀點", slots_two[1]["target"])
        self.assertNotEqual(slots_two[0]["target"], slots_two[1]["target"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
