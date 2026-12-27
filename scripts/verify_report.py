#!/usr/bin/env python3
"""Deterministic verification gate and oral-defense drill extractor for Taiwan legal & social-science reports and slides.

Zero external dependencies (Python 3.9+ stdlib only). Works across Antigravity,
Claude Code / Claude.ai Code Execution, ChatGPT / Codex, Gemini, and local machines.

Subcommands:
  paper      Audit a report (.md, .txt, .docx, .pdf) against rules R1-R4, R6-R9 (--profile law|social).
  slides     Audit an oral presentation deck (.pptx, .pdf, .md, .txt) against rule R5.
  citations  Extract a read-only verification inventory of authorities, statutes, bibliography, URLs & foreign law.
  batch      Read-only batch screening across multiple files, directories, or .zip archives (Mode B).
  drill      Extract real exam targets from a report and/or slides for Q&A rehearsal.
  doctor     Verify runtime environment and built-in XML/ZIP parsers.

Exit codes:
  0  PASS (no BLOCK findings; WARN allowed unless --strict)
  1  FAIL (one or more BLOCK findings, or WARN with --strict)
  2  Runtime / usage error
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
import re
import sys
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence
import xml.etree.ElementTree as ET


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class Paragraph:
    index: int
    section_title: str
    section_role: str  # intro | body | conclusion | references | unknown
    text: str
    raw_text: str
    is_bullet: bool
    char_count: int


@dataclass
class Heading:
    level: int
    title: str
    role: str  # intro | body | conclusion | references | unknown


@dataclass
class PaperDoc:
    paragraphs: list[Paragraph]
    headings: list[Heading]
    doc_title: str = ""
    footnotes: list[str] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)
    hyperlinks: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Slide:
    index: int
    title: str
    bullets: list[str]
    body_text: str
    notes: str
    char_count: int
    notes_spoken_units: int
    role: str  # cover | outline | background | core | conclusion | references | unknown
    long_table_cells: list[str] = field(default_factory=list)
    supports_notes: bool = True


@dataclass
class Finding:
    rule_id: str
    severity: str  # BLOCK | WARN
    location: str
    message: str
    excerpt: str
    fix: str


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z0-9]+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?])\s*")

MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
TW_SECTION_HEADING_RE = re.compile(
    r"^(第[一二三四五六七八九十百]+[章節]|"
    r"[壹貳參肆伍陸柒捌玖拾][、．.\s]|"
    r"[一二三四五六七八九十]+[、．.]|"
    r"（[一二三四五六七八九十]+）|\([一二三四五六七八九十]+\)|"
    r"\d+\.\d*\s+)"
)
STANDALONE_HEADING_RE = re.compile(
    r"^(緒論|前言|導論|序論|結論|結語|代結論|總結|小結|結論與建議|結語與建議|"
    r"研究結論|參考文獻|參考書目|參考資料|引用文獻|附錄|註釋|註腳)$"
)
MD_BULLET_RE = re.compile(r"^\s*(?:[-*+•●▪]|\d+[.)])\s+(.+)$")
MD_FOOTNOTE_DEF_RE = re.compile(r"^\[\^[^\]]+\]:\s*(.*)$")
BOLD_LEAD_IN_RE = re.compile(
    r"^\s*(?:[-*+•]|\d+[.)])?\s*\*\*[^*\n]{2,24}[：:]\*\*"
)


def read_text_auto(path: Path) -> str:
    """Read text as UTF-8 (with optional BOM), falling back to Taiwan CP950/Big5."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp950"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"無法以 UTF-8 或 Big5/CP950 解碼文字檔：{path}")


def count_cjk_and_words(text: str) -> int:
    """Count CJK characters plus English/numeric tokens."""
    return len(CJK_RE.findall(text)) + len(WORD_RE.findall(text))


def count_spoken_units(text: str) -> int:
    """Estimate spoken Chinese-equivalent character units (1 CJK = 1, 1 EN word = 2)."""
    return len(CJK_RE.findall(text)) + 2 * len(WORD_RE.findall(text))


def strip_markdown_inline(text: str) -> str:
    text = re.sub(r"\[\^[^\]]+\]", "", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in SENTENCE_SPLIT_RE.split(text.strip()) if s.strip()]
    return parts


def trim_excerpt(text: str, limit: int = 84) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# Section & slide role classification
# ---------------------------------------------------------------------------

ROLE_REFERENCES_RE = re.compile(
    r"(參考文獻|參考書目|參考資料|引用文獻|附錄|註釋|註腳|附註|Bibliography|References)",
    re.IGNORECASE,
)
ROLE_CONCLUSION_RE = re.compile(
    r"(結論|結語|代結論|總結|總結論|研究結論|小結|Conclusion)", re.IGNORECASE
)
ROLE_INTRO_RE = re.compile(
    r"(緒論|前言|導論|序論|研究背景|研究動機|研究目的|研究方法|研究範圍|研究限制|問題意識|Introduction)",
    re.IGNORECASE,
)


def classify_section_role(title: str, parent_role: str = "unknown") -> str:
    if ROLE_REFERENCES_RE.search(title):
        return "references"
    if ROLE_CONCLUSION_RE.search(title):
        return "conclusion"
    if parent_role == "conclusion":
        return "conclusion"
    if ROLE_INTRO_RE.search(title):
        return "intro"
    if parent_role == "intro":
        return "intro"
    if title:
        return "body"
    return parent_role if parent_role != "unknown" else "body"


def infer_tw_heading_level(line: str) -> int | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 42 or stripped.endswith(("。", "？", "！", "；", "：")):
        return None
    if STANDALONE_HEADING_RE.match(stripped):
        return 1
    if re.match(r"^(第[一二三四五六七八九十百]+章|[壹貳參肆伍陸柒捌玖拾][、．.\s])", stripped):
        return 1
    if re.match(r"^(第[一二三四五六七八九十百]+節|[一二三四五六七八九十]+[、．.])", stripped):
        return 2
    if re.match(r"^(（[一二三四五六七八九十]+）|\([一二三四五六七八九十]+\))", stripped):
        return 3
    if re.match(r"^\d+\.\d+\s+\S+", stripped):
        return 3
    if re.match(r"^\d+\.\s+\S+", stripped) and len(stripped) <= 28:
        return 2
    return None


# ---------------------------------------------------------------------------
# Paper loaders (.md, .txt, .docx, .pdf)
# ---------------------------------------------------------------------------


def load_paper_markdown(path: Path) -> PaperDoc:
    return load_paper_text(read_text_auto(path))


def load_paper_text(text: str) -> PaperDoc:
    raw_lines = text.splitlines()
    paragraphs: list[Paragraph] = []
    headings: list[Heading] = []
    footnotes: list[str] = []
    heading_stack: list[tuple[int, str, str]] = []
    doc_title = ""
    current_title = "（未分節）"
    current_role = "body"
    buf: list[str] = []
    in_code_block = False
    para_idx = 0

    def flush_buf() -> None:
        nonlocal para_idx
        if not buf:
            return
        raw_joined = " ".join(x.strip() for x in buf if x.strip())
        buf.clear()
        if not raw_joined:
            return
        clean = strip_markdown_inline(raw_joined)
        if not clean:
            return
        para_idx += 1
        paragraphs.append(
            Paragraph(
                index=para_idx,
                section_title=current_title,
                section_role=current_role,
                text=clean,
                raw_text=raw_joined,
                is_bullet=False,
                char_count=count_cjk_and_words(clean),
            )
        )

    def push_heading(level: int, title: str) -> None:
        nonlocal current_title, current_role
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        parent_role = heading_stack[-1][2] if heading_stack else "unknown"
        role = classify_section_role(title, parent_role)
        heading_stack.append((level, title, role))
        headings.append(Heading(level=level, title=title, role=role))
        current_title = title
        current_role = role

    for line in raw_lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_buf()
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if not stripped:
            flush_buf()
            continue
        m_fn = MD_FOOTNOTE_DEF_RE.match(stripped)
        if m_fn:
            flush_buf()
            fn_text = strip_markdown_inline(m_fn.group(1))
            if fn_text:
                footnotes.append(fn_text)
            continue
        # Skip markdown table rows and horizontal rules
        if stripped.startswith("|") and stripped.endswith("|"):
            flush_buf()
            continue
        if re.match(r"^[-*_]{3,}$", stripped):
            flush_buf()
            continue

        m_hd = MD_HEADING_RE.match(stripped)
        if m_hd:
            flush_buf()
            level = len(m_hd.group(1))
            title = strip_markdown_inline(m_hd.group(2))
            # Skip H1 document title if it's the very first line and not a section name
            if level == 1 and para_idx == 0 and not heading_stack and not (
                ROLE_INTRO_RE.search(title)
                or ROLE_CONCLUSION_RE.search(title)
                or TW_SECTION_HEADING_RE.match(title)
            ):
                doc_title = title
                current_title = title
                continue
            push_heading(level, title)
            continue

        tw_level = infer_tw_heading_level(stripped)
        if tw_level is not None and not buf:
            flush_buf()
            push_heading(tw_level, strip_markdown_inline(stripped))
            continue

        m_bullet = MD_BULLET_RE.match(line)
        if m_bullet:
            flush_buf()
            clean = strip_markdown_inline(m_bullet.group(1))
            if clean:
                para_idx += 1
                paragraphs.append(
                    Paragraph(
                        index=para_idx,
                        section_title=current_title,
                        section_role=current_role,
                        text=clean,
                        raw_text=line.strip(),
                        is_bullet=True,
                        char_count=count_cjk_and_words(clean),
                    )
                )
            continue

        buf.append(stripped)

    flush_buf()
    return PaperDoc(paragraphs=paragraphs, headings=headings, doc_title=doc_title, footnotes=footnotes)


def _load_docx_style_names(zf: zipfile.ZipFile, ns: dict[str, str]) -> dict[str, str]:
    """Map OOXML paragraph w:styleId to canonical w:name/@w:val (handles zh-TW Word numeric IDs)."""
    mapping: dict[str, str] = {}
    if "word/styles.xml" not in zf.namelist():
        return mapping
    w_ns = f"{{{ns['w']}}}"
    sroot = ET.fromstring(zf.read("word/styles.xml"))
    for st in sroot.findall("w:style", ns):
        if st.attrib.get(f"{w_ns}type") not in {None, "paragraph"}:
            continue
        sid = st.attrib.get(f"{w_ns}styleId", "")
        name_el = st.find("w:name", ns)
        sname = name_el.attrib.get(f"{w_ns}val", "") if name_el is not None else ""
        if sid and sname:
            mapping[sid] = sname
    return mapping


def _load_docx_notes(zf: zipfile.ZipFile, ns: dict[str, str]) -> list[str]:
    """Extract real footnote and endnote texts, skipping Word separator entries."""
    notes: list[str] = []
    w_ns = f"{{{ns['w']}}}"
    names = set(zf.namelist())
    for xml_path, elem_tag in (
        ("word/footnotes.xml", "w:footnote"),
        ("word/endnotes.xml", "w:endnote"),
    ):
        if xml_path not in names:
            continue
        nroot = ET.fromstring(zf.read(xml_path))
        for note_el in nroot.findall(elem_tag, ns):
            ntype = note_el.attrib.get(f"{w_ns}type", "")
            nid = note_el.attrib.get(f"{w_ns}id", "")
            if ntype in {"separator", "continuationSeparator"} or nid in {"-1", "0"}:
                continue
            parts: list[str] = []
            for p in note_el.findall(".//w:p", ns):
                pt = "".join(t.text for t in p.findall(".//w:t", ns) if t.text).strip()
                if pt:
                    parts.append(pt)
            joined = " ".join(parts).strip()
            if joined:
                notes.append(joined)
    return notes


def _extract_docx_table_text(tbl: ET.Element, ns: dict[str, str]) -> str:
    rows: list[str] = []
    for tr in tbl.findall("./w:tr", ns):
        cells: list[str] = []
        for tc in tr.findall("./w:tc", ns):
            cell_parts: list[str] = []
            for p in tc.findall(".//w:p", ns):
                pt = "".join(t.text for t in p.findall(".//w:t", ns) if t.text).strip()
                if pt:
                    cell_parts.append(pt)
            cell_text = " ".join(cell_parts).strip()
            if cell_text:
                cells.append(cell_text)
        if cells:
            rows.append(" ｜ ".join(cells))
    return "\n".join(rows)


def _load_docx_hyperlinks(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """Extract external HTTP(S) hyperlinks from DOCX relationship parts."""
    rel_ns = {"rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
    names = set(zf.namelist())
    sources = (
        ("word/_rels/document.xml.rels", "DOCX 隱藏超連結"),
        ("word/_rels/footnotes.xml.rels", "DOCX 註腳隱藏超連結"),
        ("word/_rels/endnotes.xml.rels", "DOCX 註腳隱藏超連結"),
    )
    links: list[tuple[str, str]] = []
    seen: set[str] = set()
    for rel_path, loc in sources:
        if rel_path not in names:
            continue
        root = ET.fromstring(zf.read(rel_path))
        for rel in root.findall("rel:Relationship", rel_ns):
            if rel.attrib.get("TargetMode", "").lower() != "external":
                continue
            target = rel.attrib.get("Target", "").strip()
            if target.lower().startswith(("http://", "https://")) and target not in seen:
                seen.add(target)
                links.append((target, loc))
    return links


def load_paper_docx(path: Path) -> PaperDoc:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
        style_names = _load_docx_style_names(zf, ns)
        footnotes = _load_docx_notes(zf, ns)
        hyperlinks = _load_docx_hyperlinks(zf)
    root = ET.fromstring(xml_bytes)
    body = root.find("w:body", ns)
    if body is None:
        return PaperDoc(paragraphs=[], headings=[], doc_title="", footnotes=footnotes, hyperlinks=hyperlinks)

    table_texts: list[str] = []

    def iter_body_paragraphs(elem: ET.Element) -> Iterable[ET.Element]:
        for child in elem:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                yield child
            elif tag == "tbl":
                # Keep tables out of prose rules (R1-R4/R6/R8), but preserve cells for citations & R7 anchors
                tbl_text = _extract_docx_table_text(child, ns)
                if tbl_text:
                    table_texts.append(tbl_text)
            elif tag == "sdt":
                sdt_content = child.find("w:sdtContent", ns)
                if sdt_content is not None:
                    yield from iter_body_paragraphs(sdt_content)

    paragraphs: list[Paragraph] = []
    headings: list[Heading] = []
    heading_stack: list[tuple[int, str, str]] = []
    doc_title = ""
    current_title = "（未分節）"
    current_role = "body"
    para_idx = 0

    def push_heading(level: int, title: str) -> None:
        nonlocal current_title, current_role
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        parent_role = heading_stack[-1][2] if heading_stack else "unknown"
        role = classify_section_role(title, parent_role)
        heading_stack.append((level, title, role))
        headings.append(Heading(level=level, title=title, role=role))
        current_title = title
        current_role = role

    for p in iter_body_paragraphs(body):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        text = "".join(texts).strip()
        if not text:
            continue

        ppr = p.find("w:pPr", ns)
        style_val = ""
        has_numpr = False
        if ppr is not None:
            pstyle = ppr.find("w:pStyle", ns)
            if pstyle is not None:
                style_val = pstyle.attrib.get(f"{{{ns['w']}}}val", "")
            has_numpr = ppr.find("w:numPr", ns) is not None

        canonical_style = style_names.get(style_val, style_val)
        heading_level: int | None = None
        m_style = re.match(r"^(?:Heading|標題|Title)\s*(\d)?$", canonical_style, re.IGNORECASE)
        if m_style:
            heading_level = int(m_style.group(1)) if m_style.group(1) else 1
        elif not has_numpr:
            heading_level = infer_tw_heading_level(text)

        if heading_level is not None and len(text) <= 50:
            if canonical_style.lower() == "title" and para_idx == 0 and not heading_stack:
                doc_title = text
                current_title = text
                continue
            push_heading(heading_level, text)
            continue

        para_idx += 1
        paragraphs.append(
            Paragraph(
                index=para_idx,
                section_title=current_title,
                section_role=current_role,
                text=text,
                raw_text=text,
                is_bullet=has_numpr,
                char_count=count_cjk_and_words(text),
            )
        )

    return PaperDoc(
        paragraphs=paragraphs,
        headings=headings,
        doc_title=doc_title,
        footnotes=footnotes,
        table_texts=table_texts,
        hyperlinks=hyperlinks,
    )


PDF_PAGE_NUM_RE = re.compile(r"^(?:[-–—]?\s*\d{1,4}\s*[-–—]?|第\s*\d+\s*頁(?:\s*[/，,]?\s*共\s*\d+\s*頁)?|\d+\s*/\s*\d+|Page\s+\d+(?:\s+of\s+\d+)?)$", re.IGNORECASE)
PDF_EDGE_PAGE_NUM_RE = re.compile(
    r"(?:^\s*\d{1,4}\s+|\s+\d{1,4}\s*$|"
    r"(?:^|[\s｜|/\-])第\s*\d+\s*頁(?:\s*[/，,]?\s*共\s*\d+\s*頁)?(?:$|[\s｜|/\-])|"
    r"(?:^|[\s｜|/\-])Page\s+\d+(?:\s+of\s+\d+)?(?:$|[\s｜|/\-]))",
    re.IGNORECASE,
)
PDF_BULLET_RE = re.compile(r"^[●•▪■◆◇○◎▶►]\s*")
PDF_PARA_END_RE = re.compile(r"[。！？；」』）)：:!?.]$")


def _normalize_pdf_edge_line(line: str) -> str:
    cleaned = PDF_EDGE_PAGE_NUM_RE.sub(" ", line)
    return re.sub(r"\s+", " ", cleaned).strip()


def _strip_pdf_repeated_edges(pages: list[list[str]]) -> list[list[str]]:
    """Remove running headers/footers repeating across >=3 pages and >=50% of non-empty pages."""
    non_empty_indices = [i for i, pl in enumerate(pages) if any(pl)]
    total = len(non_empty_indices)
    if total < 3:
        return pages

    header_counts: dict[str, int] = {}
    footer_counts: dict[str, int] = {}
    for i in non_empty_indices:
        non_empty = [s for s in pages[i] if s]
        h_line = non_empty[0]
        if not h_line.endswith(("。", "！", "？")):
            h_key = _normalize_pdf_edge_line(h_line)
            if h_key and len(h_key) <= 80:
                header_counts[h_key] = header_counts.get(h_key, 0) + 1
        if len(non_empty) >= 2:
            f_line = non_empty[-1]
            if not f_line.endswith(("。", "！", "？")):
                f_key = _normalize_pdf_edge_line(f_line)
                if f_key and len(f_key) <= 80:
                    footer_counts[f_key] = footer_counts.get(f_key, 0) + 1

    rep_headers = {k for k, c in header_counts.items() if c >= 3 and c * 2 >= total}
    rep_footers = {k for k, c in footer_counts.items() if c >= 3 and c * 2 >= total}
    if not rep_headers and not rep_footers:
        return pages

    cleaned_pages: list[list[str]] = []
    for pl in pages:
        items = list(pl)
        first_idx = next((idx for idx, s in enumerate(items) if s), None)
        last_idx = next((idx for idx in range(len(items) - 1, -1, -1) if items[idx]), None)
        if first_idx is not None and _normalize_pdf_edge_line(items[first_idx]) in rep_headers:
            items[first_idx] = ""
        if (
            last_idx is not None
            and last_idx != first_idx
            and _normalize_pdf_edge_line(items[last_idx]) in rep_footers
        ):
            items[last_idx] = ""
        cleaned_pages.append(items)
    return cleaned_pages


def extract_pdf_text(path: Path) -> str:
    """Extract text from a PDF via poppler `pdftotext`, falling back to optional pypdf / PyPDF2 / pdfplumber."""
    import shutil
    import subprocess

    exe = shutil.which("pdftotext")
    if exe:
        proc = subprocess.run(
            [exe, "-enc", "UTF-8", str(path), "-"],
            capture_output=True,
            timeout=120,
        )
        if proc.returncode != 0:
            raise ValueError(f"pdftotext failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
        return proc.stdout.decode("utf-8", "replace")
    import importlib

    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = importlib.import_module(mod_name)
        except ImportError:
            continue
        reader = mod.PdfReader(str(path))
        return "\f".join((page.extract_text() or "") for page in reader.pages)
    try:
        pdfplumber = importlib.import_module("pdfplumber")
    except ImportError as exc:
        raise ValueError(
            "PDF 需要 pdftotext（poppler-utils）、pypdf、PyPDF2 或 pdfplumber 其中之一才能讀取。"
            "安裝：apt install poppler-utils／brew install poppler／pip install pypdf；"
            "AI 聊天室環境請先自行把 PDF 文字轉存為 .txt 再檢查，或在 Word 另存為 .docx。"
        ) from exc
    with pdfplumber.open(str(path)) as pdf:
        return "\f".join((page.extract_text() or "") for page in pdf.pages)


def reflow_pdf_text(text: str) -> str:
    """Rejoin PDF hard-wrapped lines into blank-line separated paragraphs."""
    pages: list[list[str]] = []
    for page in text.split("\f"):
        page_lines: list[str] = []
        for raw in page.splitlines():
            s = raw.replace("\u00a0", " ").strip()
            if s and PDF_PAGE_NUM_RE.match(s):
                continue
            page_lines.append(s)
        pages.append(page_lines)

    lines: list[str] = []
    for page_lines in _strip_pdf_repeated_edges(pages):
        lines.extend(page_lines)
        lines.append("")

    widths = sorted(len(x) for x in lines if len(x) >= 8)
    full_width = widths[int(len(widths) * 0.75)] if widths else 40

    out: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            out.extend(["".join(buf), ""])
        buf.clear()

    for s in lines:
        if not s:
            # PDF blank lines often appear mid-paragraph; only break after sentence end
            if buf and PDF_PARA_END_RE.search(buf[-1]):
                flush()
            continue
        if PDF_BULLET_RE.match(s):
            flush()
            buf.append("- " + PDF_BULLET_RE.sub("", s))
            continue
        if len(s) <= 50 and infer_tw_heading_level(s) is not None:
            flush()
            out.extend([s, ""])
            continue
        if buf and buf[-1][-1].isascii() and buf[-1][-1].isalnum() and s[0].isascii() and s[0].isalnum():
            buf.append(" ")
        buf.append(s)
        if PDF_PARA_END_RE.search(s) and len(s) < full_width * 0.85:
            flush()
    flush()
    return "\n".join(out)


PDF_URI_LITERAL_RE = re.compile(rb"/URI\s*\(((?:\\.|[^\\()]|\([^()]*\))*)\)")
PDF_URI_HEX_RE = re.compile(rb"/URI\s*<([0-9A-Fa-f\s]+)>")
PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)


def _unescape_pdf_literal(raw: bytes) -> str:
    raw = re.sub(rb"\\\r?\n", b"", raw)
    raw = re.sub(rb"\\([\\()])", rb"\1", raw)
    return raw.decode("utf-8", "replace").strip()


def extract_pdf_hyperlinks(path: Path) -> list[tuple[str, str]]:
    """Zero-dependency extractor for PDF /URI annotations (literal, hex, and Flate-compressed streams)."""
    import zlib

    data = path.read_bytes()
    chunks = [data]
    for m in PDF_STREAM_RE.finditer(data):
        try:
            dec = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        if b"/URI" in dec:
            chunks.append(dec)

    links: list[tuple[str, str]] = []
    seen: set[str] = set()
    for chunk in chunks:
        for m in PDF_URI_LITERAL_RE.finditer(chunk):
            url = _unescape_pdf_literal(m.group(1))
            if url.lower().startswith(("http://", "https://")) and url not in seen:
                seen.add(url)
                links.append((url, "PDF 隱藏超連結"))
        for m in PDF_URI_HEX_RE.finditer(chunk):
            hex_clean = re.sub(rb"\s+", b"", m.group(1))
            if len(hex_clean) % 2 == 0:
                url = bytes.fromhex(hex_clean.decode("ascii")).decode("utf-8", "replace").strip()
                if url.lower().startswith(("http://", "https://")) and url not in seen:
                    seen.add(url)
                    links.append((url, "PDF 隱藏超連結"))
    return links


def load_paper_pdf(path: Path) -> PaperDoc:
    text = extract_pdf_text(path)
    if count_cjk_and_words(text) < 50:
        raise ValueError("PDF 幾乎沒有可擷取文字（可能是掃描影像檔），請改用原始 .docx 或先做 OCR。")
    doc = load_paper_text(reflow_pdf_text(text))
    doc.hyperlinks = extract_pdf_hyperlinks(path)
    return doc


def load_paper(path: Path) -> PaperDoc:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return load_paper_docx(path)
    if suffix == ".pdf":
        return load_paper_pdf(path)
    if suffix in {".md", ".markdown", ".txt"}:
        return load_paper_markdown(path)
    raise ValueError(f"Unsupported paper format: {suffix} (use .md, .txt, .docx, or .pdf)")


# ---------------------------------------------------------------------------
# Slide loaders (.pptx, .pdf, .md, .txt)
# ---------------------------------------------------------------------------

SLIDE_REFERENCES_RE = re.compile(
    r"(參考文獻|參考書目|引用文獻|參考資料|Q\s*&\s*A|敬請指教|感謝聆聽|謝謝指教|Thank\s*You)",
    re.IGNORECASE,
)
SLIDE_OUTLINE_RE = re.compile(
    r"(大綱|目錄|簡報架構|報告架構|報告大綱|報告流程|議程|研究架構與時間分配|研究架構與配時|Agenda|Outline)",
    re.IGNORECASE,
)
SLIDE_CONCLUSION_RE = re.compile(
    r"(結論|結語|研究結果|研究發現|核心發現|修法建議|政策建議|實務建議|具體建議|改革建議|"
    r"未來展望|展望與建議|總結與展望|研究貢獻|總結|小結|Conclusion|Findings|Take\s*Home|Summary|Recommendations)",
    re.IGNORECASE,
)
SLIDE_BACKGROUND_RE = re.compile(
    r"(法制史|立法沿革|制度沿革|歷史沿革|發展歷程|制度演變|沿革|"
    r"研究背景|研究動機|問題背景|背景介紹|文獻回顧|先行研究|基礎概念|定義與沿革|"
    r"Background|History|Literature Review)",
    re.IGNORECASE,
)
SLIDE_CORE_RE = re.compile(
    r"(研究架構|分析架構|論述脈絡|研究設計|問題意識|核心爭點|爭點|"
    r"實務見解|判決|評析|本文見解|比較法|法理|論證|案例分析|資料分析|實證|討論|檢討|Analysis|Methodology)",
    re.IGNORECASE,
)


def classify_slide_role(index: int, total: int, title: str, body: str) -> str:
    if (
        index == 1
        and total >= 3
        and not SLIDE_BACKGROUND_RE.search(title)
        and not SLIDE_CONCLUSION_RE.search(title)
        and not re.match(r"^第\s*1\s*頁", title)
        and count_cjk_and_words(body) <= 60
    ):
        return "cover"
    if SLIDE_REFERENCES_RE.search(title):
        return "references"
    if SLIDE_OUTLINE_RE.search(title):
        return "outline"
    if SLIDE_CONCLUSION_RE.search(title):
        return "conclusion"
    if SLIDE_BACKGROUND_RE.search(title):
        return "background"
    if SLIDE_CORE_RE.search(title):
        return "core"
    # Fallback using body hints
    if index == total and SLIDE_REFERENCES_RE.search(body):
        return "references"
    if SLIDE_CONCLUSION_RE.search(body[:80]):
        return "conclusion"
    if SLIDE_BACKGROUND_RE.search(body[:80]):
        return "background"
    return "core"


def _resolve_pptx_slide_paths(zf: zipfile.ZipFile) -> list[str]:
    names = set(zf.namelist())
    if "ppt/presentation.xml" in names and "ppt/_rels/presentation.xml.rels" in names:
        p_ns = {
            "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        }
        rel_ns = {"rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
        rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        rid_to_target: dict[str, str] = {}
        for rel in rels_root.findall("rel:Relationship", rel_ns):
            rid = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "")
            if rid and target:
                norm = os.path.normpath(os.path.join("ppt", target)).replace("\\", "/")
                rid_to_target[rid] = norm
        pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
        ordered: list[str] = []
        for sld_id in pres_root.findall(".//p:sldIdLst/p:sldId", p_ns):
            rid = sld_id.attrib.get(f"{{{p_ns['r']}}}id", "")
            target = rid_to_target.get(rid)
            if target and target in names:
                ordered.append(target)
        if ordered:
            return ordered

    fallback = [
        n for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n)
    ]
    fallback.sort(key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)))  # type: ignore[union-attr]
    return fallback


def _build_slides(
    parsed_raw: list[tuple[str, list[str], list[str], list[str], str]],
    supports_notes: bool = True,
) -> list[Slide]:
    total = len(parsed_raw)
    result: list[Slide] = []
    for idx, (title, bullets, table_rows, long_table_cells, notes) in enumerate(parsed_raw, start=1):
        body_text = "\n".join(bullets + table_rows)
        combined = f"{title}\n{body_text}".strip()
        role = classify_slide_role(idx, total, title, body_text)
        result.append(
            Slide(
                index=idx,
                title=title or f"（第 {idx} 頁無標題）",
                bullets=bullets,
                body_text=body_text,
                notes=notes,
                char_count=count_cjk_and_words(combined),
                notes_spoken_units=count_spoken_units(notes),
                role=role,
                long_table_cells=long_table_cells,
                supports_notes=supports_notes,
            )
        )
    return result


def load_slides_pptx(path: Path) -> list[Slide]:
    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    slides_raw: list[tuple[str, list[str], list[str], list[str], str]] = []
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        slide_paths = _resolve_pptx_slide_paths(zf)
        for spath in slide_paths:
            root = ET.fromstring(zf.read(spath))
            title = ""
            bullets: list[str] = []
            table_rows: list[str] = []
            long_table_cells: list[str] = []

            for sp in root.findall(".//p:sp", ns):
                ph = sp.find(".//p:nvSpPr/p:nvPr/p:ph", ns)
                ph_type = ph.attrib.get("type", "") if ph is not None else ""
                if ph_type in {"sldNum", "dt", "ftr", "hdr"}:
                    continue

                para_lines: list[str] = []
                for p in sp.findall(".//p:txBody/a:p", ns):
                    t_joined = "".join(
                        t.text for t in p.findall(".//a:t", ns) if t.text
                    ).strip()
                    if t_joined:
                        para_lines.append(t_joined)
                if not para_lines:
                    continue

                if ph_type in {"title", "ctrTitle"} and not title:
                    title = " ".join(para_lines)
                else:
                    bullets.extend(para_lines)

            # Collect table rows separately from bullets so compact comparison tables
            # do not trip bullet-count limits, while >60-char cells still trip R5A.
            for tr in root.findall(".//a:tbl/a:tr", ns):
                row_cells: list[str] = []
                for tc in tr.findall("a:tc", ns):
                    cell_text = "".join(
                        t.text for t in tc.findall(".//a:t", ns) if t.text
                    ).strip()
                    if cell_text:
                        row_cells.append(cell_text)
                        if count_cjk_and_words(cell_text) > 60:
                            long_table_cells.append(cell_text)
                if row_cells:
                    table_rows.append("｜".join(row_cells))

            if not title and bullets:
                title = bullets.pop(0)

            # Resolve speaker notes via slide .rels
            notes = ""
            rel_path = os.path.join(
                os.path.dirname(spath), "_rels", os.path.basename(spath) + ".rels"
            ).replace("\\", "/")
            if rel_path in names:
                rels_root = ET.fromstring(zf.read(rel_path))
                for rel in rels_root.findall("rel:Relationship", ns):
                    rtype = rel.attrib.get("Type", "")
                    if "notesSlide" in rtype:
                        target = rel.attrib.get("Target", "")
                        npath = os.path.normpath(
                            os.path.join(os.path.dirname(spath), target)
                        ).replace("\\", "/")
                        if npath in names:
                            nroot = ET.fromstring(zf.read(npath))
                            note_parts: list[str] = []
                            for nsp in nroot.findall(".//p:sp", ns):
                                nph = nsp.find(".//p:nvSpPr/p:nvPr/p:ph", ns)
                                nph_type = nph.attrib.get("type", "") if nph is not None else ""
                                if nph_type == "sldNum":
                                    continue
                                for np in nsp.findall(".//p:txBody/a:p", ns):
                                    nt = "".join(
                                        t.text for t in np.findall(".//a:t", ns) if t.text
                                    ).strip()
                                    if nt:
                                        note_parts.append(nt)
                            notes = "\n".join(note_parts)
                        break

            slides_raw.append((title, bullets, table_rows, long_table_cells, notes))

    return _build_slides(slides_raw)


def load_slides_markdown(path: Path) -> list[Slide]:
    raw = read_text_auto(path)
    if re.search(r"^---+\s*$", raw, re.MULTILINE):
        chunks = [c.strip() for c in re.split(r"^---+\s*$", raw, flags=re.MULTILINE) if c.strip()]
    else:
        chunks = [
            c.strip()
            for c in re.split(r"(?=^#{1,2}\s+)", raw, flags=re.MULTILINE)
            if c.strip()
        ]

    parsed_raw: list[tuple[str, list[str], list[str], list[str], str]] = []
    for chunk in chunks:
        notes_parts: list[str] = []

        def _grab_comment(m: re.Match[str]) -> str:
            notes_parts.append(m.group(1).strip())
            return ""

        chunk = re.sub(
            r"<!--\s*(?:notes?|講稿|口說重點)[：:]?\s*(.*?)-->",
            _grab_comment,
            chunk,
            flags=re.DOTALL | re.IGNORECASE,
        )

        title = ""
        bullets: list[str] = []
        table_rows: list[str] = []
        long_table_cells: list[str] = []
        in_notes_block = False
        for line in chunk.splitlines():
            s = line.strip()
            if not s:
                continue
            if re.match(r"^(?:#{2,4}\s*)?(?:\*\*)?(?:講稿|口說重點|備忘稿|Speaker Notes?)(?:\*\*)?[：:]?\s*$", s, re.IGNORECASE):
                in_notes_block = True
                continue
            m_inline_note = re.match(
                r"^(?:>\s*)?(?:\*\*)?(?:講稿|口說重點|備忘稿|Notes?)(?:\*\*)?[：:]\s*(.+)$",
                s,
                re.IGNORECASE,
            )
            if m_inline_note:
                notes_parts.append(strip_markdown_inline(m_inline_note.group(1)))
                continue
            if in_notes_block:
                notes_parts.append(strip_markdown_inline(s.lstrip("> ").strip()))
                continue

            m_hd = MD_HEADING_RE.match(s)
            if m_hd and not title:
                title = strip_markdown_inline(m_hd.group(2))
                continue
            if s.startswith("|") and s.endswith("|"):
                if not re.match(r"^\|[\s:|-]+\|$", s):
                    cells = [strip_markdown_inline(c.strip()) for c in s.strip("|").split("|") if c.strip()]
                    for c in cells:
                        if count_cjk_and_words(c) > 60:
                            long_table_cells.append(c)
                    if cells:
                        table_rows.append("｜".join(cells))
                continue
            m_b = MD_BULLET_RE.match(line)
            if m_b:
                bullets.append(strip_markdown_inline(m_b.group(1)))
            else:
                bullets.append(strip_markdown_inline(s))

        if not title and bullets:
            title = bullets.pop(0)
        parsed_raw.append((title, bullets, table_rows, long_table_cells, "\n".join(notes_parts).strip()))

    return _build_slides(parsed_raw)


def _looks_like_markdown_slides(path: Path) -> bool:
    """Detect whether a .md/.txt file passed to `drill` is a slide deck rather than a paper."""
    if path.suffix.lower() not in {".md", ".markdown", ".txt"}:
        return False
    raw = read_text_auto(path)
    hr_count = len(re.findall(r"^---+\s*$", raw, re.MULTILINE))
    has_slide_notes = bool(
        re.search(r"<!--\s*(?:notes?|講稿|口說重點)|^(?:講稿|備忘稿|Speaker Notes?)[：:]", raw, re.MULTILINE | re.IGNORECASE)
    )
    if has_slide_notes and hr_count >= 1:
        return True
    if hr_count >= 2:
        chunks = [c.strip() for c in re.split(r"^---+\s*$", raw, flags=re.MULTILINE) if c.strip()]
        long_prose = sum(
            1
            for line in raw.splitlines()
            if line.strip()
            and not line.strip().startswith(("#", "-", "*", "+", "|", ">", "<!--"))
            and count_cjk_and_words(line.strip()) >= 70
        )
        if len(chunks) >= 3 and long_prose <= 1:
            return True
    return False


def load_slides_pdf(path: Path) -> list[Slide]:
    raw = extract_pdf_text(path)
    pages: list[list[str]] = []
    for page in raw.split("\f"):
        page_lines: list[str] = []
        for line in page.splitlines():
            s = line.replace("\u00a0", " ").strip()
            if s and PDF_PAGE_NUM_RE.match(s):
                continue
            page_lines.append(s)
        pages.append(page_lines)

    parsed_raw: list[tuple[str, list[str], list[str], list[str], str]] = []
    total_units = 0
    for page_lines in _strip_pdf_repeated_edges(pages):
        cleaned: list[str] = []
        for s in page_lines:
            if not s:
                continue
            item = PDF_BULLET_RE.sub("", s).strip()
            m_md = MD_BULLET_RE.match(item)
            if m_md:
                item = m_md.group(1).strip()
            if item:
                cleaned.append(item)
        if not cleaned:
            continue
        title = cleaned[0]
        bullets = cleaned[1:]
        total_units += count_cjk_and_words(" ".join(cleaned))
        parsed_raw.append((title, bullets, [], [], ""))

    if not parsed_raw or total_units < 10:
        raise ValueError(
            "PDF 簡報幾乎沒有可擷取文字（可能是純圖片匯出檔），請改用原始 .pptx 或匯出含文字層之 PDF。"
        )
    return _build_slides(parsed_raw, supports_notes=False)


def _looks_like_pdf_slides(path: Path) -> bool:
    """Conservatively detect whether a standalone .pdf passed to `drill` is a slide deck."""
    if path.suffix.lower() != ".pdf":
        return False
    raw = extract_pdf_text(path)
    pages = [p for p in raw.split("\f") if count_cjk_and_words(p) > 0]
    if len(pages) < 3:
        return False
    avg_units = sum(count_cjk_and_words(p) for p in pages) / len(pages)
    return avg_units <= 160


def load_slides(path: Path) -> list[Slide]:
    suffix = path.suffix.lower()
    if suffix == ".pptx":
        return load_slides_pptx(path)
    if suffix == ".pdf":
        return load_slides_pdf(path)
    if suffix in {".md", ".markdown", ".txt"}:
        return load_slides_markdown(path)
    raise ValueError(f"Unsupported slides format: {suffix} (use .pptx, .pdf, .md, or .txt)")


# ---------------------------------------------------------------------------
# Paper audit rules (R1-R4, R6-R8)
# ---------------------------------------------------------------------------

# R1: Conclusion-first sentence opener (English topic-sentence style in Chinese prose)
R1_VERDICT_RE = re.compile(
    r"(未必(?:等於|構成|成立|屬於|適用|意味|代表|等同|必然|當然|享有|具有|負有|承擔|違反|侵害|免除)|"
    r"並非(?:單純|必然|當然|等同|僅限|唯一|絕對|毫無)|"
    r"(?:不|絕非|難謂)(?:等於|代表|意味|構成|等同)|"
    r"(?:本質|實質|核心|關鍵)上?(?:係|是|在於|並非|乃)|"
    r"真正(?:的|之)?(?:問題|關鍵|爭點|核心)(?:在於|是)|"
    r"顯然(?:不|已|具有|無法|不足)|"
    r"無疑(?:是|構成|屬於)|"
    r"^(?:換言之|簡言之|總結而言|總之|質言之)[，,])"
)
R1_ISSUE_FRAME_RE = re.compile(
    r"(是否|如何|爭點在於|問題在於|第\s*\d+\s*條|判決|見解|脈絡|探討|檢視|茲分述|以下分述|如下)"
)
R1_REASONING_RE = re.compile(
    r"(因為|係因|理由在於|蓋|觀諸|依據|依.{0,12}第\s*\d+\s*條|判決指出|法院認為|"
    r"構成要件|要件|乃因|源自|推論|由.{1,10}觀之|細繹|理由係|主因|"
    r"迴歸(?:結果|分析|模型)|實證(?:結果|發現|顯示)|統計(?:上)?顯著|資料顯示|訪談.{0,6}顯示|模型顯示)"
)

# R2: Paragraph-ending boilerplate hedge / disclaimer
R2_DISCLAIMER_RE = re.compile(
    r"(尚不足(?:以)?(?:代表|說明|證明|推論|認定|形成|構成|反映|涵蓋|確立)|"
    r"仍(?:有待|待|需|須)(?:進一步)?(?:觀察|檢驗|商榷|釐清|累積|發展|探討|研究|實務驗證)|"
    r"難(?:以)?(?:一概而論|逕予認定|驟下定論|據以推論|代表整體|全面反映)|"
    r"未必(?:能|可)?(?:全面|完全|直接)?(?:代表|適用|反映|推及|等同)|"
    r"不可一概而論|"
    r"仍須視個案(?:情形|情況|事實|具體狀況)?而定|"
    r"具體(?:仍)?須視個案(?:認定|判斷|情形)|"
    r"尚非定論|仍有(?:討論|商榷|斟酌)(?:之)?(?:空間|餘地)|非無討論空間|"
    r"固定(?:的|之)?司法趨勢)"
)
R2_HEDGE_OPEN_RE = re.compile(
    r"^(?:不過|然而|但是|惟|固然|儘管如此|話雖如此|平心而論|"
    r"值得注意的是|須注意的是|需要指出的是|不可否認的是)[，,、]?"
)
R2_CONCRETE_SCOPE_RE = re.compile(
    r"(第\s*\d+\s*條|\d{2,3}\s*年度?.{1,8}字第\s*\d+\s*號|釋字第\s*\d+\s*號|\d{4}\s*年|修法|"
    r"因.{2,24}(?:故|致|而)|係因|僅及於|限於.{2,16}(?:要件|情形|類型)|射程)"
)
R2_SUBSTANTIVE_PIVOT_RE = re.compile(
    r"[，,；;]\s*(?:但|惟|而係|而是|然而|因此|故|所以|本文試|本文擬|本研究|其根源在於|並(?:借鏡|提出|指出|主張|建議))"
)

# R3: Vague comparative / ungrounded differences
R3_VAGUE_COMPARE_RE = re.compile(
    r"((?:兩國|台[美德日歐中韓]|臺[美德日歐中韓]|我國與.{1,6}|雙方|各國|兩者|二者|中外|英美與大陸法系)"
    r"(?:的|之)?(?:出發點|立法背景|制度設計|規範邏輯|思維|立場|價值取向|文化脈絡|"
    r"運作方式|法制環境|國情|法制結構|規範方向|核心理念)"
    r"(?:有所不同|不同|存在差異|截然不同|各有側重|有所區別|大相逕庭|不盡相同|有所差異)|"
    r"基於(?:國情|背景|制度|文化|歷史|法制)(?:的)?(?:不同|差異)|"
    r"(?:兩國|雙方|各國|兩者|二者|學說|實務|甲說|乙說|各說|制度|模式|立法|政策)[^。！？]{0,8}(?:各有|各具)(?:其)?(?:優缺點|利弊|特色|側重|考量|千秋)|"
    r"(?:各有|各具)(?:其)?(?:優缺點|利弊|千秋)|有利有弊)"
)
R3_VAGUE_DEGREE_RE = re.compile(
    r"((?:存在|具有|產生|造成|帶來)一定(?:程度)?(?:的|之)?(?:差異|影響|效果|衝擊|關聯|風險|限制)|"
    r"在(?:某種程度|一定程度|某種意義)上)"
)
R3_PAIRED_CONTRAST_RE = re.compile(
    r"(前者.{2,40}後者|相較於|反觀|相較之下|我國採.{2,30}(?:而|反觀)|"
    r"不同於.{1,15}(?:採|以|將))"
)
R3_CONCRETE_ANCHOR_RE = re.compile(
    r"(第\s*\d+\s*條|判決|裁定|釋字|從屬性|條款|規定|構成要件|保護法益|舉證責任|主管機關|"
    r"審查標準|法定刑|程序要件|賠償範圍|監理機制|授權依據|處罰範圍|義務|門檻|指標|\d+(?:\.\d+)?%)"
)

# R4: Authority stacking & missing own legal analysis
R4_AUTHORITY_RE = re.compile(
    r"(?:(?:最高法院|最高行政法院|臺灣高等法院|高等法院|臺灣.{1,3}地方法院|地方法院|憲法法庭|智慧財產及商業法院|智慧財產法院|懲戒法院)?"
    r"\s*(?<!\d)\d{2,3}\s*年度?\s*[^\s，。；、（）()釋]{1,8}字第\s*\d+\s*號(?:刑事|民事|行政)?(?:判決|裁定|判例)?|"
    r"(?:最高法院|最高行政法院|臺灣高等法院|高等法院|地方法院)"
    r"\s*(?<!\d)\d{2,3}\s*(?:台上|台抗|台簡|台非|上字|勞上|訴字|判字|裁字|簡上|易字|矚上)\s*\d+(?:\s*號)?(?:判決|裁定|判例)?|"
    r"(?:司法院)?釋字第\s*\d+\s*號(?:解釋)?|"
    r"(?:憲法法庭\s*)?(?:(?<!\d)\d{2,3}\s*年度?\s*)?憲[判裁]字第\s*\d+\s*號(?:判決|裁定)?|"
    r"大法庭(?:裁定)?|"
    r"法律座談會(?:研討結果|意見)?|"
    r"(?:民事|刑事)庭會議決議|庭長法官聯席會議決議|"
    r"(?:金管會|法務部|財政部|經濟部|內政部|行政院).{0,10}(?:函釋|令|函(?!請|覆|復|送|轉|知|報|詢|示|文)))"
)
R4_DOCKET_CORE_RE = re.compile(
    r"((?<!\d)\d{2,3}年度?[^\s，。；、（）()釋]{1,8}字第\d+號|"
    r"(?<!\d)\d{2,3}(?:台上|台抗|台簡|台非|上字|勞上|訴字|判字|裁字|簡上|易字|矚上)\d+|"
    r"釋字第\d+號|憲[判裁]字第\d+號)"
)
R4_FOOTNOTE_PARA_RE = re.compile(
    r"(?:^\s*(?:\d{1,3}\s*)?(?:參見|參閱|同旨|另參|詳參|參照|見前註|同前註|前揭註|請參)|"
    r"同前註\s*\d+|前揭註\s*\d+|頁\s*\d{1,4}\s*[-–—]\s*\d{1,4}|意旨參照)"
)
R4_SAME_CASE_PROC_RE = re.compile(
    r"(一審|二審|三審|原審|前審|更[一二三四五]?審|歷審|發回更審|確定終局(?:判決|裁判)|原因案件|併案審理|合併審理|聲請人)"
)
CASE_SUMMARY_SECTION_RE = re.compile(
    r"(案例事實|事實概要|本案事實|案件事實|案情(?:簡介|概要|事實|經過)|"
    r"判決(?:摘要|要旨|經過|內容)|裁判(?:摘要|要旨|經過)|"
    r"本案(?:經過|背景|摘要)|訴訟經過|歷審(?:見解|裁判|經過))"
)
R4_ANALYSIS_RE = re.compile(
    r"(本文(?:認為|以為|主張|肯認|贊同|反對|質疑|採|擬採|評析|觀察|認為應|認為此)|"
    r"本研究(?:認為|以為|主張|評析|發現|證實)|"
    r"筆者(?:認為|以為|主張)|管見|本文見解|"
    r"值得商榷|有待商榷|未盡周延|論證(?:上)?(?:有|存|略嫌|欠缺|漏洞|矛盾|跳躍)|"
    r"忽略(?:了)?|混淆(?:了)?|過度擴張|失之過寬|失之過嚴|架空|背離|"
    r"違反.{1,12}原則|欠缺(?:說理|明確標準|正當性)|"
    r"細繹(?:該|本|上開)?(?:判決|理由|見解)|深入檢視|反面推論|"
    r"若採此(?:說|見解)|恐(?:將)?導致|將衍生|相較於(?:此|前說|實務)|評析|"
    r"(?:本|該|原審|最高法院)?判決(?:並未|未就|可資贊同|值得肯定|容有疑義|尚難贊同|難謂妥適|尚屬妥適|洵屬)|"
    r"可資贊同|殊值贊同|尚難贊同|值得肯定|誠值肯定|應予肯定|容有疑義|難謂妥適|殊值商榷|誠非無疑|"
    r"建議(?:主管機關|修法|政府|採行|增訂|修正)|爰建議|宜(?:修法|檢討|明定|評估)|癥結在於|核心問題在於|顯見|不難發現)"
)
R4_SOCIAL_ANALYSIS_RE = re.compile(
    r"(實證(?:結果|發現|分析|顯示)|迴歸(?:結果|分析|模型)|統計(?:上)?(?:顯著|顯示)|"
    r"訪談(?:資料|受訪者)?(?:顯示|指出|反映)|田野(?:觀察|資料)|"
    r"支持(?:本)?假設|推翻(?:本)?假設|驗證(?:了)?|"
    r"與既有文獻(?:相比|不同|一致|有所出入)|填補.{0,10}缺口|"
    r"本研究(?:發現|指出|主張|認為|顯示|推論|證實)|由此可見|據此推論)"
)
R4_SUMMARY_RE = re.compile(
    r"(實務見解(?:認為|指出|多採)|學說(?:上有|分為|見解)|肯定說|否定說|折衷說|"
    r"甲說|乙說|丙說|依.{1,14}第\s*\d+\s*條規定|判決(?:指出|認為|意旨)|座談會(?:意見|認為|決議)|"
    r"多數說|少數說)"
)

# R6: Research limitations appearing in Conclusion
R6_LIMITATION_RE = re.compile(
    r"(研究限制|(?:本文|本報告|本研究)(?:之|的)?限制|研究範圍(?:之|的)?限制|"
    r"(?:受)?限於(?:篇幅|時間|資料|語言|能力|樣本|研究範圍|研究條件)|"
    r"(?:本文|本報告|本研究).{0,14}(?:未能|無法|尚難)(?:納入|涵蓋|深入探討|觸及|全面檢視|完整分析)|"
    r"(?:未來|後續)研究.{0,14}(?:限制|補足|彌補|克服|有待進一步(?:補足|彌補|克服)))"
)
R6_INTRO_SCOPE_RE = re.compile(r"(研究範圍|研究限制|本文範圍|研究方法|研究界限)")

# R7: Foreign-language translation verifiability & comparative-law rationale
JURISDICTION_SPECS: list[tuple[str, set[str], re.Pattern[str], re.Pattern[str]]] = [
    # (label, acceptable_langs, mention_re, original_anchor_re)
    (
        "德國法",
        {"de"},
        re.compile(r"(德國法(?!蘭|國)|德國刑法|德國民法|德國銀行法|德國基本法|德國聯邦|德國實務|德國學說|\bBGB\b|\bStGB\b|\bKWG\b|\bBGH\b|\bBVerfG\b)"),
        re.compile(r"(\b(?:BGB|StGB|KWG|GG|BGH|BVerfG|Abs\.|Rn\.|NJW|JZ|ZAG)\b|§\s*\d+)"),
    ),
    (
        "日本法",
        {"ja"},
        re.compile(r"(日本法(?!國)|日本刑法|日本民法|日本銀行法|日本實務|日本學說|日本最高裁判所|日本資金決濟法)"),
        re.compile(r"(最高裁|判時|判タ|民集|刑集|[\u3040-\u30ff]{2,})"),
    ),
    (
        "法國法",
        {"fr"},
        re.compile(r"(法國法(?!雷|郎|蘭|國)|法國刑法|法國民法|法國憲法委員會|Cour de cassation)"),
        re.compile(r"\b(?:Code civil|Code pénal|Cour de cassation|Conseil constitutionnel|art\.)\b"),
    ),
    (
        "韓國法",
        {"ko"},
        re.compile(r"(韓國法(?!國)|南韓法(?!國)|韓國刑法|韓國民法|韓國憲法法院|韓國實務)"),
        re.compile(r"([\uac00-\ud7a3]{2,}|대법원|헌법재판소)"),
    ),
    (
        "瑞士法",
        {"de", "fr"},
        re.compile(r"(瑞士法(?!郎|國)|瑞士民法|瑞士債務法|瑞士刑法)"),
        re.compile(r"\b(?:ZGB|OR|StGB|BGE|Art\.)\b"),
    ),
    (
        "英美／歐盟法",
        {"en"},
        re.compile(r"(美國法(?!國)|英國法(?!國)|美國聯邦|英國普通法|歐盟法(?!國)|歐盟指令|歐盟規則)"),
        re.compile(r"\b(?:U\.S\.C\.|U\.S\.|F\.\d+d|Act|Directive|Regulation|GDPR|PSD2|v\.)\b"),
    ),
]
R7_OUTLIER_RE = re.compile(
    r"(奈及利亞|尼日利亞|肯亞|南非|巴西|阿根廷|墨西哥|俄羅斯|土耳其|伊朗|印尼|越南|泰國|印度|沙烏地|巴基斯坦)"
    r"(?:法(?!國)|刑法|民法|憲法|法院|法制|制度|規範|立法|實務|銀行法|條文)"
)
R7_SECONDARY_RE = re.compile(r"(轉引自|參見.{1,16}(?:著|撰|譯)|國內文獻|國內學說|中文文獻|二手文獻)")
R7_FOOTNOTE_SECONDARY_RE = re.compile(
    r"(轉引自|國內文獻|國內學說|中文文獻|二手文獻|譯[，,。]|著[，,、。《]|"
    r"\b(?:Journal|Review|Press|University|et al\.)\b)"
)
R7_RATIONALE_RE = re.compile(
    r"(選取.{0,14}(?:作為)?比較|選擇.{0,14}(?:法制|作為比較|之理由)|"
    r"比較(?:法|對象).{0,14}(?:選樣|選定|理由|原因)|"
    r"法制繼受|繼受脈絡|立法例之選定|之所以(?:選擇|參考|比較))"
)
R7_EXCLUSION_CLAUSE_RE = re.compile(
    r"(?:未能|未|不|無從|難以|排除|不予)(?:納入|探討|討論|涵蓋|涉及|分析|比較)[^。！？；]{0,28}|"
    r"[^。！？；]{0,28}(?:非屬本文|不在本文|暫不討論|從略|不予討論)"
)

# R8: Taiwan academic AI slop, Mainland slips, legal precision traps & format checks
R8_MAINLAND_TERMS: dict[str, str] = {
    "司法實踐": "司法實務",
    "裁判文書": "裁判書",
    "域外法": "外國法／比較法",
    "頂層設計": "整體制度架構／上位規範設計",
    "抓手": "政策工具／切入機制",
    "賦能": "強化／授予能力",
    "倒逼": "迫使／促使",
    "底層邏輯": "核心法理／基本原則",
    "高質量": "高品質",
    "系統性重構": "全面檢討修正",
    "可持續": "永續",
    "政策落地": "政策落實",
    "資源對接": "資源銜接／整合",
    "民事起訴書": "民事起訴狀（台灣民事當事人遞交法院應稱起訴狀；檢察官刑事方稱起訴書）",
    "罰款": "刑事「罰金」、行政「罰鍰」或契約「違約金」（依法律性質區分）",
    "訴訟時效": "消滅時效（民法）或追訴權／行刑權時效（刑法）",
    "過錯責任": "過失責任",
    "法人代表": "法定代理人／法人代表人",
    "合同": "契約（台灣法學僅「合同行為」為正式術語）",
    "數據庫": "資料庫",
    "信息": "資訊／訊息",
}
R8_MAINLAND_TERM_PATTERNS: dict[str, re.Pattern[str]] = {
    "合同": re.compile(r"合同(?!行為)"),
    "信息": re.compile(r"信息(?!素)"),
}
R8A_QUOTE_AND_BOOK_RE = re.compile(r"「[^」]{1,160}」|『[^』]{1,160}』|《[^》]{1,80}》")
R8A_PRC_CONTEXT_RE = re.compile(
    r"(?:中國大陸|中華人民共和國|大陸民法典|大陸刑法|大陸地區|大陸法制|最高人民法院|對岸法制|中國法制|兩岸(?:法制|民法|刑法|比較))"
)
R8_CLICHE_PAIR_RE = re.compile(r"(不僅.{1,30}(?:更|也|還)是|不是.{1,25}而是)")
R8_CLICHE_FILLER_RE = re.compile(r"(值得注意的是|不可否認的是|顯而易見的是|綜上所述|總而言之)")
R8_CLICHE_OPENER_RE = re.compile(r"^(在.{1,18}的背景下|從.{1,18}的角度來看|隨著.{1,18}的發展)")
R8_DIRECTION_FILLER_RE = re.compile(r"(在這個議題上|從某種程度上|在台灣脈絡下|就某種意義而言)")
R8_BUZZWORD_RE = re.compile(r"(框架|至關重要|不可或缺)")
R8_FIRSTLY_RE = re.compile(r"首先")
R8_HEADING_COLON_RE = re.compile(r"(：|(?<!\d)(?<!https)(?<!http):(?!\d)(?!//))")
R8_CASE_COLON_EXEMPT_RE = re.compile(
    r"(?:^(?:[壹貳參肆伍陸柒捌玖拾一二三四五六七八九十]+[、．.\s]+|（[一二三四五六七八九十\d]+）\s*|\d+[.、．]\s*)?"
    r"(?:案例|實例|個案|附論|補論|評釋對象|評析對象|裁判字號|判決字號|案件事實|本案爭點|相關法條|"
    r"題目|主旨|案由|日期|作者|撰稿人|組室|編號|類別|(?:[中英]文)?摘要|關鍵[詞字])[一二三四五六七八九十\d]*\s*[：:]|"
    r"^(?:附[圖表]\s*[一二三四五六七八九十百千\d]*|[圖表]\s*[一二三四五六七八九十百千\d]+)(?:[-–—.．][一二三四五六七八九十\d]+)?\s*[：:]|"
    r"^第\s*[0-9一二三四五六七八九十百千]+(?:條之\s*[0-9一二三四五六七八九十]+|-\d+)?\s*條\s*[：:]|"
    r"[：:]\s*$)"
)
R8_TITLE_CLICHE_RE = re.compile(r"(?:之研究|以.{2,18}為中心之探討)\s*$")

# R9: Citation hygiene, heading hierarchy consistency & citation inventory extractors
R9_YEAR_CONTEXT_RE = re.compile(
    r"(?:西元\s*|\(|（|，\s*)(\d{4})(?:\s*年|\)|）|，)"
)
R9_ACADEMIC_CITE_CUE_RE = re.compile(
    r"(碩士論文|博士論文|學位論文|期刊|學報|月旦|法學評論|大學|出版社|出版|頁|第\d+期|Vol\.|No\.)"
)
R9_HISTORICAL_DOC_RE = re.compile(
    r"(權利法案|憲法|人權宣言|大憲章|大革命|條約|法典|民法典|刑法典|勅令|律令|憲章|朝代|時期|世紀|獨立宣言|和約)"
)
R9_FUTURE_POLICY_RE = re.compile(
    r"(?:20\d\d\s*[-–—~至到]\s*20\d\d|預計|目標|計畫|規劃|願景|淨零|減碳|達成|達\s*\d+|施行|展望|前景|政策目標|調適計畫|年前|之前完成)"
)
R9_URL_RE = re.compile(r"https?://[^\s<>（）「」『』【】｜，。；、\u4e00-\u9fff]+", re.IGNORECASE)
R9_AI_URL_TRACKING_RE = re.compile(
    r"(?:[?&](?:utm_source|ref)=(?:chatgpt(?:\.com)?|openai(?:\.com)?|perplexity(?:\.ai)?|"
    r"claude(?:\.ai)?|gemini(?:\.google\.com)?|copilot(?:\.microsoft\.com)?)(?:&|$)|"
    r"https?://(?:chatgpt\.com/share/|claude\.ai/share/|gemini\.google\.com/share/|perplexity\.ai/search/))",
    re.IGNORECASE,
)
R9_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s<>（）「」『』【】｜，。；、\"'\u4e00-\u9fff]+)", re.IGNORECASE)
R9_ACCESS_DATE_RE = re.compile(r"(瀏覽|檢索|最後瀏覽|查詢日期|accessed|visited)", re.IGNORECASE)
R9_PAGE_RE = re.compile(r"(頁|p\.\s*\d|pp\.\s*\d|\d+\s*[-–—]\s*\d+)")

# Offline Taiwan legal source boundary table (R9E): catches hallucinated article numbers,
# non-existent J.Y. Interpretations (> 813), and impossible Constitutional Court years (< 111).
# Authoritative sources for R9E offline boundary table:
# 1. MOJ National Laws Database Open Data (https://law.moj.gov.tw/api/ch/law/json,
#    ChLaw.json UpdateDate 2026/12/18, 40 canonical statutes verified with 0 mismatches).
# 2. Constitutional Court R.O.C. (https://cons.judicial.gov.tw/): J.Y. Interpretations
#    1..813 (ended 2021-12-24 / ROC 110); Constitutional Court Procedure Act effective
#    ROC 111 (2022-01-04), so 憲判字/憲裁字 start at ROC year 111.
TW_STATUTE_MAX_ARTICLES: dict[str, int] = {
    "中華民國憲法": 175,
    "憲法": 175,
    "中華民國憲法增修條文": 12,
    "憲法增修條文": 12,
    "憲法訴訟法": 95,
    "憲訴法": 95,
    "行政程序法": 175,
    "行程法": 175,
    "行政訴訟法": 308,
    "行訴法": 308,
    "行政罰法": 46,
    "行政執行法": 44,
    "訴願法": 101,
    "國家賠償法": 17,
    "國賠法": 17,
    "地方制度法": 88,
    "地制法": 88,
    "政府資訊公開法": 24,
    "中央法規標準法": 26,
    "中標法": 26,
    "社會秩序維護法": 94,
    "社維法": 94,
    "法院組織法": 115,
    "律師法": 146,
    "民法": 1225,
    "中華民國民法": 1225,
    "民事訴訟法": 640,
    "民訴法": 640,
    "家事事件法": 200,
    "強制執行法": 142,
    "強執法": 142,
    "涉外民事法律適用法": 63,
    "公司法": 449,
    "證券交易法": 183,
    "證交法": 183,
    "銀行法": 140,
    "票據法": 146,
    "保險法": 178,
    "海商法": 153,
    "消費者保護法": 64,
    "消保法": 64,
    "公平交易法": 50,
    "公平法": 50,
    "土地法": 247,
    "刑法": 363,
    "中華民國刑法": 363,
    "刑事訴訟法": 512,
    "刑訴法": 512,
    "國民法官法": 113,
    "洗錢防制法": 31,
    "詐欺犯罪危害防制條例": 58,
    "著作權法": 117,
    "專利法": 159,
    "商標法": 111,
    "勞動基準法": 86,
    "勞基法": 86,
    "性別平等工作法": 40,
    "個人資料保護法": 56,
    "個資法": 56,
}
TW_JY_INTERP_MAX = 813
TW_CONST_JUDGMENT_MIN_ROC_YEAR = 111

R9E_FOREIGN_PREFIX_RE = re.compile(
    r"(?:德國|日本|美國|英國|法國|韓國|南韓|瑞士|中國|大陸|中共|中華人民共和國|"
    r"對岸|歐盟|荷蘭|澳洲|加拿大|新加坡|香港|澳門|奧地利|義大利|西班牙|俄羅斯|巴西|印度|"
    r"外國|國外|他國|各國|聯邦|[\u4e00-\u9fff]州|陸海空軍|軍事)(?:聯邦|現行|舊|新)?$"
)
R9E_FOREIGN_CONTEXT_RE = re.compile(
    r"(?:德國|日本|美國|英國|法國|韓國|南韓|瑞士|中國|大陸|中共|中華人民共和國|"
    r"對岸|歐盟|荷蘭|澳洲|加拿大|新加坡|香港|澳門|奧地利|義大利|西班牙|俄羅斯|巴西|印度|"
    r"外國|國外|他國|各國|加州|紐約州|德州|州監獄|州矯正|聯邦|"
    r"\b(?:CAFC|USPTO|PTAB|SCOTUS|BGH|BVerfG|CJEU|ECtHR|WIPO|EPO|JPO)\b|"
    r"1[78]\d{2}\s*年|190\d\s*年)"
)
R9E_TW_CONTEXT_RE = re.compile(r"(?:我國|台灣|臺灣|中華民國|本國|國內|司法院|最高法院|最高行政法院)")
R9E_STATUTE_PARSE_RE = re.compile(
    r"^([\u4e00-\u9fff]+?)第([0-9一二三四五六七八九十百千零〇]+)(?:條之[0-9一二三四五六七八九十]+|-\d+)?條"
)
R9E_JY_INTERP_RE = re.compile(
    r"(?:司法院|大法官)?釋字第\s*([0-9一二三四五六七八九十百千零〇]+)\s*號"
)
R9E_CONST_JUDGMENT_RE = re.compile(r"(\d{2,4})\s*年度?\s*憲([判裁])字第\s*(\d+)\s*號")

_TW_CN_DIGITS: dict[str, int] = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_TW_CN_UNITS: dict[str, int] = {"十": 10, "百": 100, "千": 1000}


def _parse_tw_number(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    total = 0
    num = 0
    for ch in token:
        if ch in _TW_CN_DIGITS:
            num = _TW_CN_DIGITS[ch]
        elif ch in _TW_CN_UNITS:
            unit = _TW_CN_UNITS[ch]
            total += (num if num else 1) * unit
            num = 0
        else:
            return None
    return total + num


STATUTE_KNOWN_CODES_RE = re.compile(
    r"(?:憲法增修條文|憲法|民法|刑法|行政程序法|行政訴訟法|行政罰法|民事訴訟法|刑事訴訟法|"
    r"勞動基準法|公司法|證券交易法|銀行法|著作權法|專利法|商標法|個人資料保護法|消費者保護法|"
    r"公平交易法|憲法訴訟法|司法院大法官審理案件法|國家賠償法|社會秩序維護法|政府資訊公開法|"
    r"人工智慧基本法|公職人員選舉罷免法|毒品危害防制條例|洗錢防制法|詐欺犯罪危害防制條例|"
    r"性別平等工作法|智慧財產案件審理法|智慧財產及商業法院組織法|稅捐稽徵法|所得稅法|醫療法|藥事法|"
    r"食品安全衛生管理法|食安法|醫材法|氣候變遷因應法|菸害防制法|長期照顧服務法|證券交易稅條例)"
    r"第[0-9一二三四五六七八九十百千]+(?:條之[0-9一二三四五六七八九十]+|-\d+)?條"
    r"(?:第[0-9一二三四五六七八九十]+項)?"
    r"(?:第[0-9一二三四五六七八九十]+款)?"
)
STATUTE_TW_RE = re.compile(
    r"[\u4e00-\u9fff]{1,18}(?:法|條例|通則|規則|辦法|細則|準則|規程|增修條文)\s*"
    r"第\s*[0-9一二三四五六七八九十百千]+(?:條之\s*[0-9一二三四五六七八九十]+|-\d+)?\s*條"
    r"(?:\s*第\s*[0-9一二三四五六七八九十]+\s*項)?"
    r"(?:\s*第\s*[0-9一二三四五六七八九十]+\s*款)?"
)
STATUTE_CLAUSE_SPLIT_RE = re.compile(
    r"(?:依據|依照|構成|增訂|修正|刪除|檢討|落實|違反|適用|參照|參見|準用|規定|涉及|討論|引用|根據|本於|"
    r"檢視|審查|解釋|認為|指出|細繹|回歸|回到|現行|我國|台灣|臺灣|建議|評估|擴大|空間|機制|程度|參與度|時俱進|請求|"
    r"另|屬|且|除|僅|須|應|得|依|按|由|從|以|為|並|亦|對|在|就|於|的|了|著|是|係|乃|將|把|使|令|讓|向|若|如|惟|但|而|故|因|則|即|仍|均|皆|已|未|不|無|非|擬|欲|可|能|會|要|與|及|或)"
)
STATUTE_ANAPHORIC_RE = re.compile(
    r"(?:^(?:本|該|同|前|上開|系爭|相關|此|其|新|舊)?|(?:本|該|同|前|上開|系爭))(?:法|條例|通則|規則|辦法|細則|準則|規程)第"
)
STATUTE_NAME_SUFFIX_RE = re.compile(
    r"^[\u4e00-\u9fff]{2,16}(?:法|條例|通則|規則|辦法|細則|準則|規程|增修條文)第"
)
STATUTE_FOREIGN_RE = re.compile(
    r"(?:\b(?:BGB|StGB|GG|KWG|ZGB|OR|U\.S\.C\.)\s*§+\s*\d+[a-z]?|"
    r"\b(?:Employment Rights Act|GDPR|AI Act|PSD2)(?:\s*\d{4})?(?:,\s*(?:s\.|art\.|Art\.)\s*\d+(?:\(\d+\))?)?)"
)


def _clean_tw_statute(raw: str) -> str:
    compact = re.sub(r"\s+", "", raw)
    m_known = STATUTE_KNOWN_CODES_RE.search(compact)
    if m_known:
        prefix = compact[: m_known.start()]
        if R9E_FOREIGN_PREFIX_RE.search(prefix):
            return ""
        return m_known.group(0)
    if STATUTE_ANAPHORIC_RE.search(compact):
        return ""
    for m in reversed(list(STATUTE_CLAUSE_SPLIT_RE.finditer(compact))):
        candidate = compact[m.end() :]
        if STATUTE_NAME_SUFFIX_RE.match(candidate) and not STATUTE_ANAPHORIC_RE.match(candidate):
            return candidate
    return compact if STATUTE_NAME_SUFFIX_RE.match(compact) else ""


def _scan_foreign_jurisdictions(
    non_ref_paras: Sequence[Paragraph],
    footnotes: Sequence[str],
    table_texts: Sequence[str] = (),
) -> tuple[str, list[dict[str, object]], list[str]]:
    """Shared comparative-law extractor used by both paper audit (R7) and drill."""
    full_non_ref_text = "\n".join(p.section_title + "\n" + p.text for p in non_ref_paras)
    scannable = R7_EXCLUSION_CLAUSE_RE.sub("", full_non_ref_text)
    extra_anchors = [x for x in (*footnotes, *table_texts) if x]
    anchor_corpus = scannable + ("\n" + "\n".join(extra_anchors) if extra_anchors else "")

    detected: list[dict[str, object]] = []
    for label, req_langs, mention_re, anchor_re in JURISDICTION_SPECS:
        matches = list(mention_re.finditer(scannable))
        if not matches:
            continue
        detected.append(
            {
                "jurisdiction": label,
                "required_langs": sorted(req_langs),
                "mentions": len(matches),
                "sample": matches[0].group(0),
                "mention_re": mention_re,
                "has_original_anchor": bool(anchor_re.search(anchor_corpus)),
            }
        )

    outliers = [m.group(0) for m in R7_OUTLIER_RE.finditer(scannable)]
    return full_non_ref_text, detected, outliers


def _authority_dedup_key(raw: str) -> str:
    compact = re.sub(r"\s+", "", raw)
    m_core = R4_DOCKET_CORE_RE.search(compact)
    if m_core:
        return m_core.group(1).replace("年度", "年")
    return compact


def _unique_authority_keys(authorities: Sequence[str]) -> set[str]:
    """Normalize and deduplicate authority citations within a single paragraph."""
    keys: set[str] = set()
    has_grand_chamber_docket = False
    bare_grand_chamber: list[str] = []
    for raw in authorities:
        compact = re.sub(r"\s+", "", raw)
        m_core = R4_DOCKET_CORE_RE.search(compact)
        if m_core:
            core = m_core.group(1).replace("年度", "年")
            if "大字第" in core:
                has_grand_chamber_docket = True
            keys.add(core)
        elif compact in {"大法庭", "大法庭裁定"}:
            bare_grand_chamber.append("大法庭")
        else:
            keys.add(compact)
    if bare_grand_chamber and not has_grand_chamber_docket:
        keys.add("大法庭")
    return keys


def _audit_paper_paragraphs(
    paragraphs: Sequence[Paragraph],
    add: object,
    profile: str = "law",
) -> dict[str, int]:
    counts = {
        "summary_para_count": 0,
        "analysis_para_count": 0,
        "cliche_pair_hits": 0,
        "cliche_filler_hits": 0,
        "cliche_opener_hits": 0,
        "direction_filler_hits": 0,
        "buzzword_hits": 0,
        "firstly_hits": 0,
        "bold_lead_hits": 0,
        "body_bullet_count": 0,
    }

    for idx, p in enumerate(paragraphs):
        if p.section_role == "references":
            continue
        loc = f"{p.section_title} > 第{p.index}段"
        sentences = split_sentences(p.text)
        is_case_summary = bool(CASE_SUMMARY_SECTION_RE.search(p.section_title))

        # R1: Conclusion-first sentence opener (strict in law; relaxed for topic sentences in social
        # and case-fact/holding summary sections in case commentaries)
        if p.section_role == "body" and not p.is_bullet and len(sentences) >= 2 and p.char_count >= 25:
            first_sent = sentences[0]
            rest_text = "".join(sentences[1:])
            first_len = count_cjk_and_words(first_sent)
            if first_len <= 32 and R1_VERDICT_RE.search(first_sent) and not R1_ISSUE_FRAME_RE.search(first_sent):
                has_reasoning = bool(R1_REASONING_RE.search(rest_text))
                if profile == "law":
                    if not has_reasoning and not is_case_summary:
                        add(
                            Finding(
                                rule_id="R1A",
                                severity="BLOCK",
                                location=loc,
                                message="段首直接下結論（英文開門見山 AI 語法），且後文亦欠缺明確推論依據",
                                excerpt=trim_excerpt(first_sent),
                                fix="改為中文層遞／歸納論述：先交代爭點、條文或實務脈絡，展開推論理由後再於段中或段末歸結判斷。",
                            )
                        )
                    else:
                        add(
                            Finding(
                                rule_id="R1A",
                                severity="WARN",
                                location=loc,
                                message="段首偏結論先行（後文已補推論或屬案例事實／裁判要旨節，請確認是否符合法學歸納敘事習慣）",
                                excerpt=trim_excerpt(first_sent),
                                fix="若屬法學論述正文，建議先鋪陳爭點與規範依據再收束判斷；若屬摘要判決要旨或刻意強調主題句可略過。",
                            )
                        )
                elif not has_reasoning:
                    add(
                        Finding(
                            rule_id="R1A",
                            severity="WARN",
                            location=loc,
                            message="段首為斷言句且後文尚未見明確實證或推論依據",
                            excerpt=trim_excerpt(first_sent),
                            fix="於同段補上實證數據、文獻對話或具體推論理由以支撐段首主張。",
                        )
                    )
            elif (
                profile == "law"
                and not is_case_summary
                and len(sentences) >= 3
                and 5 <= first_len <= 18
                and first_sent.endswith("。")
                and "，" not in first_sent
                and not R1_ISSUE_FRAME_RE.search(first_sent)
            ):
                add(
                    Finding(
                        rule_id="R1B",
                        severity="WARN",
                        location=loc,
                        message="段首為極短斷言句（疑似英文主題句／結論先行直譯）",
                        excerpt=trim_excerpt(first_sent),
                        fix="確認是否過於突兀；如屬論點宣示，建議補上脈絡承接或移至理由推論之後。",
                    )
                )

        # R2: Paragraph-ending boilerplate disclaimer / hedge
        if not p.is_bullet and len(sentences) >= 2:
            last_sent = sentences[-1]
            m_disc = R2_DISCLAIMER_RE.search(last_sent)
            if m_disc and not R2_SUBSTANTIVE_PIVOT_RE.search(last_sent[m_disc.end() :]):
                has_concrete = bool(R2_CONCRETE_SCOPE_RE.search(last_sent))
                if not has_concrete:
                    add(
                        Finding(
                            rule_id="R2A",
                            severity="BLOCK",
                            location=loc,
                            message="段末使用制式保留語句（免責條款式 AI 語法），未交代保留理由或適用範圍",
                            excerpt=trim_excerpt(last_sent),
                            fix="刪除泛泛免責句；若確有限界，須具體寫明該結論僅適用於何項要件、法條或案件事實及其理由。",
                        )
                    )
                elif R2_HEDGE_OPEN_RE.search(last_sent):
                    add(
                        Finding(
                            rule_id="R2B",
                            severity="WARN",
                            location=loc,
                            message="段末出現轉折保留語句，請確認非機械式免責聲明",
                            excerpt=trim_excerpt(last_sent),
                            fix="檢視此保留是否與前文論證緊密扣合，而非在正面論述後硬加的防禦句。",
                        )
                    )

        # R3: Vague comparative claims (BLOCK if ungrounded) vs single-entity degree hedges (WARN only if unanchored)
        m_cmp = R3_VAGUE_COMPARE_RE.search(p.text)
        if m_cmp:
            has_contrast = bool(R3_PAIRED_CONTRAST_RE.search(p.text))
            has_anchor = bool(R3_CONCRETE_ANCHOR_RE.search(p.text))
            if not (has_contrast and has_anchor):
                add(
                    Finding(
                        rule_id="R3A",
                        severity="BLOCK",
                        location=loc,
                        message=f"用語籠統（「{m_cmp.group(0)}」），未於同段具體交代構成要件、規範標準或制度差異",
                        excerpt=trim_excerpt(p.text),
                        fix="改寫為具體對照：明確列出兩者在保護法益、構成要件、主管機關、舉證責任或救濟門檻上的差異點。",
                    )
                )
            else:
                add(
                    Finding(
                        rule_id="R3B",
                        severity="WARN",
                        location=loc,
                        message=f"含籠統概括詞（「{m_cmp.group(0)}」），建議直接以具體差異軸線取代",
                        excerpt=trim_excerpt(m_cmp.group(0)),
                        fix="刪去空泛標籤，直接點出核心差異面向。",
                    )
                )
        else:
            m_deg = R3_VAGUE_DEGREE_RE.search(p.text)
            if m_deg and not R3_CONCRETE_ANCHOR_RE.search(p.text):
                add(
                    Finding(
                        rule_id="R3B",
                        severity="WARN",
                        location=loc,
                        message=f"含模糊程度用語（「{m_deg.group(0)}」），同段未見具體條文、裁判或實證依據",
                        excerpt=trim_excerpt(p.text),
                        fix="補上具體條文、指標、案件事實或影響範圍，避免停留在抽象程度描述。",
                    )
                )

        # R4 & R8 body metrics
        if p.section_role == "body":
            authorities = R4_AUTHORITY_RE.findall(p.text)
            unique_auths = _unique_authority_keys(authorities)
            has_analysis = bool(
                R4_ANALYSIS_RE.search(p.text)
                or (profile == "social" and R4_SOCIAL_ANALYSIS_RE.search(p.text))
            )
            has_summary = bool(R4_SUMMARY_RE.search(p.text))
            if has_analysis:
                counts["analysis_para_count"] += 1
            if has_summary or authorities:
                counts["summary_para_count"] += 1

            n_auth = len(unique_auths)
            is_same_case_proc = bool(R4_SAME_CASE_PROC_RE.search(p.text))
            is_footnote_para = bool(R4_FOOTNOTE_PARA_RE.search(p.text))
            if n_auth >= 3 and (is_same_case_proc or is_case_summary):
                add(
                    Finding(
                        rule_id="R4A",
                        severity="WARN",
                        location=loc,
                        message=f"單段提及 {n_auth} 項案號（含歷審程序或案例事實／裁判要旨節），請確認係交代同案經過而非並列不同實務見解",
                        excerpt=trim_excerpt(p.text),
                        fix="若屬同案一、二、三審沿革或判決評析之案情摘要可略過；若為比較不同案例，建議精選核心判決深入評析。",
                    )
                )
            elif n_auth >= 3 and is_footnote_para:
                add(
                    Finding(
                        rule_id="R4A",
                        severity="WARN",
                        location=loc,
                        message=f"單段並列 {n_auth} 項裁判／法源（含參見或註腳引註語境），請確認屬附註參照而非正文堆積",
                        excerpt=trim_excerpt(p.text),
                        fix="若為 PDF 混入正文之頁底註腳或附註參照可略過；若屬正文論述，建議精選核心判決深入評析。",
                    )
                )
            elif n_auth >= 3 and not has_analysis:
                if (p.char_count / n_auth) < 110:
                    add(
                        Finding(
                            rule_id="R4A",
                            severity="BLOCK",
                            location=loc,
                            message=f"單段並列 {n_auth} 項判決／座談會／函釋，屬蜻蜓點水式彙整且缺乏深入評析",
                            excerpt=trim_excerpt(p.text),
                            fix="改為精選 1–2 件關鍵代表判決，先說明案情爭點與法院推論理由，再提出本文的法律評析與立場。",
                        )
                    )
                else:
                    add(
                        Finding(
                            rule_id="R4A",
                            severity="WARN",
                            location=loc,
                            message=f"單段提及 {n_auth} 項裁判／法源且未見明確作者立場標記，請確認已充分評析而非僅摘要判決",
                            excerpt=trim_excerpt(p.text),
                            fix="建議於段末明確收束本文評析與立場，避免長段僅鋪陳實務見解。",
                        )
                    )
            elif n_auth >= 4 and (p.char_count / n_auth) < 85:
                add(
                    Finding(
                        rule_id="R4A",
                        severity="BLOCK",
                        location=loc,
                        message=f"單段密集並列 {n_auth} 項判決／座談會／函釋（平均每案僅 {p.char_count // n_auth} 字），疑似資料堆積",
                        excerpt=trim_excerpt(p.text),
                        fix="改為精選 1–2 件關鍵代表判決深入拆解，其餘僅列於註腳參照。",
                    )
                )
            elif n_auth == 3 and has_analysis and (p.char_count / n_auth) < 75:
                add(
                    Finding(
                        rule_id="R4A",
                        severity="WARN",
                        location=loc,
                        message=f"單段提及 {n_auth} 項裁判／法源且篇幅偏精簡，請確認非堆砌案號（若為同案歷審沿革可略過）",
                        excerpt=trim_excerpt(p.text),
                        fix="若屬不同案件並列，建議精選核心判決拉開評析篇幅。",
                    )
                )

            lists_schools = (
                ("肯定說" in p.text and "否定說" in p.text)
                or ("甲說" in p.text and "乙說" in p.text)
            )
            if lists_schools:
                lookahead_has_analysis = any(
                    paragraphs[j].section_role == "body"
                    and bool(
                        R4_ANALYSIS_RE.search(paragraphs[j].text)
                        or (profile == "social" and R4_SOCIAL_ANALYSIS_RE.search(paragraphs[j].text))
                    )
                    for j in range(idx + 1, min(len(paragraphs), idx + 3))
                )
                if not has_analysis and not lookahead_has_analysis:
                    add(
                        Finding(
                            rule_id="R4B",
                            severity="BLOCK",
                            location=loc,
                            message="僅並列各家學說／實務見解（肯定說／否定說或甲說／乙說），缺少本文立場與說理評析",
                            excerpt=trim_excerpt(p.text),
                            fix="於本段或緊接段落明確表態本文採何見解，並指出不採他說的法理缺陷或實務後果。",
                        )
                    )

            if p.is_bullet:
                counts["body_bullet_count"] += 1
            if BOLD_LEAD_IN_RE.match(p.raw_text):
                counts["bold_lead_hits"] += 1
            counts["cliche_pair_hits"] += len(R8_CLICHE_PAIR_RE.findall(p.text))
            counts["cliche_filler_hits"] += len(R8_CLICHE_FILLER_RE.findall(p.text))
            counts["direction_filler_hits"] += len(R8_DIRECTION_FILLER_RE.findall(p.text))
            counts["buzzword_hits"] += len(R8_BUZZWORD_RE.findall(p.text))
            counts["firstly_hits"] += len(R8_FIRSTLY_RE.findall(p.text))
            if R8_CLICHE_OPENER_RE.match(p.text):
                counts["cliche_opener_hits"] += 1

        # R6: Research limitations in conclusion (law convention only; social science expects limitations in conclusion)
        if profile == "law" and p.section_role == "conclusion":
            m_lim = R6_LIMITATION_RE.search(p.text)
            if m_lim:
                add(
                    Finding(
                        rule_id="R6A",
                        severity="BLOCK",
                        location=loc,
                        message=f"結論出現研究限制語句（「{m_lim.group(0)}」），典型 AI 結尾誤區",
                        excerpt=trim_excerpt(p.text),
                        fix="將研究範圍與限制移至「緒論／研究範圍與限制」交代；結論應聚焦回應問題意識、收束核心論證與具體建議。",
                    )
                )

        # R8A: Mainland China legal/academic slips & Taiwan legal precision traps
        r8a_text = R8A_QUOTE_AND_BOOK_RE.sub("", p.text)
        has_prc_ctx = bool(R8A_PRC_CONTEXT_RE.search(p.text))
        for bad_term, tw_term in R8_MAINLAND_TERMS.items():
            pat = R8_MAINLAND_TERM_PATTERNS.get(bad_term)
            matched = bool(pat.search(r8a_text)) if pat is not None else (bad_term in r8a_text)
            if matched:
                if has_prc_ctx:
                    msg = f"用語須校準：「{bad_term}」（本段似涉及中國大陸法制，若為討論對岸制度專詞可保留；若屬台灣脈絡請調整）"
                    fix = f"若屬台灣法制／一般論述建議改為：{tw_term}；如係刻意援引中國大陸法定用語可略過。"
                else:
                    msg = f"用語須校準：「{bad_term}」（大陸用語或未區分台灣法律精確術語）"
                    fix = f"建議調整為：{tw_term}。"
                add(
                    Finding(
                        rule_id="R8A",
                        severity="WARN",
                        location=loc,
                        message=msg,
                        excerpt=trim_excerpt(p.text),
                        fix=fix,
                    )
                )

    return counts


def _audit_paper_comparative_law(
    non_ref_paras: Sequence[Paragraph],
    headings: Sequence[Heading],
    footnotes: Sequence[str],
    readable_langs: set[str],
    add: object,
    table_texts: Sequence[str] = (),
    doc_title: str = "",
    profile: str = "law",
) -> None:
    full_non_ref_text, detected, outliers = _scan_foreign_jurisdictions(
        non_ref_paras, footnotes, table_texts
    )
    has_comp_rationale = bool(R7_RATIONALE_RE.search(full_non_ref_text))

    for item in detected:
        label = str(item["jurisdiction"])
        req_langs = set(item["required_langs"])  # type: ignore[arg-type]
        mention_count = int(item["mentions"])  # type: ignore[arg-type]
        sample = str(item["sample"])
        mention_re: re.Pattern[str] = item["mention_re"]  # type: ignore[assignment]
        has_orig_anchor = bool(item["has_original_anchor"])
        can_read = bool(readable_langs.intersection(req_langs))

        if not can_read:
            dedicated_heading = any(
                h.role != "references" and mention_re.search(h.title) for h in headings
            )
            mention_paras = [
                p for p in non_ref_paras if mention_re.search(R7_EXCLUSION_CLAUSE_RE.sub("", p.text))
            ]
            attributed_paras = [
                p for p in mention_paras if R7_SECONDARY_RE.search(p.text)
            ]
            footnote_mentions = [
                fn for fn in footnotes if mention_re.search(R7_EXCLUSION_CLAUSE_RE.sub("", fn))
            ]
            footnote_attributed = [
                fn
                for fn in footnote_mentions
                if R7_SECONDARY_RE.search(fn) or R7_FOOTNOTE_SECONDARY_RE.search(fn)
            ]
            body_secondary = bool(attributed_paras) and (
                len(attributed_paras) == len(mention_paras)
                or (mention_count <= 3 and len(attributed_paras) * 2 >= max(1, len(mention_paras)))
            )
            footnote_secondary = bool(footnote_attributed) and (
                not mention_paras or mention_count <= 3
            )
            is_secondary_only = not dedicated_heading and (body_secondary or footnote_secondary)
            is_passing_mention = not dedicated_heading and mention_count < 3
            if is_secondary_only:
                add(
                    Finding(
                        rule_id="R7A",
                        severity="WARN",
                        location=f"比較法（{label}）",
                        message=f"轉引提及 {label}（需能閱讀 {'/'.join(sorted(req_langs))} 原文），目前可核對語言為 {','.join(sorted(readable_langs))}",
                        excerpt=trim_excerpt(sample),
                        fix="請確認係明確轉引自經查核之中文／英文二手文獻，勿以 AI 直接翻譯無法核對之原文文獻。",
                    )
                )
            elif is_passing_mention or has_orig_anchor:
                ctx_note = "已見原文錨點，須確認作者能直讀原文" if has_orig_anchor else f"僅順帶提及 {mention_count} 次"
                add(
                    Finding(
                        rule_id="R7A",
                        severity="WARN",
                        location=f"比較法（{label}）",
                        message=f"提及 {label}（出現 {mention_count} 次，{ctx_note}，需能閱讀 {'/'.join(sorted(req_langs))} 原文），未列於可核對語言（{','.join(sorted(readable_langs))}）",
                        excerpt=trim_excerpt(sample),
                        fix=f"若能直讀 {'/'.join(sorted(req_langs))} 原文並已核對，請補傳 --readable-langs；否則請確認係明確轉引自可信中／英文二手文獻。",
                    )
                )
            else:
                add(
                    Finding(
                        rule_id="R7A",
                        severity="BLOCK",
                        location=f"比較法（{label}）",
                        message=f"篇幅分析 {label}（出現 {mention_count} 次且未見原文條文／裁判錨點，需能閱讀 {'/'.join(sorted(req_langs))} 原文），未列於可核對語言（{','.join(sorted(readable_langs))}）",
                        excerpt=trim_excerpt(sample),
                        fix=f"若能直讀 {'/'.join(sorted(req_langs))} 原文並已核對，請補註原文錨點並以 --readable-langs 補上；否則請刪去直接外法翻譯，或改為明確標註轉引之可信中／英文二手文獻。",
                    )
                )

        if mention_count >= 3 and not has_comp_rationale:
            add(
                Finding(
                    rule_id="R7B",
                    severity="WARN",
                    location=f"比較法（{label}）",
                    message=f"多次援引 {label}（{mention_count} 次），但未見比較法選樣理由說明",
                    excerpt=trim_excerpt(sample),
                    fix="於緒論或比較法章首交代為何選取該國法制（如法制繼受脈絡、規範模式對照價值）。",
                )
            )

        if mention_count >= 3 and not has_orig_anchor:
            add(
                Finding(
                    rule_id="R7C",
                    severity="WARN",
                    location=f"比較法（{label}）",
                    message=f"篇幅涉及 {label}（{mention_count} 次）卻未見任何原文條文／判例／術語錨點",
                    excerpt=trim_excerpt(sample),
                    fix="補註關鍵原文條文、裁判字號或原文專有名詞並逐一核對原始文獻，避免 AI 二手編造。",
                )
            )

    topic_parts = [doc_title] if doc_title else []
    topic_parts.extend(h.title for h in headings if h.role != "references")
    if not doc_title:
        preamble = [p.text for p in non_ref_paras[:3] if p.section_title == "（未分節）"]
        if preamble:
            topic_parts.append("\n".join(preamble)[:260])
    topic_zone = "\n".join(topic_parts)
    non_topic_outliers: list[str] = []
    for cand in outliers:
        m_country = R7_OUTLIER_RE.match(cand)
        if m_country and m_country.group(1) in topic_zone:
            continue
        non_topic_outliers.append(cand)

    if non_topic_outliers:
        sample = non_topic_outliers[0]
        if profile == "law" and not has_comp_rationale:
            add(
                Finding(
                    rule_id="R7B",
                    severity="BLOCK",
                    location=f"比較法選樣（{sample}）",
                    message=f"出現非常規比較法樣本「{sample}」，且全文未交代選樣正當性與原文查證來源",
                    excerpt=sample,
                    fix="立即核查是否為 AI 亂找之離題比較法；若確有研究必要，須明述選樣理由並確認已核對官方原文法源。",
                )
            )
        else:
            add(
                Finding(
                    rule_id="R7B",
                    severity="WARN",
                    location=f"比較法選樣（{sample}）",
                    message=f"引用非常規比較法樣本「{sample}」，請再次確認選樣正當性與一手原文真確性",
                    excerpt=sample,
                    fix="確認非 AI 搜尋湊數，並可於口頭報告時清楚回答為何選此國家。",
                )
            )


def _audit_paper_structure_and_style(
    doc: PaperDoc,
    intro_paras: Sequence[Paragraph],
    body_paras: Sequence[Paragraph],
    conclusion_paras: Sequence[Paragraph],
    counts: dict[str, int],
    findings: list[Finding],
    add: object,
    profile: str = "law",
) -> None:
    if profile == "law":
        seen_concl_titles: set[str] = set()
        for p in conclusion_paras:
            if p.section_title not in seen_concl_titles and R6_LIMITATION_RE.search(p.section_title):
                seen_concl_titles.add(p.section_title)
                add(
                    Finding(
                        rule_id="R6A",
                        severity="BLOCK",
                        location=f"結論子節「{p.section_title}」",
                        message="結論章節下設「研究限制」小節，研究限制應於緒論處理完畢",
                        excerpt=p.section_title,
                        fix="將整個研究限制小節移回緒論（研究範圍與限制），結論不得再檢討研究限制。",
                    )
                )

        if any(f.rule_id == "R6A" for f in findings):
            intro_text = "\n".join(p.section_title + " " + p.text for p in intro_paras)
            if not R6_INTRO_SCOPE_RE.search(intro_text):
                add(
                    Finding(
                        rule_id="R6B",
                        severity="WARN",
                        location="緒論",
                        message="緒論尚未見「研究範圍與限制」交代，請將結論中的研究限制整併回緒論",
                        excerpt="（緒論未偵測到研究範圍／研究限制）",
                        fix="於緒論增設「研究範圍與限制」小節一次交代完畢。",
                    )
                )

    summary_para_count = counts["summary_para_count"]
    analysis_para_count = counts["analysis_para_count"]
    if len(body_paras) >= 4:
        summary_ratio = summary_para_count / len(body_paras)
        if summary_para_count >= 2 and analysis_para_count == 0 and summary_ratio >= 0.25:
            add(
                Finding(
                    rule_id="R4C",
                    severity="WARN" if (profile == "social" and summary_ratio < 0.40) else "BLOCK",
                    location="全文本文",
                    message=f"本文共 {len(body_paras)} 段（含 {summary_para_count} 段法條／實務／學說整理），但完全未見作者自行評析",
                    excerpt="（全文欠缺「本文認為／評析／論證批判」等作者分析段落）",
                    fix="刪減單純資料彙整比例，針對核心爭點與重要裁判逐一加入本文之規範評析與立場證立。",
                )
            )
        elif summary_para_count >= 4 and summary_ratio >= 0.25 and (analysis_para_count / len(body_paras)) < 0.20:
            add(
                Finding(
                    rule_id="R4C",
                    severity="WARN",
                    location="全文本文",
                    message=f"本文分析段落比例偏低（{analysis_para_count}/{len(body_paras)} 段，{analysis_para_count/len(body_paras):.0%}）",
                    excerpt="（資料整理段落遠多於作者獨立分析段落）",
                    fix="提高關鍵裁判與法條的深度評析比重，避免全文淪為資料彙整。",
                )
            )

    r8b_checks = [
        ("cliche_pair_hits", 3, "「不僅……更是……／不是……而是……」AI 對仗句式過密", "改為直接陳述核心論點，避免重複套用英文轉譯對仗模板。"),
        ("cliche_filler_hits", 3, "「值得注意的是／不可否認的是／綜上所述」等 AI 過渡套語過密", "刪除空洞發語詞，直接以法律邏輯與事實因果承接。"),
        ("cliche_opener_hits", 3, "多段以「在……背景下／從……角度來看／隨著……發展」機械起段", "改由具體條文、實務爭議或前段推論自然銜接。"),
        ("direction_filler_hits", 3, "無實質意義的方向性填充語（「在這個議題上／從某種程度上／在台灣脈絡下」）過密", "刪去空洞方向墊片詞，直接指出具體規範、場域或爭點。"),
        ("buzzword_hits", 4, "高頻 AI 偏好詞（「框架／至關重要／不可或缺」）重複過密", "換為精準的法學或社科名詞，避免通篇套用同組抽象評價詞。"),
        ("firstly_hits", 4, "本文反覆使用「首先」，易顯段落機械重複", "改以明確層次序號或因果轉折承接，避免每段都從「首先」起手。"),
    ]
    for key, threshold, msg_head, fix in r8b_checks:
        hits = counts[key]
        if hits >= threshold:
            add(
                Finding(
                    rule_id="R8B",
                    severity="WARN",
                    location="全文本文",
                    message=f"{msg_head}（共 {hits} 次）",
                    excerpt=f"累計 {hits} 次",
                    fix=fix,
                )
            )

    body_bullet_count = counts["body_bullet_count"]
    bold_lead_hits = counts["bold_lead_hits"]
    if body_paras:
        bullet_ratio = body_bullet_count / len(body_paras)
        if bold_lead_hits >= 4 or (body_bullet_count >= 6 and bullet_ratio > 0.40):
            add(
                Finding(
                    rule_id="R8C",
                    severity="BLOCK",
                    location="全文本文",
                    message=f"本文高度條列化／簡報化（條列段 {body_bullet_count}/{len(body_paras)}，粗體標籤起句 {bold_lead_hits} 處）",
                    excerpt="（疑似直接輸出 AI 條列大綱而非連貫論述文）",
                    fix="將條列與粗體小標（如「一、……：」）改寫為連貫完整的學術論述段落，僅於法定要件列舉處保留精簡標號。",
                )
            )
        elif bold_lead_hits >= 2 or (body_bullet_count >= 4 and bullet_ratio > 0.25):
            add(
                Finding(
                    rule_id="R8C",
                    severity="WARN",
                    location="全文本文",
                    message=f"本文含較多條列或粗體標籤句（條列 {body_bullet_count} 段，粗體標籤 {bold_lead_hits} 處）",
                    excerpt="（請確認未以條列替代論證）",
                    fix="將可合併的條列點轉為有因果銜接的完整段落。",
                )
            )

    for h in doc.headings:
        if h.role == "references":
            continue
        if R8_HEADING_COLON_RE.search(h.title) and not R8_CASE_COLON_EXEMPT_RE.search(h.title):
            add(
                Finding(
                    rule_id="R8D",
                    severity="WARN",
                    location=f"章節標題「{h.title}」",
                    message="章節標題出現冒號（偏英文 Title: Subtitle 風格，提醒檢視是否改為中文名詞短語或破折號）",
                    excerpt=h.title,
                    fix="若為一般章節標題，建議改為完整名詞短語或破折號「──」；若屬研究問題、案例或課程慣例副標可保留（或搭配 --ignore R8D）。",
                )
            )

    if doc.doc_title and R8_TITLE_CLICHE_RE.search(doc.doc_title):
        add(
            Finding(
                rule_id="R8E",
                severity="WARN",
                location="報告主標題",
                message="主標題使用常見冗餘套板尾綴（「……之研究」或「以……為中心之探討」）",
                excerpt=doc.doc_title,
                fix="除非系所格式另有要求，建議刪去「之研究」或改寫套板結構，直接點出核心爭點與主張（若本課格式要求可略過）。",
            )
        )


def _check_implausible_years(
    text: str,
    location: str,
    is_ref_or_footnote: bool,
    max_valid_year: int,
    add: object,
) -> None:
    for m_yr in R9_YEAR_CONTEXT_RE.finditer(text):
        yr = int(m_yr.group(1))
        if yr > max_valid_year:
            window = text[max(0, m_yr.start() - 35) : min(len(text), m_yr.end() + 35)]
            if not is_ref_or_footnote:
                if not R9_ACADEMIC_CITE_CUE_RE.search(window):
                    continue
                if yr <= 2100 and R9_FUTURE_POLICY_RE.search(window):
                    continue
            add(
                Finding(
                    rule_id="R9A",
                    severity="BLOCK",
                    location=location,
                    message=f"引註或參考文獻出現未來出版年份（{yr} 年），高度疑似 AI 虛構書目或年代錯置",
                    excerpt=trim_excerpt(text),
                    fix="立即回到原始資料庫（華藝／月旦／法源／Google Scholar）逐筆核查該文獻是否存在及正確出版年份。",
                )
            )
            return
        if 1000 <= yr < 1800:
            prefix = text[max(0, m_yr.start() - 18) : m_yr.start()]
            if R9_HISTORICAL_DOC_RE.search(prefix):
                continue
            window = text[max(0, m_yr.start() - 35) : min(len(text), m_yr.end() + 35)]
            if is_ref_or_footnote or R9_ACADEMIC_CITE_CUE_RE.search(window):
                add(
                    Finding(
                        rule_id="R9A",
                        severity="BLOCK",
                        location=location,
                        message=f"引註或參考文獻出現異常出版年份（{yr} 年），高度疑似 AI 虛構書目或年代錯置",
                        excerpt=trim_excerpt(text),
                        fix="立即回到原始資料庫（華藝／月旦／法源／Google Scholar）逐筆核查該文獻是否存在及正確出版年份。",
                    )
                )
                return


def _is_foreign_statute_context(
    text: str, start: int, raw_match: str, section_title: str = ""
) -> bool:
    if R9E_TW_CONTEXT_RE.search(raw_match):
        return False
    before = text[max(0, start - 10) : start].rstrip("《「『（( \t")
    if R9E_FOREIGN_PREFIX_RE.search(before):
        return True
    if R9E_TW_CONTEXT_RE.search(before):
        return False
    lookback = text[:start]
    last_foreign = -1
    for m in R9E_FOREIGN_CONTEXT_RE.finditer(lookback):
        last_foreign = m.end()
    last_tw = -1
    for m in R9E_TW_CONTEXT_RE.finditer(lookback):
        last_tw = m.end()
    if last_foreign > last_tw:
        return True
    if section_title and R9E_FOREIGN_CONTEXT_RE.search(section_title) and last_tw < 0:
        return True
    return False


def _collect_doc_foreign_statute_keys(doc: PaperDoc) -> set[tuple[str, int]]:
    keys: set[tuple[str, int]] = set()
    sources = [(p.text, p.section_title) for p in doc.paragraphs]
    sources.extend((fn, "") for fn in doc.footnotes)
    sources.extend((tbl, "") for tbl in doc.table_texts)
    for text, sec in sources:
        for m_st in STATUTE_TW_RE.finditer(text):
            raw_match = m_st.group(0)
            cleaned = _clean_tw_statute(raw_match)
            m_parse = R9E_STATUTE_PARSE_RE.match(cleaned)
            if not m_parse:
                continue
            law_name, art_token = m_parse.group(1), m_parse.group(2)
            if law_name not in TW_STATUTE_MAX_ARTICLES:
                continue
            art_no = _parse_tw_number(art_token)
            if art_no is not None and _is_foreign_statute_context(text, m_st.start(), raw_match, sec):
                keys.add((law_name, art_no))
    return keys


def _check_tw_legal_source_bounds(
    text: str,
    location: str,
    max_roc_year: int,
    seen_bounds: set[str],
    add: object,
    section_title: str = "",
    foreign_statute_keys: Optional[set[tuple[str, int]]] = None,
) -> None:
    for m_st in STATUTE_TW_RE.finditer(text):
        raw_match = m_st.group(0)
        cleaned = _clean_tw_statute(raw_match)
        m_parse = R9E_STATUTE_PARSE_RE.match(cleaned)
        if not m_parse:
            continue
        law_name, art_token = m_parse.group(1), m_parse.group(2)
        if _is_foreign_statute_context(text, m_st.start(), raw_match, section_title):
            continue
        max_art = TW_STATUTE_MAX_ARTICLES.get(law_name)
        art_no = _parse_tw_number(art_token) if max_art is not None else None
        if (
            foreign_statute_keys
            and art_no is not None
            and (law_name, art_no) in foreign_statute_keys
            and not R9E_TW_CONTEXT_RE.search(raw_match)
            and not R9E_TW_CONTEXT_RE.search(text[max(0, m_st.start() - 10) : m_st.start()])
        ):
            continue
        if max_art is not None and art_no is not None and (art_no < 1 or art_no > max_art):
            key = f"statute:{law_name}:{art_no}"
            if key not in seen_bounds:
                seen_bounds.add(key)
                add(
                    Finding(
                        rule_id="R9E",
                        severity="BLOCK",
                        location=location,
                        message=(
                            f"台灣法源條號超出邊界：「{cleaned}」（{law_name} 現行最高條號為第 {max_art} 條），"
                            "高度疑似條號誤植或 AI 虛構"
                        ),
                        excerpt=trim_excerpt(text),
                        fix=f"請至全國法規資料庫核對「{law_name}」正確條號與現行條文內容。",
                    )
                )

    for m_jy in R9E_JY_INTERP_RE.finditer(text):
        jy_no = _parse_tw_number(m_jy.group(1))
        if jy_no is not None and (jy_no < 1 or jy_no > TW_JY_INTERP_MAX):
            key = f"jy:{jy_no}"
            if key not in seen_bounds:
                seen_bounds.add(key)
                add(
                    Finding(
                        rule_id="R9E",
                        severity="BLOCK",
                        location=location,
                        message=(
                            f"司法院大法官解釋僅至釋字第 {TW_JY_INTERP_MAX} 號（民國 110 年底止），"
                            f"出現「{m_jy.group(0)}」顯屬不存在之字號"
                        ),
                        excerpt=trim_excerpt(text),
                        fix="請至憲法法庭網站核對正確釋字編號；111 年起改制憲法法庭，字號為「111年憲判字第○號」。",
                    )
                )

    for m_cc in R9E_CONST_JUDGMENT_RE.finditer(text):
        roc_yr = int(m_cc.group(1))
        kind = m_cc.group(2)
        case_no = int(m_cc.group(3))
        if roc_yr < TW_CONST_JUDGMENT_MIN_ROC_YEAR or roc_yr > max_roc_year or case_no < 1:
            key = f"cc:{roc_yr}:{kind}:{case_no}"
            if key not in seen_bounds:
                seen_bounds.add(key)
                add(
                    Finding(
                        rule_id="R9E",
                        severity="BLOCK",
                        location=location,
                        message=(
                            f"憲法法庭裁判年度或案號異常：「{m_cc.group(0)}」"
                            f"（憲法訴訟法自民國 {TW_CONST_JUDGMENT_MIN_ROC_YEAR} 年起施行，採民國紀年且案號須 ≥ 1）"
                        ),
                        excerpt=trim_excerpt(text),
                        fix="請至憲法法庭網站核對正確字號；民國 110 年以前之大法官解釋應標註為「釋字第○號」。",
                    )
                )


def _audit_paper_citations_and_hierarchy(doc: PaperDoc, add: object) -> None:
    now_year = datetime.now().year
    max_valid_year = now_year + 1
    max_roc_year = now_year - 1911 + 1
    seen_bounds: set[str] = set()
    foreign_statute_keys = _collect_doc_foreign_statute_keys(doc)

    for p in doc.paragraphs:
        loc = f"{p.section_title} > 第{p.index}段"
        is_ref = p.section_role == "references"
        if is_ref or R9_ACADEMIC_CITE_CUE_RE.search(p.text):
            _check_implausible_years(p.text, loc, is_ref, max_valid_year, add)
        _check_tw_legal_source_bounds(
            p.text,
            loc,
            max_roc_year,
            seen_bounds,
            add,
            section_title=p.section_title,
            foreign_statute_keys=foreign_statute_keys,
        )

    for fn_idx, fn_text in enumerate(doc.footnotes, start=1):
        loc = f"註腳 #{fn_idx}"
        if R9_ACADEMIC_CITE_CUE_RE.search(fn_text):
            _check_implausible_years(fn_text, loc, True, max_valid_year, add)
        _check_tw_legal_source_bounds(
            fn_text, loc, max_roc_year, seen_bounds, add, foreign_statute_keys=foreign_statute_keys
        )

    for tbl_idx, tbl_text in enumerate(doc.table_texts, start=1):
        _check_tw_legal_source_bounds(
            tbl_text,
            f"表格 #{tbl_idx}",
            max_roc_year,
            seen_bounds,
            add,
            foreign_statute_keys=foreign_statute_keys,
        )

    ref_paras = [p for p in doc.paragraphs if p.section_role == "references"]
    if ref_paras:
        ref_full = "\n".join(p.text for p in ref_paras)
        url_paras = [p for p in ref_paras if R9_URL_RE.search(p.text)]
        missing_access = [p for p in url_paras if not R9_ACCESS_DATE_RE.search(p.text)]
        if missing_access:
            add(
                Finding(
                    rule_id="R9B",
                    severity="WARN",
                    location="參考文獻（網路來源）",
                    message=f"有 {len(missing_access)}/{len(url_paras)} 筆網路文獻未標註瀏覽／檢索日期，不利反查驗證",
                    excerpt=trim_excerpt(missing_access[0].text),
                    fix="為每筆網路文獻補上最後瀏覽日期（例：最後瀏覽日：2026年12月6日）。",
                )
            )
        journal_refs = [p for p in ref_paras if re.search(r"(期刊|學報|月旦|法學評論|第\d+期)", p.text)]
        if len(journal_refs) >= 2 and not R9_PAGE_RE.search(ref_full):
            add(
                Finding(
                    rule_id="R9B",
                    severity="WARN",
                    location="參考文獻（期刊頁碼）",
                    message="參考文獻含期刊論文卻未見任何起迄頁碼，不利查核是否真實存在",
                    excerpt=trim_excerpt(journal_refs[0].text),
                    fix="補上每篇期刊論文的卷期與起迄頁碼（例：頁 45-78），並確認皆已親自核對原文。",
                )
            )

    non_ref_headings = [h.title for h in doc.headings if h.role != "references"]
    has_formal_cn = any(re.match(r"^[壹貳參肆伍陸柒捌玖拾][、．.\s]", t) for t in non_ref_headings)
    has_chapter_cn = any(re.match(r"^第[一二三四五六七八九十百]+章", t) for t in non_ref_headings)
    if has_formal_cn and has_chapter_cn:
        add(
            Finding(
                rule_id="R9C",
                severity="WARN",
                location="章節標題序號",
                message="同份報告混用「壹、貳、參」與「第一章、第二章」兩種一級標題體系",
                excerpt="／".join(non_ref_headings[:4]),
                fix="全篇統一採用一套台灣學術標題層級（如：壹、一、（一）、1、（1）或 第一章、第一節）。",
            )
        )

    ai_tracked: list[tuple[str, str]] = []
    seen_ai: set[str] = set()

    def _collect_ai_url(raw_url: str, loc: str) -> None:
        cleaned = raw_url.rstrip(".,;。)）]>」』")
        if cleaned and cleaned not in seen_ai and R9_AI_URL_TRACKING_RE.search(cleaned):
            seen_ai.add(cleaned)
            ai_tracked.append((cleaned, loc))

    for p in doc.paragraphs:
        loc = f"{p.section_title} > 第{p.index}段"
        for m_u in R9_URL_RE.finditer(p.text):
            _collect_ai_url(m_u.group(0), loc)
    for fn_idx, fn_text in enumerate(doc.footnotes, start=1):
        for m_u in R9_URL_RE.finditer(fn_text):
            _collect_ai_url(m_u.group(0), f"註腳 #{fn_idx}")
    for tbl_idx, tbl_text in enumerate(doc.table_texts, start=1):
        for m_u in R9_URL_RE.finditer(tbl_text):
            _collect_ai_url(m_u.group(0), f"表格 #{tbl_idx}")
    for href, loc in doc.hyperlinks:
        _collect_ai_url(href, loc)

    if ai_tracked:
        sample_url, sample_loc = ai_tracked[0]
        add(
            Finding(
                rule_id="R9D",
                severity="WARN",
                location=f"網路來源超連結（{sample_loc}）",
                message=(
                    f"偵測到 {len(ai_tracked)} 筆連結含 AI 來源追蹤參數或分享網址"
                    "（僅提醒核對一手來源，不代表代寫）"
                ),
                excerpt=trim_excerpt(sample_url, 120),
                fix="建議移除追蹤參數、親自開啟原始頁面確認引註內容為真，並留意課程的 AI 使用揭露規定。",
            )
        )


def audit_paper(
    doc: PaperDoc,
    readable_langs: set[str],
    ignored_rules: set[str],
    profile: str = "law",
) -> tuple[list[Finding], dict[str, object]]:
    findings: list[Finding] = []

    def add(f: Finding) -> None:
        if f.rule_id in ignored_rules or f.rule_id[:2] in ignored_rules:
            return
        findings.append(f)

    if not doc.paragraphs:
        add(
            Finding(
                rule_id="R0",
                severity="BLOCK",
                location="報告全檔",
                message="未解析到任何正文段落（可能為空檔、純圖片掃描檔或全篇內容皆位於表格內）",
                excerpt="（未解析到正文段落）",
                fix="確認檔案含可選取正文；若為掃描檔請先執行文字辨識後再檢查。",
            )
        )
        return findings, {
            "profile": profile,
            "total_paragraphs": 0,
            "total_headings": len(doc.headings),
            "intro_paragraphs": 0,
            "body_paragraphs": 0,
            "conclusion_paragraphs": 0,
            "summary_or_authority_paragraphs": 0,
            "analysis_paragraphs": 0,
            "readable_langs": sorted(readable_langs),
        }

    intro_paras = [p for p in doc.paragraphs if p.section_role == "intro"]
    body_paras = [p for p in doc.paragraphs if p.section_role == "body"]
    conclusion_paras = [p for p in doc.paragraphs if p.section_role == "conclusion"]
    non_ref_paras = [p for p in doc.paragraphs if p.section_role != "references"]

    counts = _audit_paper_paragraphs(doc.paragraphs, add, profile=profile)
    _audit_paper_comparative_law(
        non_ref_paras,
        doc.headings,
        doc.footnotes,
        readable_langs,
        add,
        doc.table_texts,
        doc_title=doc.doc_title,
        profile=profile,
    )
    _audit_paper_structure_and_style(
        doc, intro_paras, body_paras, conclusion_paras, counts, findings, add, profile=profile
    )
    _audit_paper_citations_and_hierarchy(doc, add)

    stats = {
        "profile": profile,
        "total_paragraphs": len(doc.paragraphs),
        "total_headings": len(doc.headings),
        "intro_paragraphs": len(intro_paras),
        "body_paragraphs": len(body_paras),
        "conclusion_paragraphs": len(conclusion_paras),
        "summary_or_authority_paragraphs": counts["summary_para_count"],
        "analysis_paragraphs": counts["analysis_para_count"],
        "readable_langs": sorted(readable_langs),
    }
    return findings, stats


# ---------------------------------------------------------------------------
# Slide audit rules (R5)
# ---------------------------------------------------------------------------

R5_BUZZWORD_TITLE_RE = re.compile(
    r"(張力|框架|視角|維度|路徑|脈絡|反思|展望|賦能|生態系).{0,6}(與|下的|之).{0,8}"
    r"(張力|框架|視角|維度|路徑|脈絡|反思|展望|賦能|治理|實踐|演進|重構)"
)
R5_ARCH_KEYWORD_RE = re.compile(r"(架構|脈絡|大綱|目錄|流程|研究設計|問題意識)")
R5_QUOTED_STATUTE_RE = re.compile(
    r"(?:第\s*[0-9一二三四五六七八九十百千]+(?:條之\s*[0-9一二三四五六七八九十]+|-\d+)?\s*條"
    r"(?:\s*第\s*[0-9一二三四五六七八九十]+\s*項)?(?:\s*第\s*[0-9一二三四五六七八九十]+\s*款)?(?:前段|後段|但書)?|"
    r"主文|條文原文|法條原文|釋字第\s*\d+\s*號|憲判字第\s*\d+\s*號)"
    r"[^「『\n]{0,12}[「『][^」』]{10,240}[」』]"
)


def _extract_prose_shingles(paragraphs: Sequence[Paragraph], size: int = 22) -> set[str]:
    shingles: set[str] = set()
    for p in paragraphs:
        if p.section_role == "references":
            continue
        compact = re.sub(r"[\s，。、；：！？「」『』（）()\[\]《》—\-]", "", p.text)
        if len(compact) < size:
            continue
        for i in range(0, len(compact) - size + 1):
            shingles.add(compact[i : i + size])
    return shingles


def audit_slides(
    slides: list[Slide],
    minutes: int,
    paper_paragraphs: list[Paragraph] | None,
    ignored_rules: set[str],
) -> tuple[list[Finding], dict[str, object]]:
    findings: list[Finding] = []

    def add(f: Finding) -> None:
        if f.rule_id in ignored_rules or f.rule_id[:2] in ignored_rules:
            return
        findings.append(f)

    if not slides:
        add(
            Finding(
                rule_id="R5D",
                severity="BLOCK",
                location="簡報全檔",
                message="未解析到任何投影片頁面",
                excerpt="（未解析到投影片）",
                fix="確認檔案格式為有效的 .pptx 或以 --- / ## 分頁之 Markdown 簡報。",
            )
        )
        return findings, {"total_slides": 0}

    content_slides = [s for s in slides if s.role not in {"cover", "outline", "references"}]
    bg_slides = [s for s in content_slides if s.role == "background"]
    core_slides = [s for s in content_slides if s.role == "core"]
    concl_slides = [s for s in content_slides if s.role == "conclusion"]

    paper_shingles = _extract_prose_shingles(paper_paragraphs) if paper_paragraphs else set()
    slides_with_notes = 0
    total_notes_units = 0

    for s in slides:
        loc = f"投影片 #{s.index}（{trim_excerpt(s.title, 24)}）"
        if s.notes:
            slides_with_notes += 1
            total_notes_units += s.notes_spoken_units

        if s.role in {"cover", "references"}:
            continue

        # R5A: Wall of text / full-prose dump on slide
        long_bullets = [b for b in s.bullets if count_cjk_and_words(b) > 45]
        if s.char_count > 160 or len(s.bullets) > 7 or len(long_bullets) >= 2 or s.long_table_cells:
            reasons: list[str] = []
            if s.char_count > 160:
                reasons.append(f"單頁 {s.char_count} 字（上限 160）")
            if len(s.bullets) > 7:
                reasons.append(f"共 {len(s.bullets)} 點（上限 7）")
            if len(long_bullets) >= 2:
                reasons.append(f"{len(long_bullets)} 條逾 45 字長句")
            if s.long_table_cells:
                reasons.append(f"表格單格含 {count_cjk_and_words(s.long_table_cells[0])} 字長文（上限 60）")
            sample_long = long_bullets[0] if long_bullets else (s.long_table_cells[0] if s.long_table_cells else s.body_text)
            add(
                Finding(
                    rule_id="R5A",
                    severity="BLOCK",
                    location=loc,
                    message=f"投影片文字過密（{'；'.join(reasons)}），疑似直接塞入報告正文",
                    excerpt=trim_excerpt(sample_long),
                    fix="每頁濃縮為 3–5 條關鍵詞／短句（每條 ≤ 25 字；表格單格 ≤ 60 字），詳細論述移入口頭講解或備忘稿。",
                )
            )
        elif s.char_count > 120 or len(long_bullets) == 1:
            add(
                Finding(
                    rule_id="R5A",
                    severity="WARN",
                    location=loc,
                    message=f"投影片略偏擁擠（{s.char_count} 字），上台易淪為照念投影片",
                    excerpt=trim_excerpt(long_bullets[0] if long_bullets else s.body_text),
                    fix="精簡為關鍵爭點詞與因果箭頭，保留口頭發揮空間。",
                )
            )

        # R5B: Verbatim copy-paste from paper (when --paper supplied; exempts explicit quoted statutes/holdings)
        if paper_shingles:
            slide_for_shingle = R5_QUOTED_STATUTE_RE.sub("", s.body_text)
            compact_slide = re.sub(r"[\s，。、；：！？「」『』（）()\[\]《》—\-]", "", slide_for_shingle)
            matched_chunks = 0
            for i in range(0, max(0, len(compact_slide) - 22 + 1), 6):
                if compact_slide[i : i + 22] in paper_shingles:
                    matched_chunks += 1
            if matched_chunks >= 2:
                add(
                    Finding(
                        rule_id="R5B",
                        severity="BLOCK",
                        location=loc,
                        message=f"偵測到直接複製報告原文長句（命中 {matched_chunks} 處 ≥22 字連續片段）",
                        excerpt=trim_excerpt(s.body_text),
                        fix="請先由作者人工節錄重點，再改寫為簡短口語要點，勿將整份報告直接丟給 AI 做簡報。",
                    )
                )

        # R5F: Abstract AI-buzzword slide title
        if R5_BUZZWORD_TITLE_RE.search(s.title):
            add(
                Finding(
                    rule_id="R5F",
                    severity="WARN",
                    location=loc,
                    message="投影片標題為抽象 AI 術語拼貼，聽眾與講者不易一眼辨識本頁重點",
                    excerpt=s.title,
                    fix="改用直白問題或主張作為標題（例：「為何平台演算法派單仍構成從屬性？」）。",
                )
            )

    notes_supported = any(s.supports_notes for s in slides)
    # R5C: Speaker notes / comprehension self-check & spoken time budget
    if content_slides and notes_supported:
        notes_coverage = slides_with_notes / len(slides)
        if notes_coverage < 0.50:
            add(
                Finding(
                    rule_id="R5C",
                    severity="WARN",
                    location="簡報備忘稿",
                    message=f"僅 {slides_with_notes}/{len(slides)} 頁含口說重點／備忘稿，缺乏講者自行消化之跡象",
                    excerpt="（建議每頁標註 2–3 句口頭轉折與預計分鐘數）",
                    fix="請作者親手為每頁補上簡短口說提詞與計時分配，確認上台前完全理解每頁內容。",
                )
            )
        max_spoken = minutes * 240
        rec_spoken = minutes * 210
        if total_notes_units > max_spoken:
            est_min = total_notes_units / 210.0
            add(
                Finding(
                    rule_id="R5D",
                    severity="BLOCK",
                    location="簡報備忘稿時間預算",
                    message=f"講稿估算字數約 {total_notes_units} 字（預估 {est_min:.1f} 分鐘），超過 {minutes} 分鐘硬上限 {max_spoken} 字（建議控制在 {rec_spoken} 字以內）",
                    excerpt=f"預估 {est_min:.1f} 分鐘 > 上限 {minutes} 分鐘",
                    fix="刪減背景與細節，以每分鐘 180–210 字重算並開計時器完整演練至少一次。",
                )
            )

    # R5D: Slide count vs time budget
    max_content_block = max(6, int(minutes * 1.2))
    max_content_warn = max(5, int(minutes * 0.95))
    min_rec_slides = max(3, min(max_content_warn - 1, int(minutes * 0.6)))
    if len(content_slides) > max_content_block:
        sec_per_slide = (minutes * 60) / len(content_slides)
        add(
            Finding(
                rule_id="R5D",
                severity="BLOCK",
                location="簡報總頁數",
                message=f"實質內容頁達 {len(content_slides)} 頁（{minutes} 分鐘內平均每頁僅 {sec_per_slide:.0f} 秒），極高機率超時講不完",
                excerpt=f"{len(content_slides)} 頁內容 / {minutes} 分鐘",
                fix=f"將 {minutes} 分鐘報告之實質內容頁精簡至 {min_rec_slides}–{max_content_warn} 頁，聚焦架構、核心論證與結論。",
            )
        )
    elif len(content_slides) > max_content_warn:
        add(
            Finding(
                rule_id="R5D",
                severity="WARN",
                location="簡報總頁數",
                message=f"實質內容頁為 {len(content_slides)} 頁，{minutes} 分鐘節奏偏緊",
                excerpt=f"{len(content_slides)} 頁內容 / {minutes} 分鐘",
                fix="務必實際計時演練，必要時合併次要頁面並預留 2 分鐘緩衝。",
            )
        )

    # R5E: Background/history bloat & mandatory 3 pillars (架構 / 論述脈絡 / 研究結果)
    if len(content_slides) >= 4:
        bg_ratio = len(bg_slides) / len(content_slides)
        est_bg_min = minutes * bg_ratio
        if bg_ratio > 0.35:
            add(
                Finding(
                    rule_id="R5E",
                    severity="BLOCK",
                    location="時間與篇幅配比（背景／法制史）",
                    message=f"背景／法制史／立法沿革佔 {len(bg_slides)}/{len(content_slides)} 頁（{bg_ratio:.0%}，約耗 {est_bg_min:.1f} 分鐘），嚴重擠壓核心分析與結論時間",
                    excerpt="背景頁：" + "、".join(f"#{s.index} {s.title}" for s in bg_slides[:4]),
                    fix=f"將背景與立法沿革壓縮至實質內容頁 ≤ 25%（{minutes} 分鐘內控制在 {minutes * 0.25:.0f} 分鐘以內），把主要時間留給核心論證與研究結果。",
                )
            )
        elif bg_ratio > 0.25:
            add(
                Finding(
                    rule_id="R5E",
                    severity="WARN",
                    location="時間與篇幅配比（背景／法制史）",
                    message=f"背景／沿革佔比偏高（{len(bg_slides)}/{len(content_slides)} 頁，{bg_ratio:.0%}）",
                    excerpt="背景頁：" + "、".join(f"#{s.index} {s.title}" for s in bg_slides[:4]),
                    fix="檢視是否可將沿革濃縮為 1 頁時間軸，避免前段拖延導致後半段講不完。",
                )
            )

        if len(core_slides) == 0:
            add(
                Finding(
                    rule_id="R5E",
                    severity="BLOCK",
                    location="簡報結構",
                    message="缺少「核心分析／論述脈絡」頁面，無法呈現作者主要法律／社科論證",
                    excerpt="（核心分析頁數為 0）",
                    fix="增設核心爭點、關鍵裁判評析或比較法對照頁，佔全場 ≥ 50% 時間。",
                )
            )
        if len(concl_slides) == 0:
            add(
                Finding(
                    rule_id="R5E",
                    severity="BLOCK",
                    location="簡報結構",
                    message="缺少「研究結果／結論」頁面",
                    excerpt="（結論頁數為 0）",
                    fix="補上明確的結論與建議頁（佔最後 15%–20% 時間），勿講到一半時間到卻未亮出結論。",
                )
            )

    early_text = "\n".join(s.title + "\n" + s.body_text for s in slides[:3])
    if len(slides) >= 4 and not R5_ARCH_KEYWORD_RE.search(early_text):
        add(
            Finding(
                rule_id="R5E",
                severity="WARN",
                location="前 3 頁開場結構",
                message="前 3 頁未見「研究架構／論述脈絡／大綱」導覽頁",
                excerpt="前 3 頁標題：" + " / ".join(s.title for s in slides[:3]),
                fix="於第 2 頁清楚展示研究問題、整體架構與各節預估時間。",
            )
        )

    stats = {
        "total_slides": len(slides),
        "content_slides": len(content_slides),
        "background_slides": len(bg_slides),
        "core_slides": len(core_slides),
        "conclusion_slides": len(concl_slides),
        "slides_with_notes": slides_with_notes,
        "total_notes_spoken_units": total_notes_units,
        "notes_supported": notes_supported,
        "target_minutes": minutes,
        "paper_crosscheck_enabled": bool(paper_paragraphs),
    }
    return findings, stats


# ---------------------------------------------------------------------------
# Oral defense drill target extractor (Mode C)
# ---------------------------------------------------------------------------


def extract_drill_targets(
    paper_doc: PaperDoc | None,
    slides: list[Slide] | None,
    minutes: int,
) -> dict[str, object]:
    cited_authorities: list[dict[str, str]] = []
    seen_auth: set[str] = set()
    doctrinal_splits: list[dict[str, str]] = []
    author_claims: list[dict[str, str]] = []
    foreign_jurisdictions: list[dict[str, object]] = []
    conclusion_claims: list[dict[str, str]] = []

    if paper_doc is not None:
        non_ref = [p for p in paper_doc.paragraphs if p.section_role != "references"]
        for p in non_ref:
            loc = f"{p.section_title} > 第{p.index}段"
            if p.section_role == "body":
                for auth in R4_AUTHORITY_RE.findall(p.text):
                    cleaned_auth = re.sub(r"\s+", " ", auth).strip()
                    auth_key = _authority_dedup_key(cleaned_auth)
                    if cleaned_auth and auth_key not in seen_auth and len(cited_authorities) < 6:
                        seen_auth.add(auth_key)
                        cited_authorities.append({"authority": cleaned_auth, "location": loc})
                if (
                    ("肯定說" in p.text and "否定說" in p.text)
                    or ("甲說" in p.text and "乙說" in p.text)
                ) and len(doctrinal_splits) < 3:
                    doctrinal_splits.append({"location": loc, "excerpt": trim_excerpt(p.text, 90)})
                if R4_ANALYSIS_RE.search(p.text) and len(author_claims) < 4:
                    author_claims.append({"location": loc, "excerpt": trim_excerpt(p.text, 90)})
            elif p.section_role == "conclusion" and len(conclusion_claims) < 3:
                conclusion_claims.append({"location": loc, "excerpt": trim_excerpt(p.text, 90)})

        _, detected_jurs, outliers = _scan_foreign_jurisdictions(
            non_ref, paper_doc.footnotes, paper_doc.table_texts
        )
        for item in detected_jurs:
            foreign_jurisdictions.append(
                {
                    "jurisdiction": item["jurisdiction"],
                    "required_langs": item["required_langs"],
                    "mentions": item["mentions"],
                    "has_original_anchor": item["has_original_anchor"],
                }
            )
        for m in outliers:
            if not any(f["jurisdiction"] == m for f in foreign_jurisdictions):
                foreign_jurisdictions.append(
                    {
                        "jurisdiction": m,
                        "required_langs": ["outlier"],
                        "mentions": 1,
                        "has_original_anchor": False,
                    }
                )

    slide_hotspots: dict[str, object] = {}
    if slides is not None:
        content_slides = [s for s in slides if s.role not in {"cover", "outline", "references"}]
        bg_slides = [s for s in content_slides if s.role == "background"]
        core_slides = [s for s in content_slides if s.role == "core"]
        concl_slides = [s for s in content_slides if s.role == "conclusion"]
        densest = max(content_slides, key=lambda s: s.char_count) if content_slides else None
        buzz_slides = [s for s in content_slides if R5_BUZZWORD_TITLE_RE.search(s.title)]
        slide_hotspots = {
            "total_slides": len(slides),
            "content_slides": len(content_slides),
            "target_minutes": minutes,
            "background_slides": [f"#{s.index} {s.title}" for s in bg_slides],
            "core_slides": [f"#{s.index} {s.title}" for s in core_slides[:5]],
            "conclusion_slides": [f"#{s.index} {s.title}" for s in concl_slides],
            "densest_slide": (
                {"index": densest.index, "title": densest.title, "char_count": densest.char_count}
                if densest
                else None
            ),
            "abstract_title_slides": [f"#{s.index} {s.title}" for s in buzz_slides],
        }

    # Build a 5-slot exam blueprint grounded in real extracted targets
    slots: list[dict[str, str]] = []
    q1_used_claim0 = False
    if cited_authorities:
        top_auth = "、".join(a["authority"] for a in cited_authorities[:2])
        slots.append(
            {
                "slot": "Q1｜代表判決／法源深挖",
                "target": top_auth,
                "angle": "要求脫稿說明該裁判事實爭點、法院核心理由，以及本文不同意之具體推理環節。",
            }
        )
    else:
        q1_used_claim0 = bool(author_claims)
        slots.append(
            {
                "slot": "Q1｜核心資料與論據檢驗",
                "target": author_claims[0]["excerpt"] if author_claims else "本文核心主張",
                "angle": "要求說出支撐核心論點最有力的實證資料或一手判例，而非泛談理論。",
            }
        )

    q2_claim = (
        author_claims[1]
        if (q1_used_claim0 and len(author_claims) > 1)
        else (None if q1_used_claim0 else (author_claims[0] if author_claims else None))
    )
    if doctrinal_splits or q2_claim:
        target_text = doctrinal_splits[0]["excerpt"] if doctrinal_splits else q2_claim["excerpt"]
        slots.append(
            {
                "slot": "Q2｜反方立場壓力測試",
                "target": target_text,
                "angle": "扮演支持反對說之評審，質疑本文立場會造成的體系衝突或實務濫用風險。",
            }
        )
    else:
        slots.append(
            {
                "slot": "Q2｜作者獨立立場確認",
                "target": "全文核心論點",
                "angle": "要求用一句話說出「拿掉資料整理後，本文自己的原創觀點是什麼」。",
            }
        )

    if foreign_jurisdictions:
        fj = foreign_jurisdictions[0]
        anchor_note = "已見原文錨點" if fj["has_original_anchor"] else "未見原文錨點（高風險）"
        slots.append(
            {
                "slot": "Q3｜比較法選樣與原文查核",
                "target": f"{fj['jurisdiction']}（出現 {fj['mentions']} 次，{anchor_note}）",
                "angle": "追問為何選該國法制而非他國，並抽考具體原文條文／判決是否親眼查核過。",
            }
        )
    else:
        slots.append(
            {
                "slot": "Q3｜研究界線與方法論挑戰",
                "target": "研究範圍與切入視角",
                "angle": "追問為何排除其他相鄰爭點或方法，該限制會不會動搖本文主要結論。",
            }
        )

    if slide_hotspots and slide_hotspots.get("densest_slide"):
        ds = slide_hotspots["densest_slide"]
        assert isinstance(ds, dict)
        slots.append(
            {
                "slot": "Q4｜簡報脫稿解說與銜接",
                "target": f"投影片 #{ds['index']}「{ds['title']}」（全份字數最多，共 {ds['char_count']} 字）",
                "angle": "要求不看備忘稿，30 秒講清楚這頁要證明什麼、以及下一頁怎麼承接。",
            }
        )
    else:
        slots.append(
            {
                "slot": "Q4｜核心論述邏輯鏈檢驗",
                "target": "各章節推論銜接",
                "angle": "要求用 45 秒一口氣串起「問題意識 → 核心論證 → 結論」，並脫稿延伸說明關鍵論點。",
            }
        )

    if slide_hotspots and slide_hotspots.get("total_slides"):
        bg_list = slide_hotspots.get("background_slides", [])
        bg_desc = "、".join(bg_list[:3]) if isinstance(bg_list, list) and bg_list else "中段次要頁"
        slots.append(
            {
                "slot": "Q5｜時間壓力刪頁與結論落地",
                "target": f"{minutes} 分鐘場次（背景頁：{bg_desc}）",
                "angle": "模擬剩 3 分鐘響鈴應變：立刻說出跳過哪 2 頁，並在 45 秒內講完最具體的結論建議。",
            }
        )
    else:
        slots.append(
            {
                "slot": "Q5｜結論落地與具體建議",
                "target": conclusion_claims[0]["excerpt"] if conclusion_claims else "結論建議",
                "angle": "追問本文所提修法或實務審查基準的具體操作門檻、與既有文獻差異及潛在副作用。",
            }
        )

    return {
        "cited_authorities": cited_authorities,
        "doctrinal_splits": doctrinal_splits,
        "author_claims": author_claims,
        "foreign_jurisdictions": foreign_jurisdictions,
        "conclusion_claims": conclusion_claims,
        "slide_hotspots": slide_hotspots,
        "exam_blueprint": slots,
    }


def format_drill_report(target_label: str, plan: dict[str, object]) -> str:
    lines: list[str] = [
        "=== TW Academic Report Gate (drill) ===",
        f"Target : {target_label}",
        "Next   : 依 references/oral-defense-drill.md 一次問 1 題，每題追問 1 輪後給 3 行講評，5 題結束產出上台急救卡。",
        "",
        "--- 5 題教授抽考藍圖（依實際稿件抽出） ---",
    ]
    slots = plan["exam_blueprint"]
    assert isinstance(slots, list)
    for s in slots:
        lines.append(s["slot"])
        lines.append(f"   抽考點：{s['target']}")
        lines.append(f"   追問方向：{s['angle']}")

    auths = plan["cited_authorities"]
    if isinstance(auths, list) and auths:
        lines.append("")
        lines.append("--- 稿件實際引用裁判／法源（供抽考） ---")
        for a in auths:
            lines.append(f"- {a['authority']}（{a['location']}）")

    fjs = plan["foreign_jurisdictions"]
    if isinstance(fjs, list) and fjs:
        lines.append("")
        lines.append("--- 稿件涉及之外國法制 ---")
        for f in fjs:
            flag = "有原文錨點" if f["has_original_anchor"] else "未見原文錨點"
            lines.append(f"- {f['jurisdiction']}（{f['mentions']} 次｜{flag}）")

    sh = plan["slide_hotspots"]
    if isinstance(sh, dict) and sh:
        lines.append("")
        lines.append(
            f"--- 簡報熱點（共 {sh['total_slides']} 頁／目標 {sh['target_minutes']} 分鐘） ---"
        )
        if sh.get("densest_slide"):
            ds = sh["densest_slide"]
            lines.append(f"- 字數最多頁：#{ds['index']} {ds['title']}（{ds['char_count']} 字）")
        if sh.get("background_slides"):
            lines.append("- 背景／沿革頁：" + "、".join(sh["background_slides"]))
        if sh.get("abstract_title_slides"):
            lines.append("- 抽象標題頁：" + "、".join(sh["abstract_title_slides"]))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Read-only citation & legal-source verification inventory
# ---------------------------------------------------------------------------


def _clean_doi(raw: str) -> str:
    cleaned = raw.rstrip(".,;。）]>」』")
    while cleaned.endswith(")") and cleaned.count(")") > cleaned.count("("):
        cleaned = cleaned[:-1]
    return cleaned


def extract_citations_inventory(doc: PaperDoc) -> dict[str, object]:
    authorities: list[dict[str, str]] = []
    seen_auth: set[str] = set()
    statutes: list[dict[str, str]] = []
    seen_statutes: set[str] = set()
    bibliography: list[dict[str, str]] = []
    seen_bib: set[str] = set()
    dois: list[dict[str, str]] = []
    seen_dois: set[str] = set()
    urls: list[dict[str, object]] = []
    seen_urls: set[str] = set()

    def scan_dois(text: str, loc: str) -> None:
        for m_doi in R9_DOI_RE.finditer(text):
            cleaned_doi = _clean_doi(m_doi.group(1))
            key = cleaned_doi.lower()
            if cleaned_doi and key not in seen_dois:
                seen_dois.add(key)
                dois.append({"doi": cleaned_doi, "location": loc})

    def scan_text(text: str, loc: str) -> None:
        for auth in R4_AUTHORITY_RE.findall(text):
            cleaned = re.sub(r"\s+", " ", auth).strip()
            auth_key = _authority_dedup_key(cleaned)
            if cleaned and auth_key not in seen_auth:
                seen_auth.add(auth_key)
                authorities.append({"authority": cleaned, "location": loc})
        for raw_st in STATUTE_TW_RE.findall(text):
            cleaned_st = _clean_tw_statute(raw_st)
            if len(cleaned_st) >= 4 and cleaned_st not in seen_statutes:
                seen_statutes.add(cleaned_st)
                statutes.append({"statute": cleaned_st, "location": loc})
        for f_st in STATUTE_FOREIGN_RE.findall(text):
            cleaned_fst = re.sub(r"\s+", " ", f_st).strip()
            if cleaned_fst and cleaned_fst not in seen_statutes:
                seen_statutes.add(cleaned_fst)
                statutes.append({"statute": cleaned_fst, "location": loc})
        scan_dois(text, loc)
        for m_url in R9_URL_RE.finditer(text):
            raw_url = m_url.group(0).rstrip(".,;。)）]>」』")
            if raw_url and raw_url not in seen_urls:
                seen_urls.add(raw_url)
                urls.append(
                    {
                        "url": raw_url,
                        "location": loc,
                        "has_access_date": bool(R9_ACCESS_DATE_RE.search(text)),
                        "has_ai_tracking": bool(R9_AI_URL_TRACKING_RE.search(raw_url)),
                    }
                )

    for p in doc.paragraphs:
        loc = f"{p.section_title} > 第{p.index}段"
        scan_text(p.text, loc)
        if p.section_role == "references":
            entry = trim_excerpt(p.text, 160)
            if entry not in seen_bib:
                seen_bib.add(entry)
                bibliography.append({"entry": entry, "location": loc})

    for fn_idx, fn_text in enumerate(doc.footnotes, start=1):
        loc = f"註腳 #{fn_idx}"
        scan_text(fn_text, loc)
        if R9_ACADEMIC_CITE_CUE_RE.search(fn_text) or R9_YEAR_CONTEXT_RE.search(fn_text):
            entry = trim_excerpt(fn_text, 160)
            if entry not in seen_bib:
                seen_bib.add(entry)
                bibliography.append({"entry": entry, "location": loc})

    for tbl_idx, tbl_text in enumerate(doc.table_texts, start=1):
        loc = f"表格 #{tbl_idx}"
        for row_text in tbl_text.splitlines():
            if row_text.strip():
                scan_text(row_text, loc)

    for href, loc in doc.hyperlinks:
        cleaned_href = href.rstrip(".,;。)）]>」』")
        scan_dois(cleaned_href, loc)
        if cleaned_href and cleaned_href not in seen_urls:
            seen_urls.add(cleaned_href)
            urls.append(
                {
                    "url": cleaned_href,
                    "location": loc,
                    "has_access_date": False,
                    "has_ai_tracking": bool(R9_AI_URL_TRACKING_RE.search(cleaned_href)),
                }
            )

    non_ref = [p for p in doc.paragraphs if p.section_role != "references"]
    _, detected_jurs, outliers = _scan_foreign_jurisdictions(non_ref, doc.footnotes, doc.table_texts)
    foreign_jurisdictions: list[dict[str, object]] = [
        {
            "jurisdiction": item["jurisdiction"],
            "required_langs": item["required_langs"],
            "mentions": item["mentions"],
            "has_original_anchor": item["has_original_anchor"],
        }
        for item in detected_jurs
    ]
    for m in outliers:
        if not any(f["jurisdiction"] == m for f in foreign_jurisdictions):
            foreign_jurisdictions.append(
                {
                    "jurisdiction": m,
                    "required_langs": ["outlier"],
                    "mentions": 1,
                    "has_original_anchor": False,
                }
            )

    return {
        "counts": {
            "authorities": len(authorities),
            "statutes": len(statutes),
            "bibliography": len(bibliography),
            "dois": len(dois),
            "urls": len(urls),
            "urls_missing_access_date": sum(1 for u in urls if not u["has_access_date"]),
            "urls_with_ai_tracking": sum(1 for u in urls if u["has_ai_tracking"]),
            "foreign_jurisdictions": len(foreign_jurisdictions),
        },
        "authorities": authorities,
        "statutes": statutes,
        "bibliography": bibliography,
        "dois": dois,
        "urls": urls,
        "foreign_jurisdictions": foreign_jurisdictions,
    }


def format_citations_report(target: str, inv: dict[str, object]) -> str:
    counts = inv["counts"]
    assert isinstance(counts, dict)
    lines: list[str] = [
        "=== TW Academic Report Gate (citations) ===",
        f"Target : {target}",
        (
            f"Summary: 裁判／法源 {counts['authorities']} 項 | 條文 {counts['statutes']} 項 | "
            f"參考文獻／註腳書目 {counts['bibliography']} 筆 | DOI {counts['dois']} 筆 | "
            f"網址 {counts['urls']} 筆（缺瀏覽日 {counts['urls_missing_access_date']} 筆）| "
            f"外國法制 {counts['foreign_jurisdictions']} 項"
        ),
        "Note   : 本清單供作者交稿前或教師／口委初篩時逐筆查核真偽與現行效力（防 AI 幻覺）；切勿僅憑自動化規則標記直接認定抄襲或代寫。",
    ]

    auths = inv["authorities"]
    if isinstance(auths, list) and auths:
        lines.append("")
        lines.append("--- 待查證裁判／釋字／函釋 ---")
        for i, a in enumerate(auths, start=1):
            lines.append(f"[ ] {i}. {a['authority']}（{a['location']}）")

    stats_list = inv["statutes"]
    if isinstance(stats_list, list) and stats_list:
        lines.append("")
        lines.append("--- 待核對現行法條 ---")
        for i, s in enumerate(stats_list, start=1):
            lines.append(f"[ ] {i}. {s['statute']}（{s['location']}）")

    bib = inv["bibliography"]
    if isinstance(bib, list) and bib:
        lines.append("")
        lines.append("--- 待核對參考文獻與學術註腳（請查核作者、篇名、年份、頁碼是否真實存在） ---")
        for i, b in enumerate(bib, start=1):
            lines.append(f"[ ] {i}. {b['entry']}（{b['location']}）")

    doi_list = inv["dois"]
    if isinstance(doi_list, list) and doi_list:
        lines.append("")
        lines.append("--- 學術 DOI ---")
        for i, d in enumerate(doi_list, start=1):
            lines.append(f"[ ] {i}. {d['doi']}（{d['location']}）")

    url_list = inv["urls"]
    if isinstance(url_list, list) and url_list:
        lines.append("")
        lines.append("--- 網路來源網址 ---")
        for i, u in enumerate(url_list, start=1):
            flag = "已標瀏覽日" if u["has_access_date"] else "缺瀏覽日"
            ai_tag = "｜含 AI 來源參數，請核對一手頁面" if u.get("has_ai_tracking") else ""
            lines.append(f"[ ] {i}. {u['url']}（{flag}{ai_tag}｜{u['location']}）")

    fjs = inv["foreign_jurisdictions"]
    if isinstance(fjs, list) and fjs:
        lines.append("")
        lines.append("--- 涉及之外國法制 ---")
        for f in fjs:
            flag = "有原文錨點" if f["has_original_anchor"] else "未見原文錨點"
            lines.append(f"[ ] {f['jurisdiction']}（{f['mentions']} 次｜{flag}）")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Mode B read-only batch screening (files, directories, and .zip archives)
# ---------------------------------------------------------------------------

BATCH_SUPPORTED_SUFFIXES = {".docx", ".pdf", ".md", ".markdown", ".txt"}
BATCH_READONLY_NOTICE = (
    "本批次報表為唯讀初篩彙總，僅供人工複查與約談提問參考；"
    "不提供分數、排名或 AI 機率，切勿僅憑規則標記認定抄襲或代寫。"
)


def _decode_zip_member_name(info: zipfile.ZipInfo) -> str:
    """Decode legacy non-UTF-8 ZIP filenames (e.g. Windows Big5/CP950) cleanly."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    raw = name.encode("cp437")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp950", "replace")


def _is_ignored_batch_path(parts: Sequence[str]) -> bool:
    return any(
        part == "__MACOSX" or part.startswith(".") or part.startswith("~$")
        for part in parts
    )


def _make_batch_error_row(display_name: str, error_msg: str) -> dict[str, object]:
    return {
        "file": display_name,
        "status": "ERROR",
        "error": error_msg,
        "block_count": 0,
        "warn_count": 0,
        "block_rules": [],
        "warn_rules": [],
        "authorities_count": 0,
        "statutes_count": 0,
        "dois_count": 0,
        "urls_count": 0,
        "urls_missing_access_date": 0,
        "urls_with_ai_tracking": 0,
        "foreign_without_anchor": [],
        "review_hints": [f"解析失敗：{trim_excerpt(error_msg, 60)}"],
    }


def _audit_single_batch_file(
    display_name: str,
    file_path: Path,
    readable_langs: set[str],
    ignored_rules: set[str],
    profile: str,
) -> dict[str, object]:
    try:
        paper_doc = load_paper(file_path)
        findings, _ = audit_paper(paper_doc, readable_langs, ignored_rules, profile=profile)
        inv = extract_citations_inventory(paper_doc)
    except Exception as exc:
        return _make_batch_error_row(display_name, str(exc))

    blocks = [f for f in findings if f.severity == "BLOCK"]
    warns = [f for f in findings if f.severity == "WARN"]
    block_rules = sorted({f.rule_id for f in blocks})
    warn_rules = sorted({f.rule_id for f in warns})
    counts = inv["counts"]
    assert isinstance(counts, dict)
    fjs = inv["foreign_jurisdictions"]
    assert isinstance(fjs, list)
    unanchored = [str(j["jurisdiction"]) for j in fjs if not j.get("has_original_anchor")]

    hints: list[str] = []
    if block_rules:
        hints.append(f"BLOCK({','.join(block_rules)})")
    if counts["urls_missing_access_date"]:
        hints.append(f"缺瀏覽日網址 {counts['urls_missing_access_date']} 筆")
    if counts["urls_with_ai_tracking"]:
        hints.append(f"AI參數連結 {counts['urls_with_ai_tracking']} 筆")
    if unanchored:
        hints.append(f"無原文錨點外國法：{'／'.join(unanchored)}")
    if not hints:
        hints.append("無待優先抽查項目")

    return {
        "file": display_name,
        "status": "OK",
        "error": "",
        "block_count": len(blocks),
        "warn_count": len(warns),
        "block_rules": block_rules,
        "warn_rules": warn_rules,
        "authorities_count": int(counts["authorities"]),
        "statutes_count": int(counts["statutes"]),
        "dois_count": int(counts["dois"]),
        "urls_count": int(counts["urls"]),
        "urls_missing_access_date": int(counts["urls_missing_access_date"]),
        "urls_with_ai_tracking": int(counts["urls_with_ai_tracking"]),
        "foreign_without_anchor": unanchored,
        "review_hints": hints,
    }


def run_batch_audit(
    targets: Sequence[Path],
    readable_langs: set[str],
    ignored_rules: set[str],
    profile: str = "law",
) -> dict[str, object]:
    import tempfile

    for t in targets:
        if not t.exists():
            raise FileNotFoundError(f"Path not found: {t}")

    rows: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        zip_idx = 0
        for target in targets:
            if target.is_dir():
                for fpath in sorted(p for p in target.rglob("*") if p.is_file()):
                    rel = fpath.relative_to(target)
                    if _is_ignored_batch_path(rel.parts):
                        continue
                    if fpath.suffix.lower() not in BATCH_SUPPORTED_SUFFIXES:
                        continue
                    rows.append(
                        _audit_single_batch_file(
                            rel.as_posix(), fpath, readable_langs, ignored_rules, profile
                        )
                    )
            elif target.suffix.lower() == ".zip":
                try:
                    zf_ctx = zipfile.ZipFile(target, "r")
                except zipfile.BadZipFile as exc:
                    rows.append(_make_batch_error_row(target.name, f"無法開啟 ZIP 壓縮檔：{exc}"))
                    continue
                with zf_ctx as zf:
                    entries: list[tuple[str, zipfile.ZipInfo]] = []
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        decoded = _decode_zip_member_name(info).replace("\\", "/")
                        parts = [seg for seg in decoded.split("/") if seg and seg != "."]
                        if not parts or ".." in parts or decoded.startswith("/"):
                            continue
                        if _is_ignored_batch_path(parts):
                            continue
                        if Path(parts[-1]).suffix.lower() not in BATCH_SUPPORTED_SUFFIXES:
                            continue
                        entries.append(("/".join(parts), info))
                    entries.sort(key=lambda item: item[0])
                    for display_rel, info in entries:
                        zip_idx += 1
                        staged = tmp_root / f"z{zip_idx}{Path(display_rel).suffix.lower()}"
                        staged.write_bytes(zf.read(info))
                        rows.append(
                            _audit_single_batch_file(
                                f"{target.name}!{display_rel}",
                                staged,
                                readable_langs,
                                ignored_rules,
                                profile,
                            )
                        )
            else:
                rows.append(
                    _audit_single_batch_file(
                        target.name, target, readable_langs, ignored_rules, profile
                    )
                )

    summary = {
        "profile": profile,
        "readable_langs": sorted(readable_langs),
        "total_files": len(rows),
        "ok_files": sum(1 for r in rows if r["status"] == "OK"),
        "error_files": sum(1 for r in rows if r["status"] == "ERROR"),
        "files_with_blocks": sum(1 for r in rows if int(r["block_count"]) > 0),  # type: ignore[arg-type]
        "files_with_warns": sum(1 for r in rows if int(r["warn_count"]) > 0),  # type: ignore[arg-type]
        "files_with_missing_access_date": sum(
            1 for r in rows if int(r["urls_missing_access_date"]) > 0  # type: ignore[arg-type]
        ),
        "files_with_ai_tracking_urls": sum(
            1 for r in rows if int(r["urls_with_ai_tracking"]) > 0  # type: ignore[arg-type]
        ),
        "files_with_unanchored_foreign_law": sum(
            1 for r in rows if bool(r["foreign_without_anchor"])
        ),
        "readonly_notice": BATCH_READONLY_NOTICE,
    }
    return {"summary": summary, "files": rows}


def _md_cell(text: str) -> str:
    return text.replace("|", "｜").replace("\n", " ").strip()


def format_batch_report(target_label: str, batch: dict[str, object]) -> str:
    summary = batch["summary"]
    rows = batch["files"]
    assert isinstance(summary, dict) and isinstance(rows, list)
    lines: list[str] = [
        "=== TW Academic Report Gate (batch) ===",
        f"Target : {target_label}",
        (
            f"Summary: Profile {summary['profile']} | 可核對語言 {','.join(summary['readable_langs'])} | "  # type: ignore[arg-type]
            f"共 {summary['total_files']} 份（成功 {summary['ok_files']} / 解析失敗 {summary['error_files']}）| "
            f"含 BLOCK {summary['files_with_blocks']} 份 | 含缺瀏覽日網址 {summary['files_with_missing_access_date']} 份 | "
            f"含 AI 參數連結 {summary['files_with_ai_tracking_urls']} 份 | 無原文錨點外國法 {summary['files_with_unanchored_foreign_law']} 份"
        ),
        f"Note   : {summary['readonly_notice']}",
    ]
    if not rows:
        lines.append("")
        lines.append("未找到可掃描的報告檔案（支援 .docx / .pdf / .md / .txt，或含上述檔案之目錄／.zip）。")
        return "\n".join(lines)

    lines.append("")
    lines.append(
        "| 檔名 | 狀態 | BLOCK | WARN | 裁判／法條 | DOI | 缺瀏覽日網址 | AI參數連結 | 無原文錨點外國法 | 優先抽查提示 |"
    )
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |")
    error_rows: list[dict[str, object]] = []
    for r in rows:
        if r["status"] == "ERROR":
            error_rows.append(r)
            lines.append(
                f"| {_md_cell(str(r['file']))} | ERROR | - | - | - | - | - | - | - | "
                f"{_md_cell('；'.join(r['review_hints']))} |"  # type: ignore[arg-type]
            )
            continue
        unanchored = "、".join(r["foreign_without_anchor"]) if r["foreign_without_anchor"] else "無"  # type: ignore[arg-type]
        hints = "；".join(r["review_hints"])  # type: ignore[arg-type]
        lines.append(
            f"| {_md_cell(str(r['file']))} | OK | {r['block_count']} | {r['warn_count']} | "
            f"{r['authorities_count']}／{r['statutes_count']} | {r['dois_count']} | "
            f"{r['urls_missing_access_date']} | {r['urls_with_ai_tracking']} | "
            f"{_md_cell(unanchored)} | {_md_cell(hints)} |"
        )

    if error_rows:
        lines.append("")
        lines.append("--- 解析失敗檔案（未中斷其餘掃描） ---")
        for i, er in enumerate(error_rows, start=1):
            lines.append(f"{i}. {er['file']}：{er['error']}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Output formatting & CLI
# ---------------------------------------------------------------------------


def format_report(
    mode: str,
    target: str,
    findings: list[Finding],
    stats: dict[str, object],
    strict: bool,
) -> tuple[str, int]:
    blocks = [f for f in findings if f.severity == "BLOCK"]
    warns = [f for f in findings if f.severity == "WARN"]
    failed = bool(blocks) or (strict and bool(warns))
    status = "FAIL" if failed else "PASS"

    lines: list[str] = [
        f"=== TW Academic Report Gate ({mode}) ===",
        f"Target : {target}",
        f"Status : {status}  (BLOCK: {len(blocks)}, WARN: {len(warns)})",
    ]

    if mode == "paper":
        lines.append(
            f"Stats  : Profile {stats.get('profile', 'law')} | 總段數 {stats['total_paragraphs']} "
            f"(緒論 {stats['intro_paragraphs']} / 本文 {stats['body_paragraphs']} / 結論 {stats['conclusion_paragraphs']}) | "
            f"資料彙整段 {stats['summary_or_authority_paragraphs']} / 自行分析段 {stats['analysis_paragraphs']} | "
            f"可核對語言 {','.join(stats['readable_langs'])}"  # type: ignore[arg-type]
        )
    elif mode == "slides":
        notes_summary = (
            f"備忘稿 {stats['slides_with_notes']}/{stats['total_slides']} 頁 "
            f"（約 {stats['total_notes_spoken_units']} 字）"
            if stats.get("notes_supported", True)
            else "備忘稿 不適用（PDF 不含備忘稿欄位，略過 R5C）"
        )
        lines.append(
            f"Stats  : 總頁數 {stats['total_slides']} "
            f"(實質頁 {stats['content_slides']}：背景 {stats['background_slides']} / "
            f"核心 {stats['core_slides']} / 結論 {stats['conclusion_slides']}) | "
            f"{notes_summary}| 目標 {stats['target_minutes']} 分鐘"
        )

    if not findings:
        lines.append("")
        lines.append(
            "自動規則檢查已全部通過。下一步：執行 citations 逐筆核對法源與書目真偽、依 references/adversarial-audit.md 完成交稿前盲審，或執行 drill 進入教授口試模擬演練。"
        )
    else:
        for sev_label, group in [("BLOCK (必須修正)", blocks), ("WARN (建議檢核)", warns)]:
            if not group:
                continue
            lines.append("")
            lines.append(f"--- {sev_label} ---")
            for i, f in enumerate(group, start=1):
                lines.append(f"{i}. [{f.rule_id}] {f.location}")
                lines.append(f"   問題：{f.message}")
                lines.append(f"   摘錄：{f.excerpt}")
                lines.append(f"   修正：{f.fix}")

    return "\n".join(lines), (1 if failed else 0)


def detect_pdf_backends() -> list[str]:
    """Return available optional PDF extraction backends in priority order."""
    import importlib.util
    import shutil

    available: list[str] = []
    if shutil.which("pdftotext"):
        available.append("pdftotext")
    for mod_name in ("pypdf", "PyPDF2", "pdfplumber"):
        if importlib.util.find_spec(mod_name) is not None:
            available.append(mod_name)
    return available


def run_doctor() -> int:
    ver = sys.version_info
    ok_ver = ver >= (3, 9)
    checks = [
        ("python_version", ok_ver, f"{ver.major}.{ver.minor}.{ver.micro} (need >= 3.9)"),
        ("stdlib_zipfile", hasattr(zipfile, "ZipFile"), "available"),
        ("stdlib_xml", hasattr(ET, "fromstring"), "available"),
    ]
    all_ok = all(ok for _, ok, _ in checks)
    pdf_backends = detect_pdf_backends()
    print("=== TW Academic Report Gate (doctor) ===")
    for name, ok, detail in checks:
        print(f"  [{'OK' if ok else 'FAIL'}] {name}: {detail}")
    if pdf_backends:
        print(f"  [OK] pdf_backend: {', '.join(pdf_backends)} (optional)")
    else:
        print(
            "  [INFO] pdf_backend: none (pdftotext/pypdf/PyPDF2/pdfplumber 未安裝；"
            "若需檢查 .pdf 請先轉存 .txt/.docx，或安裝 poppler-utils / pypdf)"
        )
    print(f"Status: {'READY' if all_ok else 'BROKEN'}")
    return 0 if all_ok else 2


def parse_csv_set(raw: str) -> set[str]:
    return {x.strip().lower() for x in raw.split(",") if x.strip()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic verification gate and oral-defense drill extractor for Taiwan legal & social-science reports and slides."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_paper = sub.add_parser("paper", help="Audit a report (.md, .txt, .docx, .pdf)")
    p_paper.add_argument("file", type=Path, help="Path to report file")
    p_paper.add_argument(
        "--profile",
        choices=("law", "social"),
        default="law",
        help="Discipline rule profile: law (strict legal convention, default) or social (social-science empirical convention)",
    )
    p_paper.add_argument(
        "--readable-langs",
        default="zh,en",
        help="Comma-separated languages the author can read & verify directly (default: zh,en)",
    )
    p_paper.add_argument("--ignore", default="", help="Comma-separated rule IDs to skip (e.g. R1,R8A,R8D)")
    p_paper.add_argument("--strict", action="store_true", help="Fail (exit 1) on WARN as well as BLOCK")
    p_paper.add_argument("--json", action="store_true", help="Emit JSON output")

    p_slides = sub.add_parser("slides", help="Audit presentation slides (.pptx, .pdf, .md, .txt)")
    p_slides.add_argument("file", type=Path, help="Path to slide deck file")
    p_slides.add_argument("--minutes", type=int, default=20, help="Target presentation time in minutes (default: 20)")
    p_slides.add_argument("--paper", type=Path, default=None, help="Optional report file to detect verbatim copy-paste")
    p_slides.add_argument("--ignore", default="", help="Comma-separated rule IDs to skip")
    p_slides.add_argument("--strict", action="store_true", help="Fail (exit 1) on WARN as well as BLOCK")
    p_slides.add_argument("--json", action="store_true", help="Emit JSON output")

    p_cit = sub.add_parser(
        "citations",
        help="Extract a read-only verification inventory of authorities, statutes, bibliography & URLs",
    )
    p_cit.add_argument("file", type=Path, help="Path to report file (.docx, .pdf, .md, .txt)")
    p_cit.add_argument("--json", action="store_true", help="Emit JSON output")

    p_batch = sub.add_parser(
        "batch",
        help="Read-only batch screening across multiple report files, directories, or .zip archives (Mode B)",
    )
    p_batch.add_argument(
        "targets",
        nargs="+",
        type=Path,
        help="One or more report files (.docx/.pdf/.md/.txt), directories, or .zip archives",
    )
    p_batch.add_argument(
        "--profile",
        choices=("law", "social"),
        default="law",
        help="Discipline rule profile: law (default) or social",
    )
    p_batch.add_argument(
        "--readable-langs",
        default="zh,en",
        help="Comma-separated languages the author can read & verify directly (default: zh,en)",
    )
    p_batch.add_argument("--ignore", default="", help="Comma-separated rule IDs to skip (e.g. R8A,R8B)")
    p_batch.add_argument("--json", action="store_true", help="Emit JSON output")

    p_drill = sub.add_parser("drill", help="Extract real exam targets from a report and/or slides for oral defense Q&A rehearsal")
    p_drill.add_argument("file", type=Path, help="Primary file: report (.docx/.pdf/.md/.txt) or slides (.pptx/.pdf/.md/.txt)")
    p_drill.add_argument("--slides", type=Path, default=None, help="Optional slide deck (.pptx/.pdf/.md/.txt) when primary file is a report")
    p_drill.add_argument("--paper", type=Path, default=None, help="Optional report (.docx/.pdf/.md/.txt) when primary file is a slide deck")
    p_drill.add_argument("--minutes", type=int, default=20, help="Target presentation time in minutes (default: 20)")
    p_drill.add_argument("--json", action="store_true", help="Emit JSON output")

    sub.add_parser("doctor", help="Check runtime environment readiness")

    args = parser.parse_args(argv)

    if args.command == "doctor":
        return run_doctor()

    ignored = {x.strip().upper() for x in getattr(args, "ignore", "").split(",") if x.strip()}

    try:
        if args.command == "paper":
            if not args.file.is_file():
                raise FileNotFoundError(f"File not found: {args.file}")
            paper_doc = load_paper(args.file)
            langs = parse_csv_set(args.readable_langs)
            findings, stats = audit_paper(paper_doc, langs, ignored, profile=args.profile)
            if args.json:
                failed = any(f.severity == "BLOCK" for f in findings) or (
                    args.strict and bool(findings)
                )
                payload = {
                    "mode": "paper",
                    "target": str(args.file),
                    "status": "FAIL" if failed else "PASS",
                    "stats": stats,
                    "findings": [asdict(f) for f in findings],
                }
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 1 if failed else 0
            report, code = format_report("paper", str(args.file), findings, stats, args.strict)
            print(report)
            return code

        if args.command == "slides":
            if not args.file.is_file():
                raise FileNotFoundError(f"File not found: {args.file}")
            if args.minutes < 1:
                raise ValueError("--minutes 必須大於或等於 1")
            slides = load_slides(args.file)
            paper_paras = load_paper(args.paper).paragraphs if args.paper else None
            findings, stats = audit_slides(slides, args.minutes, paper_paras, ignored)
            if args.json:
                failed = any(f.severity == "BLOCK" for f in findings) or (
                    args.strict and bool(findings)
                )
                payload = {
                    "mode": "slides",
                    "target": str(args.file),
                    "status": "FAIL" if failed else "PASS",
                    "stats": stats,
                    "findings": [asdict(f) for f in findings],
                }
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 1 if failed else 0
            report, code = format_report("slides", str(args.file), findings, stats, args.strict)
            print(report)
            return code

        if args.command == "citations":
            if not args.file.is_file():
                raise FileNotFoundError(f"File not found: {args.file}")
            paper_doc = load_paper(args.file)
            inv = extract_citations_inventory(paper_doc)
            if args.json:
                payload = {"mode": "citations", "target": str(args.file), **inv}
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 0
            print(format_citations_report(str(args.file), inv))
            return 0

        if args.command == "batch":
            langs = parse_csv_set(args.readable_langs)
            batch = run_batch_audit(args.targets, langs, ignored, profile=args.profile)
            target_label = ", ".join(str(t) for t in args.targets)
            if args.json:
                payload = {"mode": "batch", "target": target_label, **batch}
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 0
            print(format_batch_report(target_label, batch))
            return 0

        if args.command == "drill":
            if not args.file.is_file():
                raise FileNotFoundError(f"File not found: {args.file}")
            if args.minutes < 1:
                raise ValueError("--minutes 必須大於或等於 1")
            paper_path: Path | None = args.paper
            slides_path: Path | None = args.slides
            if (
                args.file.suffix.lower() == ".pptx"
                or (paper_path is not None and slides_path is None)
                or (
                    slides_path is None
                    and paper_path is None
                    and (
                        _looks_like_markdown_slides(args.file)
                        or _looks_like_pdf_slides(args.file)
                    )
                )
            ):
                slides_path = slides_path or args.file
            else:
                paper_path = paper_path or args.file

            paper_doc = load_paper(paper_path) if paper_path else None
            slides_list = load_slides(slides_path) if slides_path else None
            plan = extract_drill_targets(paper_doc, slides_list, args.minutes)
            targets = [str(p) for p in (paper_path, slides_path) if p]
            target_label = " + ".join(targets)
            if args.json:
                payload = {"mode": "drill", "target": target_label, **plan}
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 0
            print(format_drill_report(target_label, plan))
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    sys.exit(main())
