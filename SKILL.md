---
name: tw-academic-report-gate
description: 台灣法律／社會科學報告與口頭簡報的雙模式品質閘門與口試演練 Skill（跨 Antigravity、Claude、ChatGPT/Codex、Gemini 通用）。模式一以零依賴 Python 腳本 scripts/verify_report.py 機械檢查報告（.md/.txt/.docx）與簡報（.pptx/.md），並強制兩輪人工確認與法理錨點凍結；模式二以 drill 子命令抽出稿件實際考點，扮演指導教授進行一問一答口試模擬與上台急救卡整理。
---
# 台灣法律／社科報告自檢與口試演練（TW Academic Report Gate）

> 凡可機械檢查的結構與表達破綻，一律交由 `scripts/verify_report.py` 強制攔截（有 `BLOCK` 即回傳 exit code `1`）；本檔提供雙模式路由、人工確認護欄與教授口試互動規則。

## 雙模式路由（依使用者意圖進入對應模式）

- **模式一｜報告與簡報檢查（預設）**：檢查、修訂報告（`.md`/`.txt`/`.docx`）或簡報（`.pptx`/`.md`）→ 執行下方「模式一」流程。
- **模式二｜教授口試模擬演練**：使用者說「模擬口試」「出題考我」「練習回答教授提問」「簡報演練」→ 立即跳至下方「模式二」並讀取 `references/oral-defense-drill.md`。

---

## 非談判底線

1. **先跑腳本、過關才交付**：模式一交付任何報告或簡報前，**必須**執行 `scripts/verify_report.py`。仍有任一 `BLOCK`（exit code `1`）不得宣稱完成。
2. **兩輪確認制（避免未經審閱覆寫原檔）**：修訂既有稿件時，第一輪先跑腳本並僅輸出編號修訂清單（`位置｜規則碼｜原句｜問題｜建議改寫`），**禁止未經作者確認直接覆寫原檔**；待作者勾選拍板後，第二輪才套用選定修改並重跑驗證。（例外：作者明言「直接改寫」，或處於非互動 CI 模式。）
3. **凍結法理與事實錨點**：改寫嚴禁更動法條條項、判決字號、日期、數據、引文原文與具規範意義之構成要件限定語（如「原則／例外／但書／舉證責任」）。**語句自然度與法理精確度衝突時，一律以法理精確度優先。**
4. **禁止整份報告直倒生成簡報**：製作簡報前須由作者人工節錄骨架再排版，並以 `--paper` 比對禁止貼回原文長句；背景／法制史／立法沿革壓縮於總頁數與時間之 ≤ 25%。
5. **翻譯與比較法可核對原則**：AI 翻譯僅限於「作者讀得懂原文並可回頭核對」的語言（透過 `--readable-langs` 宣告）。未宣告語言之外國法禁止以 AI 直翻一手文獻充數。

---

## 模式一｜報告與簡報檢查流程

### Step 0｜環境健檢（首次或異常時執行）
```bash
python3 scripts/verify_report.py doctor
```

### Step 1｜報告驗證（`.md` / `.txt` / `.docx`）
```bash
python3 scripts/verify_report.py paper <報告路徑> --readable-langs zh,en
```
- 具備德文／日文等原文查核能力時，傳入 `--readable-langs zh,en,de`（或 `ja`/`fr`/`ko`）。
- 需機器讀取加 `--json`；需將 `WARN` 一併擋下加 `--strict`；特定課程豁免個別規則加 `--ignore R8A`。
- 依「兩輪確認制」修正所有 `BLOCK`，**重跑直到 `Status : PASS`（exit code `0`）**。

### Step 2｜簡報與時間配比驗證（`.pptx` / `.md` / `.txt`）
```bash
python3 scripts/verify_report.py slides <簡報路徑> --minutes 20 --paper <報告路徑>
```
- 依實際分配時間調整 `--minutes`（如 `15`、`20`、`30`），修正所有 `BLOCK` 後**重跑直到 `Status : PASS`**。

### Step 3｜實質自我盲審或進入模式二演練
腳本全部 `PASS` 後，可依 `references/adversarial-audit.md` 自我檢核，或主動詢問使用者是否進入「模式二｜教授口試模擬演練」。

---

## 模式二｜教授口試模擬演練（互動一問一答）

1. 先執行腳本從稿件抽出真實考點（判決字號、對立學說、比較法國家、簡報最密頁與背景頁）：
   ```bash
   python3 scripts/verify_report.py drill <報告路徑> --slides <簡報路徑> --minutes 20
   ```
   （僅有報告或僅有簡報時傳單檔即可。）
2. 讀取 `references/oral-defense-drill.md` 並嚴格執行：**一次只問 1 題**（共 5 題）→ 等使用者作答 → 針對弱點**追問 1 輪** → 給出 4 行直白講評與 60 秒答題骨架 → 5 題結束後產出「上台急救卡」。

---

## 規則總覽與按需參考文件

| 規則碼 | 攔截對象 | 層級 | 處置方向 |
| :--- | :--- | :---: | :--- |
| `R1A/R1B` | 句首直接下結論（英文開門見山） | BLOCK / WARN | 改為中文「爭點／脈絡 → 推論理由 → 歸結判斷」 |
| `R2A/R2B` | 段末制式保留／免責條款 | BLOCK / WARN | 刪除泛泛免責句；真有限界須明寫要件與理由 |
| `R3A/R3B` | 用語籠統、未交代具體差異 | BLOCK / WARN | 明確列出保護法益、構成要件、主管機關或救濟門檻對照 |
| `R4A/R4B/R4C` | 裁判／學說堆積、缺自行分析 | BLOCK / WARN | 禁單段並列 ≥3 判決座談會而不評析；禁只列甲乙說不表態 |
| `R5A–R5F` | AI 簡報直倒與超時配比 | BLOCK / WARN | 查單頁字密、原文複製、背景／沿革 >35%、缺架構／結論、講稿超時 |
| `R6A/R6B` | 結論出現研究限制 | BLOCK / WARN | 研究限制一律放「緒論／研究範圍與限制」，結論嚴禁重提 |
| `R7A/R7B/R7C` | 無法查核的外文翻譯與離題比較法 | BLOCK / WARN | 核對 `--readable-langs`、比較法選樣正當性與原文錨點 |
| `R8A–R8D` | 陸詞、術語誤用、條列正文與章節標題冒號 | WARN / BLOCK | 校準台灣法學用語、禁簡報條列體、禁章節標題使用冒號（`R8D`） |

### 按需載入參考檔
- 改寫報告文句與段落結構 → `references/rewrite-patterns.md`
- 設計或重整 20 分鐘口頭簡報 → `references/presentation-protocol.md`
- 交稿前靜態 5 題盲審清單 → `references/adversarial-audit.md`
- 教授一問一答口試模擬演練 → `references/oral-defense-drill.md`

### 選配上游法源工具（零強制相依）
- 若環境已掛載台灣法律資料庫 MCP（如 `mcp-taiwan-legal-db`），撰稿前應先查證條文現行效力與判決歷審狀態。
- 撰寫**學術報告正文**時，避免混用律師意見書／實務備忘錄常見的「結論先行」寫作模板，以免與 `R1` 衝突。

---

## 腳本自測（修改規則後必跑）
```bash
python3 -B scripts/test_verify_report.py
```
