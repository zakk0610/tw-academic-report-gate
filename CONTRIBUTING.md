# 開發與貢獻指南

本文件供維護者與貢獻者參考；一般使用者操作請見 [README.md](README.md)，設計脈絡與演進紀錄見 [docs/development-report.md](docs/development-report.md)。

## 腳本自測（修改規則、腳本或文件後必跑）

每次修改完畢與推送前，請確認以下四道檢查全數通過：

```bash
python3 -B scripts/verify_report.py doctor
python3 -B scripts/lint_docs.py
python3 -B scripts/test_verify_report.py
python3 -B scripts/check_coverage.py
```

## 測試與規則修改紀律

- **新規則必備文獻來源與資料驗證（放行門檻）**：任何新增的檢查規則（`scripts/verify_report.py`）、Skill 審查清單或評語準則（`SKILL.md`、`references/*.md`），都必須先具備明確的權威文獻／官方規格來源（如期刊引註體例、官方資料庫邊界或同儕審查方法論），且須以真實語料依 [docs/validation-protocol.md](docs/validation-protocol.md) 完成實測驗證（含誤報率檢驗）後才可放行；禁止只憑模型先驗印象或自造範例直接寫入新規則。
- **維持零依賴**：核心腳本僅使用 Python 3.9+ 標準函式庫（選配 PDF 解析工具除外，且測試必須以 mock 驗證外部工具路徑，不依賴本機或 CI 環境預裝）。
- **防誤報測試必驗前置條件**：撰寫「不應觸發某規則」的回歸測試時，禁止只斷言 `BLOCK == []`，須同步驗證該規則的進入門檻已滿足（例如測 `R4C` 須確認 `body_paragraphs >= 4` 與 `analysis_paragraphs >= 1`；測 `R8D` 豁免須確認標題確實進入標題清單並含冒號），避免條件沒進去造成假通過。
- **順手微調必補測試與跑覆蓋閘門**：測試全綠後若再微調邏輯，必須補上對應正反例並通過 [scripts/check_coverage.py](scripts/check_coverage.py)（要求所有異動可執行語句 100% 命中，且所有規則碼全數覆蓋）。
- **文案檢查與去識別化**：使用者面向文件（`README.md`、`SKILL.md`、`references/*.md`）須通過 [scripts/lint_docs.py](scripts/lint_docs.py)；第三方學生報告文本不可納入版本庫，公開文件不得留存可反查個人身分的姓名、學校、梯次、題目或完整網址。
