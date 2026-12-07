#!/usr/bin/env python3
"""Deterministic lint gate for user-facing docs (README.md, SKILL.md, references/*.md).

Encodes observed copy/structure failures into a rerunnable zero-dependency check
so future AI or human edits cannot reintroduce them silently.

Rules:
  D1  Translationese / stiff bureaucratic phrasing ("給<非人>用的", "經你確認", "非談判底線", "按需", "編碼為", "協議")
  D2  Filler onboarding fluff ("完全不需要懂程式", "跟著下面N步就好", "輕鬆上手")
  D3  Unfriendly insider/dev jargon in user-facing README body (outside <details>)
  D4  AI cliché phrases, Mainland slips, or semantic traps ("外語…中文", "解壓" without "縮")
  D5  SKILL.md open-standard frontmatter, referenced file integrity, and R8D heading-colon self-compliance
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class DocFinding:
    rule_id: str
    file: str
    line: int
    message: str
    excerpt: str


D1_README_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"給[^，。！？\n]{1,28}(?:報告|簡報|文章|論文|系統|專案|檔案|工具|程式碼|流程)用(?:的|之)"
        ),
        "英文 'for <thing>' 直譯贅詞（「給……用的」且受詞為物件而非人），請改為直接修飾（例：「台灣法律報告的 AI 工具」）。",
    ),
    (
        re.compile(r"(?:專為|為)[^，。！？\n]{1,20}(?:量身)?(?:打造|而生)"),
        "宣傳腔翻譯句型（「專為…打造」），請直接陳述用途。",
    ),
    (
        re.compile(
            r"(?:經你(?:確認|同意|核准)|予以(?:修改|改寫|處理)|進行(?:檢查|審查|改寫|教授口試|口試))"
        ),
        "公文腔或翻譯腔動詞，在白話說明文中讀起來生硬，請改為直接動詞（如「使用者同意才會修改」「檢查」）。",
    ),
    (
        re.compile(r"(?:非談判底線|編碼為|按需|有機整合|他項時長|直倒|生\s*PPT)"),
        "翻譯腔或黑話用詞，請改為自然台灣繁體說法。",
    ),
]

D1_SHARED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?:非談判底線|按需|有機整合|他項時長|直倒|生\s*PPT)"),
        "翻譯腔或黑話用詞，請改為自然台灣繁體說法。",
    ),
    (
        re.compile(r"(?:製作|演練)協議"),
        "「協議」為 protocol 誤譯，操作規範請改稱「指南」或「規範」。",
    ),
]

D2_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?:完全不(?:需要|必)懂程式|跟著下面\s*\d+\s*步(?:就好|即可)|"
            r"只要(?:簡單)?\s*\d+\s*步(?:就能|即可)|輕鬆上手|一鍵(?:搞定|完成|洗白))"
        ),
        "開場墊片廢話或浮誇用語，請刪除並直接進入步驟。",
    ),
]

D3_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?:洗稿|確定性閘門|靜態檢查|exit\s*code|stdlib|Linter)"),
        "面向一般 AI 聊天使用者的 README 主文出現圈內黑話或工程術語；請改為白話，或移入 <details> 開發者折疊區。",
    ),
]

D4_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?:司法實踐|裁判文書|域外法|頂層設計|抓手|賦能|倒逼|底層邏輯|高質量|至關重要|彰顯|可持續|政策落地|資源對接)"),
        "出現大陸用語或 AI 誇飾套語，請改為台灣自然用語。",
    ),
    (
        re.compile(r"外語[^。\n]{0,8}中文"),
        "語意錯誤：不可將「中文」歸類為「外語」，請改稱「語言」。",
    ),
    (
        re.compile(r"解壓(?!縮)"),
        "「解壓」偏簡稱，台灣慣用說法為「解壓縮」。",
    ),
]

HEADING_COLON_RE = re.compile(r"^#{1,6}\s+.*(?:：|(?<!\d)(?<!https)(?<!http):(?!\d)(?!//))")


def strip_details_preserving_lines(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_no, line_text) outside <details> and non-text fenced code blocks.

    User-facing copy-paste prompts in ```text blocks ARE included so D1-D4 catch prompt regressions.
    """
    out: list[tuple[int, str]] = []
    in_details = False
    in_non_text_code = False
    in_text_fence = False
    for idx, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```"):
            if in_non_text_code:
                in_non_text_code = False
            elif in_text_fence:
                in_text_fence = False
            else:
                lang = s[3:].strip().lower()
                if lang in {"", "text", "txt"}:
                    in_text_fence = True
                else:
                    in_non_text_code = True
            continue
        if "<details>" in s:
            in_details = True
            continue
        if "</details>" in s:
            in_details = False
            continue
        if in_details or in_non_text_code:
            continue
        out.append((idx, line))
    return out


def lint_readme(readme_path: Path) -> list[DocFinding]:
    findings: list[DocFinding] = []
    text = readme_path.read_text(encoding="utf-8")
    visible_lines = strip_details_preserving_lines(text)

    for line_no, line in visible_lines:
        for rule_id, patterns in [
            ("D1", D1_README_PATTERNS),
            ("D2", D2_PATTERNS),
            ("D3", D3_PATTERNS),
            ("D4", D4_PATTERNS),
        ]:
            for rx, msg in patterns:
                m = rx.search(line)
                if m:
                    findings.append(
                        DocFinding(
                            rule_id=rule_id,
                            file=readme_path.name,
                            line=line_no,
                            message=msg,
                            excerpt=m.group(0),
                        )
                    )
    return findings


def lint_markdown_self_compliance(md_path: Path, rel_name: str) -> list[DocFinding]:
    """Ensure SKILL.md and references/*.md obey our own R8D heading-colon ban and phrasing rules."""
    findings: list[DocFinding] = []
    in_code = False
    for line_no, line in enumerate(md_path.read_text(encoding="utf-8").splitlines(), start=1):
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if HEADING_COLON_RE.match(s):
            findings.append(
                DocFinding(
                    rule_id="D5",
                    file=rel_name,
                    line=line_no,
                    message="專案自家文件標題出現冒號，違反本 Skill 主張的 R8D 規範，請改為完整名詞短語或破折號「──」／「｜」。",
                    excerpt=s,
                )
            )
        for rx, msg in D1_SHARED_PATTERNS:
            m = rx.search(line)
            if m:
                findings.append(
                    DocFinding(
                        rule_id="D1",
                        file=rel_name,
                        line=line_no,
                        message=msg,
                        excerpt=m.group(0),
                    )
                )
    return findings


def lint_skill_integrity(repo_root: Path) -> list[DocFinding]:
    findings: list[DocFinding] = []
    skill_path = repo_root / "SKILL.md"
    if not skill_path.is_file():
        return [DocFinding("D5", "SKILL.md", 1, "缺少 SKILL.md", "missing")]

    text = skill_path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not m:
        findings.append(DocFinding("D5", "SKILL.md", 1, "缺少 YAML frontmatter", "missing frontmatter"))
        return findings

    fm = m.group(1)
    keys = [line.split(":", 1)[0].strip() for line in fm.splitlines() if ":" in line]
    if keys != ["name", "description"]:
        findings.append(
            DocFinding(
                "D5",
                "SKILL.md",
                1,
                f"跨平台 Agent Skill frontmatter 僅允許 name 與 description，目前為：{keys}",
                str(keys),
            )
        )

    for line_no, line in enumerate(text.splitlines(), start=1):
        for ref in re.findall(r"(?:scripts|references)/[A-Za-z0-9_.-]+", line):
            if not (repo_root / ref).is_file():
                findings.append(
                    DocFinding("D5", "SKILL.md", line_no, f"引用的檔案不存在：{ref}", ref)
                )

    findings.extend(lint_markdown_self_compliance(skill_path, "SKILL.md"))
    refs_dir = repo_root / "references"
    if refs_dir.is_dir():
        for ref_md in sorted(refs_dir.glob("*.md")):
            findings.extend(
                lint_markdown_self_compliance(ref_md, f"references/{ref_md.name}")
            )

    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint user-facing README copy and SKILL.md integrity.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory",
    )
    args = parser.parse_args(argv)

    root: Path = args.root
    findings: list[DocFinding] = []
    readme = root / "README.md"
    if readme.is_file():
        findings.extend(lint_readme(readme))
    else:
        findings.append(DocFinding("D5", "README.md", 1, "缺少 README.md", "missing"))
    findings.extend(lint_skill_integrity(root))

    status = "FAIL" if findings else "PASS"
    print(f"=== Doc & Skill Lint ({status}) ===")
    if not findings:
        print("文件文案與 SKILL.md 完整性檢查已全部通過。")
        return 0

    for i, f in enumerate(findings, start=1):
        print(f"{i}. [{f.rule_id}] {f.file}:{f.line}")
        print(f"   摘錄：{f.excerpt}")
        print(f"   問題：{f.message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
