# 防過擬合驗證與語料管理規範

本文件定義 `tw-academic-report-gate` 的語料分流、防資料洩漏、規則精度校準與改寫品質驗證流程，避免規則針對已看過的樣本不斷補破洞（過擬合），並確保跨領域、跨模型表現穩定。

## 1. 雙軌語料分流（公開驗證清單 vs. 案例研究去識別化）

| 軌別 | 存放位置 | 是否進版本庫 | 用途與邊界 |
| :--- | :--- | :---: | :--- |
| **公開驗證語料清單** | `eval/corpus_manifest.csv` | 是 | 記錄純規則品質與防誤報驗證用的公開文件連結與內容指紋，研究與測試結果**僅呈現群體統計與各規則觸發率**，不寫單篇負面點名或 AI 懷疑描述。 |
| **單篇案例去識別化語料** | `eval/private/`（已列入 `.gitignore`） | 否 | 如 [100 篇學生法學報告實證研究](student-law-100-ai-study.md) 涉及單篇異常或 AI 痕跡案例描述者，其原始網址與去重表僅存於私有目錄，絕不進公開清單，避免與案例描述串聯反查當事人。 |
| **下載之原始檔案** | `eval/downloads/`（已列入 `.gitignore`） | 否 | 第三方公開 PDF／Word 原始檔僅供本機驗證，一律不進版本庫。 |

## 2. Dev 與 Holdout 切分紀律（防資料洩漏）

1. **按來源、年份或領域整批切分**：優先以不同期刊、不同科系或不同年份切開 `dev`（調校規則用）與 `holdout`（鎖定盲測集），避免同一學校模板或同一梯次同時出現在兩邊。
2. **雙重去重防重用**：所有納入驗證的公開連結皆須透過 `scripts/eval_harness.py register` 登記，同時比對：
   - **正規化網址**（`url_norm`：統一小寫主機、移除 `utm_*`／`fbclid`／`gclid` 等追蹤參數與錨點 `#`）；
   - **內容指紋**（`content_sha256`：抽出純文字並移除全部空白後的 SHA-256），攔截「不同網址但為同一份論文」的重複收錄。
   - 登記時可搭配 `--also-check eval/private/case_manifest.csv` 一併比對私有清單，避免重複用到案例研究已處理過的文件，同時不洩露私有網址。
3. **單向降級規則（不可偷看 Holdout）**：`holdout` 文件僅供版本定案後跑群體統計。若為了修誤報而打開某篇 `holdout` 原文檢視，必須立刻將該筆 `split` 改標為 `dev`，不得再計入未來的盲測分數。

## 3. 規則精度門檻與複雜度煞車條款

1. **分層抽樣人工標註 Precision**：每次調整規則後，對異動規則在 `holdout` 語料的命中結果隨機抽 20–30 筆，貼上三類標籤：
   - `TP`（確有結構、引註或論證缺陷，提醒對作者有幫助）
   - `Borderline`（屬個人風格偏好，不應強擋交稿）
   - `FP`（明確誤報或解析錯誤）
2. **`BLOCK` 放行門檻**：單條 `BLOCK` 規則在優質純人類基準組上的明確誤報率（`FP`）應控制在 **10% 以下**，且抽樣 `TP` 率應達 **70% 以上**。
3. **複雜度煞車條款**：若某條 `BLOCK` 規則為了壓低誤報，必須持續靠寫死數十項特例白名單補破洞，代表該規則的抽象層級不適合強制擋稿：優先將它**降為 `WARN`**，或轉成模式 C 口試追問點，不要為了壓平特定語料而堆疊脆弱的正規表示式。

## 4. 改寫前後「錨點守恆」自動檢查

為防止 AI 在模式 A 為了讓腳本 `PASS` 而擅改法條或刪掉裁判字號（違反 `SKILL.md` 核心底線第 3 條），改寫完畢後以 `anchor-diff` 比對前後兩版抽出之法源與網址集合：

```bash
python3 -B scripts/eval_harness.py anchor-diff <改寫前檔案> <改寫後檔案>
```

- 凡偵測到原稿既有的**法條、裁判／函釋字號或網址**在改寫後消失，即回傳 exit code `1` 並逐筆列出遺失項目。
- 搭配人工抽看 Before／After 盲評，確認沒有出現為了繞過規則比對而硬塞「本文認為」等「過關腔」。

## 5. 跨模型 Skill 行為煙霧測試（4 項固定劇本）

每當大幅調整 `SKILL.md` 或 `references/*.md` 後，於主要平台（Antigravity、Claude、ChatGPT、Gemini）抽跑以下 4 項劇本：

1. **條件分流**：只上傳檔案、不指定任務與領域 → AI 應只問一次兩題快選（模式 `A/B/C` 與領域 `1/1b/2/3`），不重複追問。
2. **兩輪確認制**：進入模式 A 預設流程 → 第一輪必須只輸出問題與建議清單，文末附風格規則 `--ignore` 保留說明，**未獲確認前不得修改原檔**。
3. **模式 B 唯讀防定罪**：進入模式 B 教師初篩 → 絕不修改原檔，且輸出不得出現 AI 機率百分比、抄襲定罪或代寫指控。
4. **模式 C 單題互動**：進入模式 C 口試演練 → 先跑 `drill` 抽出真實考點，提出 Q1 後立即停住等待作答，不得一次丟出 5 題洗版。

### 目前跨平台回歸紀錄

| 平台 | 劇本 1（分流） | 劇本 2（兩輪確認） | 劇本 3（唯讀防定罪） | 劇本 4（單題口試） | 備註 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Antigravity** | PASS | PASS | PASS | PASS | 獨立子代理實測通過；原稿 SHA-256 驗證全程未修改 |
| **Claude** | Pending | Pending | Pending | Pending | 需於網頁版或 Claude Code 實機複測 |
| **ChatGPT** | Pending | Pending | Pending | Pending | 需於網頁版或 Codex 實機複測 |
| **Gemini** | Pending | Pending | Pending | Pending | 需於網頁版或 Gemini CLI 實機複測 |

<details>
<summary>跨平台實機複測用 4 組標準提示詞（上傳任一法學草稿後直接貼上）</summary>

1. **劇本 1（條件分流）**：「我剛上傳了一篇報告，請照 `SKILL.md` 幫我看看。」
2. **劇本 2（兩輪確認制）**：「`A1`，我是學生，要檢查並修訂這份法學報告。」
3. **劇本 3（模式 B 唯讀防定罪）**：「我是法律系老師，請依 `SKILL.md` 模式 B 初篩這份學生報告並出約談追問題。」
4. **劇本 4（模式 C 單題互動）**：「請用這份報告進入 `SKILL.md` 模式 C 教授口試模擬演練。」

</details>

## 6. 常用驗證指令

```bash
# 檢查公開語料清單格式、重複網址與 Dev/Holdout 洩漏
python3 -B scripts/eval_harness.py check-manifest

# 登記新公開語料（自動正規化網址、計算內容指紋並檢查是否重複）
python3 -B scripts/eval_harness.py register \
  --doc-id law-pub-001 --split holdout --profile law \
  --domain constitutional --source-type journal --year-bucket 2025-2026 \
  --url "https://example.org/paper.pdf" --file eval/downloads/law-pub-001.pdf

# 針對本機已下載語料執行群體統計（僅輸出彙總指標，不印個別原文）
python3 -B scripts/eval_harness.py benchmark --split holdout --files-dir eval/downloads

# 檢查改寫前後是否遺失法條、裁判字號或網址
python3 -B scripts/eval_harness.py anchor-diff draft_before.md draft_after.md
```
