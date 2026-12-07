#!/usr/bin/env python3
"""End-to-end behavioral test suite for verify_report.py.

Uses 100% original synthetic fixtures (Taiwan platform-worker labor-law domain)
across .md, .docx, and .pptx to verify:
- True positives for all 8 rule families (R1-R8)
- True negatives (zero false-positive BLOCKs on well-written TW legal prose & slides)
- CLI flags (--readable-langs, --minutes, --paper, --strict, --ignore, --json, doctor)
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


def build_minimal_docx(path: Path, blocks: list[tuple[str | None, str, bool]]) -> None:
    """Create a valid minimal .docx where each block is (style_name, text, is_bullet)."""
    p_xml: list[str] = []
    for style, text, is_bullet in blocks:
        esc = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        ppr_parts: list[str] = []
        if style:
            ppr_parts.append(f'<w:pStyle w:val="{style}"/>')
        if is_bullet:
            ppr_parts.append('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>')
        ppr = f"<w:pPr>{''.join(ppr_parts)}</w:pPr>" if ppr_parts else ""
        p_xml.append(f"<w:p>{ppr}<w:r><w:t>{esc}</w:t></w:r></w:p>")

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(p_xml)}</w:body>"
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

            for expected in ("R1A", "R2A", "R3A", "R4A", "R4B", "R4C", "R6A", "R7A", "R7B", "R8C", "R8D"):
                self.assertIn(expected, block_ids, msg=f"Missing expected BLOCK {expected}; got {block_ids}")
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
        md = """## 壹、緒論
本文選取德國法作為比較對象，係因我國勞動法繼受脈絡與德國相近，且作者已核對德文原文。
## 貳、比較法分析
相較於我國勞動基準法第2條，德國法於 BGB § 611a 明文規定勞動契約之構成要件與人格從屬審查標準。本文認為德國法之要件設計較我國明確，值得立法參考。
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "de.md"
            p.write_text(md, encoding="utf-8")

            code1, out1, _ = run_cli("paper", str(p), "--readable-langs", "zh,en", "--json")
            self.assertEqual(code1, 1)
            self.assertIn("R7A", {f["rule_id"] for f in json.loads(out1)["findings"] if f["severity"] == "BLOCK"})

            code2, out2, _ = run_cli("paper", str(p), "--readable-langs", "zh,en,de", "--json")
            self.assertEqual(code2, 0, msg=out2)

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
            self.assertEqual(code, 1, msg=err)
            r8d = [f for f in json.loads(out)["findings"] if f["rule_id"] == "R8D"]
            self.assertEqual(len(r8d), 2, msg=f"Expected 2 R8D findings (parent + child, excluding cover H1); got {r8d}")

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
