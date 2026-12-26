# tw-academic-report-gate Workspace Rules

## Copy & Taiwan Localization Gate
- Whenever editing user-facing copy, docs, or web UI in this repository, audit **all** text files—not only the subset covered by `scripts/lint_docs.py`—including `README.md`, `SKILL.md`, `CONTRIBUTING.md`, `references/*.md`, `docs/*.md`, `web/*`, and `apps-script/README.md`.
- Prefer running `/speak-human-tw` (listing proposed edits before modifying files unless the user explicitly skips confirmation) to catch Mainland-leaning phrasing (e.g., `自檢`, `域外法`, `脫敏`, `靶向`, `學術不端`, `朴素`, `硬編碼`, `正則`) and AI prose patterns.
- Follow `scripts/lint_docs.py` constraints in `README.md`, `SKILL.md`, and `references/*.md` (no `經你確認／經你同意`, no colon headings in `SKILL.md` / `references/*.md`).

## README & Web UI Sync
- Keep multi-point conceptual callouts in `README.md` (such as `設計理念`) split into short thematic paragraphs rather than a single dense blockquote.
- Keep the live GitHub Pages URL (`https://zakk0610.github.io/tw-academic-report-gate/`) linked near the top of `README.md`.
- Whenever button, tab, or checkbox labels change in `web/index.html`, update matching label references in `web/README.md` and `apps-script/README.md` in the same change.

## Rule Evidence & Validation Gate
- **No unverified new rules or checklists**: Any new checking rule (in `scripts/verify_report.py`), Skill audit/rubric rule (in `SKILL.md` or `references/*.md`), or web/CLI guidance rule MUST cite an explicit authoritative literature or official source (e.g., official Taiwan statute/court metadata, published citation manual/journal style guide, or peer-reviewed methodology) AND pass empirical validation on real corpus data per `docs/validation-protocol.md` (measuring hit rate and false-positive rate against `Dev`/`Holdout` or labeled real reports) before it may be merged or released.
- Never invent or hardcode legal/academic review rules solely from LLM prior knowledge or synthetic examples. If a candidate rule lacks a cited source or empirical data validation, keep it strictly as a proposal and do not ship it.

## Pre-Push Verification
- Run all repository gates before pushing: `verify_report.py doctor`, `lint_docs.py`, `test_verify_report.py`, `test_eval_harness.py`, `eval_harness.py check-manifest`, `check_coverage.py`, and `web/test_bridge.py`.
