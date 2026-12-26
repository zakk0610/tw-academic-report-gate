---
name: tw-academic-report-gate
description: 台灣法律／社會科學報告與口頭簡報的檢查、書目查核與口試演練 Skill（跨 Antigravity、Claude、ChatGPT/Codex、Gemini 通用）。支援法學（--profile law）與社科（--profile social）雙領域規則防誤報，未指定用途時先條件式詢問模式，以零依賴 Python 腳本 scripts/verify_report.py 執行報告檢查、簡報配時、法源書目核對清單（citations）、教授初篩（唯讀）與一問一答模擬口試（drill）。
---
# 台灣法律／社科報告與簡報檢查、口試演練（TW Academic Report Gate）

> 凡可由規則自動檢查的結構與表達破綻，一律交由 [scripts/verify_report.py](scripts/verify_report.py) 強制攔截（有 `BLOCK` 即回傳 exit code `1`）；本檔定義啟動前分流、三種任務模式、兩輪確認制與教授口試互動規則。

## 啟動前分流（條件式自動詢問）

- **已明確指定時直接執行**：若使用者已說明任務（檢查修訂／教授初篩／模擬口試）與領域（法學／社科／簡報），直接執行對應腳本，不重複發問。
- **僅上傳檔案或指令籠統時，跑腳本前只問一次**（回覆代碼如 `A2` 即可）：
  1. **這次要做什麼？**
     - `A` 學生檢查與修訂（預設，先列問題清單，確認後再改）
     - `B` 教授／助教初篩與約談出題（唯讀，只列風險點、待查書目與追問題，**絕不修改原檔，也不得僅憑規則標記直接指控抄襲或代寫**）
     - `C` 教授口試模擬演練（一問一答 5 題＋上台急救卡）
  2. **稿件領域與格式是哪一種？**（決定規則寬嚴，避免跨領域誤報）
     - `1` 法學報告／判決評析（`--profile law`：嚴抓段首下結論、結論禁研究限制、裁判堆積與法學精確用詞）
     - `1b` 英美法／實務意見書／IRAC 風格（`--profile law --ignore R1`：允許段首結論先行，保留法條、裁判、比較法與書目查核）
     - `2` 社會科學／實證研究／研究計畫（`--profile social`：允許結論交代研究限制、放寬段首主題句、辨識實證分析語彙）
     - `3` 口頭簡報／Seminar 導讀（附預計分鐘數，預設 `20` 分鐘）
- 若稿件偵測到外國法，再確認作者能直讀原文核對的語言（預設 `zh,en`）。

## 快速導覽（模式、指令與參考文件）

依任務直接跳至對應段落，**僅在觸及該階段時才讀取右側參考文件**（未用到則不載入）：

| 模式與觸發意圖 | 對應流程與核心指令 | 視需要載入之參考文件 |
| :--- | :--- | :--- |
| **模式 A｜學生報告與簡報檢查（預設）**<br>檢查／修訂報告（`.md`/`.txt`/`.docx`/`.pdf`）或簡報（`.pptx`/`.pdf`/`.md`/`.txt`） | 下方「模式 A」：`paper`（`--profile law\|social`）、`citations`、`slides` | 改寫段落 → [references/rewrite-patterns.md](references/rewrite-patterns.md)<br>重整簡報與配時 → [references/presentation-protocol.md](references/presentation-protocol.md)<br>交稿前教授盲審 → [references/adversarial-audit.md](references/adversarial-audit.md) |
| **模式 B｜教授／助教初篩與約談出題（唯讀）**<br>「我是老師／助教」「幫我初篩學生報告」「出約談追問題」 | 下方「模式 B」：單份 `paper`＋`citations`＋`drill`，全班 `batch` | 不需額外參考檔（唯讀輸出，禁改原檔） |
| **模式 C｜教授口試模擬演練**<br>「教授口試模擬演練」「口試模擬模式」「模擬口試」「口試演練」「出題考我」「練習回答教授提問」 | 下方「模式 C」：`drill` | **必讀** → [references/oral-defense-drill.md](references/oral-defense-drill.md) |

---

## 核心底線（不可違反）

1. **先跑腳本、過關才交付**：模式 A 交付任何報告或簡報前，**必須**執行 [scripts/verify_report.py](scripts/verify_report.py)。仍有任一 `BLOCK`（exit code `1`）不得宣稱完成。
2. **兩輪確認制**：修訂既有稿件時，第一輪先跑腳本並僅輸出編號修訂清單（`位置｜規則碼｜原句｜問題｜建議改寫`），**禁止未經作者確認直接覆寫原檔**；待作者勾選確認後，第二輪才套用選定修改並重跑驗證。（例外：作者明言「直接改寫」，或處於非互動 CI 模式。）
3. **凍結法理與事實錨點**：改寫嚴禁更動法條條項、判決字號、日期、數據、引文原文與具規範意義之構成要件限定語（如「原則／例外／但書／舉證責任」）。**語句自然度與法理精確度衝突時，一律以法理精確度優先。**
4. **禁止整份報告直接丟給 AI 做簡報**：製作簡報前須由作者人工節錄骨架再排版，並以 `--paper` 比對禁止貼回原文長句；背景／法制史／立法沿革壓縮於實質內容頁與時間的 ≤ 25%。
5. **翻譯與比較法可核對原則**：AI 翻譯僅限於「作者讀得懂原文並可回頭核對」的語言（透過 `--readable-langs` 宣告）。未宣告語言之外國法禁止以 AI 直翻一手文獻充數。
6. **教授初篩不得自動化定罪**：模式 B 的規則標記僅供人工複查與約談提問參考，**禁止**僅憑語言風格或規則命中即宣稱學生抄襲或 AI 代寫。

---

## 跨目錄與跨平台路徑容錯

- [scripts/verify_report.py](scripts/verify_report.py) 與 `references/*.md` 皆相對於**本 `SKILL.md` 所在目錄**。若目前工作目錄在使用者的論文資料夾，請改用 `<skill-dir>/scripts/verify_report.py`。
- 若使用者透過不支援資料夾結構的網頁版 AI 介面將檔案扁平上傳在同一目錄，直接執行 `python3 verify_report.py` 並讀取同層的參考檔名（如 `oral-defense-drill.md`）即可。

---

## 模式 A｜學生報告與簡報檢查流程

### 步驟 0｜環境健檢（首次或異常時執行）
```bash
python3 scripts/verify_report.py doctor
```

### 步驟 1｜報告驗證（`.md` / `.txt` / `.docx` / `.pdf`，支援 Word 樣式標題、同頁註與 Big5/UTF-8）
```bash
# 法學報告／判決評析（預設）
python3 scripts/verify_report.py paper <報告路徑> --profile law --readable-langs zh,en

# 英美法／實務意見書／IRAC 風格（允許段首結論先行）
python3 scripts/verify_report.py paper <報告路徑> --profile law --ignore R1 --readable-langs zh,en

# 社會科學／實證研究／研究計畫
python3 scripts/verify_report.py paper <報告路徑> --profile social --readable-langs zh,en
```
- 具備德文／日文等原文查核能力時，傳入 `--readable-langs zh,en,de`（或 `ja`/`fr`/`ko`）。
- **PDF 讀取失敗時不得放棄**：若腳本回報缺少 PDF 工具，先自行擷取 PDF 全文（保留標題與段落換行，刪除頁首頁尾與頁碼）存成同名 `.txt` 再執行；若回報為掃描影像檔，請使用者改傳 `.docx`。PDF 的註腳會混入內文，需精準檢查註腳時建議改傳 `.docx`。
- 需機器讀取加 `--json`；需將 `WARN` 一併擋下加 `--strict`；特定課程或文體豁免個別規則加 `--ignore`（如 `--ignore R1` 或 `--ignore R8A,R8D`）。
- 依「兩輪確認制」於第一輪列出清單時，**文末須簡短說明風格規則的忽略方式**：若課程或文體刻意採用不同風格（如 IRAC 結論先行、冒號標題），回覆指定忽略的規則碼（如「忽略 R1」或「忽略 R8D」），第二輪即以 `--ignore <規則碼>` 略過；修正其餘 `BLOCK` 後**重跑直到 `Status : PASS`（exit code `0`）**。

### 步驟 2｜待查證法源與書目清單（反 AI 幻覺核對）
```bash
python3 scripts/verify_report.py citations <報告路徑>
```
- 抽出全篇引用的裁判字號（含憲裁字與判例）、法條條文、參考文獻／學術註腳、學術 DOI、網址（含 DOCX／PDF 隱藏超連結與是否缺瀏覽日）與外國法制，供作者交稿前逐筆回原資料庫核對真偽與現行效力。

### 步驟 3｜簡報與時間配比驗證（`.pptx` / `.pdf` / `.md` / `.txt`）
```bash
python3 scripts/verify_report.py slides <簡報路徑> --minutes 20 --paper <報告路徑>
```
- 依實際分配時間調整 `--minutes`（須 ≥ 1，如 `15`、`20`、`30`）；PDF 簡報因不含備忘稿欄位會自動略過 `R5C`。修正所有 `BLOCK` 後**重跑直到 `Status : PASS`**。

### 步驟 4｜交稿前教授盲審或進入模式 C 演練
腳本全部 `PASS` 後，可依 [references/adversarial-audit.md](references/adversarial-audit.md) 完成交稿前教授盲審清單，或詢問使用者是否進入「模式 C｜教授口試模擬演練」。

---

## 模式 B｜教授／助教初篩與約談出題（唯讀）

1. **唯讀風險初篩**（依科系選擇 `law` 或 `social`，**不改寫原檔**）：
   - **單份報告**：
     ```bash
     python3 scripts/verify_report.py paper <學生報告路徑> --profile <law|social>
     python3 scripts/verify_report.py citations <學生報告路徑>
     python3 scripts/verify_report.py drill <學生報告路徑> --slides <選配簡報路徑> --minutes 20
     ```
   - **全班多檔／資料夾／`.zip` 批次初篩**（自動遞迴掃描 `.docx`/`.pdf`/`.md`/`.txt`，單檔解析失敗不中斷其餘檔案）：
     ```bash
     python3 scripts/verify_report.py batch <資料夾、全班作業.zip 或多個檔案...> --profile <law|social>
     ```
     （需機器讀取加 `--json`；可沿用 `--readable-langs`、`--ignore`。）
2. 整合輸出唯讀摘要給教師／口委（**絕不輸出分數、排名、AI 機率百分比或任何抄襲／代寫定罪標籤**）：
   - **需優先人工抽查的書目與法源**（年份異常、缺頁碼／瀏覽日、含 AI 來源參數連結、未見原文錨點之外國法）。
   - **論證與結構疑點**（單檔列 `BLOCK`/`WARN` 彙整，全班直接附 `batch` Markdown 彙總表，明確加註「僅供人工複查與約談提問參考，不得作為違規證據」）。
   - **3–5 題辦公室約談／口試追問題**（聚焦學生原始資料、代表裁判細節與反方立場延伸，兩句追問即可辨別掌握深度）。

---

## 模式 C｜教授口試模擬演練（互動一問一答）

1. 先執行腳本從稿件抽出真實口試考點（判決字號、對立學說、比較法國家、字數最多的投影片與背景頁）：
   ```bash
   python3 scripts/verify_report.py drill <報告路徑> --slides <簡報路徑> --minutes 20
   ```
   （僅有報告或僅有簡報時傳單檔即可，支援 `.docx`/`.pdf`/`.pptx`/`.md`/`.txt`。）
2. 讀取 [references/oral-defense-drill.md](references/oral-defense-drill.md) 並嚴格執行：**一次只問 1 題**（共 5 題）→ 等使用者作答 → 針對弱點**追問 1 輪** → 給出 3 行直白講評（含判定、最大破綻與 60 秒答題骨架）→ 5 題結束後產出「上台急救卡」。

---

## 規則總覽（`law` 與 `social` 差異）

| 規則碼 | 攔截對象 | `law` / `social` 層級 | 處置方向 |
| :--- | :--- | :---: | :--- |
| `R0` | 空檔、純圖片掃描檔或無法抽出正文段落 | BLOCK / BLOCK | 確認檔案含可選取正文；掃描檔須先完成文字辨識 |
| `R1A/R1B` | 段首直接下結論（英文開門見山） | BLOCK（無推論）或 WARN（已有推論） / WARN（僅無推論時） | 法學改為「爭點／脈絡 → 推論理由 → 歸結判斷」；英美法／IRAC 加 `--ignore R1`；社科確認主題句後有實證推論 |
| `R2A/R2B` | 段末制式保留／免責條款 | BLOCK / WARN | 刪除泛泛免責句；真有限界須明寫要件與理由 |
| `R3A/R3B` | 比較用語籠統、未交代具體差異 | BLOCK / WARN | 明確列出保護法益、構成要件、主管機關、指標或救濟門檻對照 |
| `R4A/R4B/R4C` | 裁判／學說堆積、缺自行分析 | BLOCK 或 WARN（同案歷審、註腳式引註與長篇幅實質評析降 WARN） | 禁單段無評析密集並列 ≥3 件去重後不同判決／座談會；禁並列學說卻逾兩段仍不表態；社科模式同步辨識實證分析語彙 |
| `R5A–R5F` | 簡報直抄原文、過密與超時配比 | BLOCK / WARN | 查單頁字密（比較表不誤算條列點）、抄回原文（豁免引號內條文／判決原文）、缺備忘稿、背景頁（>25% WARN／>35% BLOCK）、缺架構或結論、講稿超時、抽象標題 |
| `R6A/R6B` | 結論出現研究限制 | BLOCK（`law`） / 豁免（`social`） | 法學報告研究限制一律放「緒論／研究範圍與限制」；社科實證允許結論交代研究限制 |
| `R7A/R7B/R7C` | 無法查核的外文翻譯與離題比較法 | `R7A` 篇幅無原文錨點 BLOCK（順帶提及／已附原文錨點／轉引降 WARN）；`R7B` `law` BLOCK（豁免題目國別）／`social` WARN | 核對 `--readable-langs`、正文或註腳二手轉引標註、選樣正當性與原文錨點 |
| `R8A–R8E` | 大陸用語、術語誤用、AI 套語、條列正文與標題破綻 | `R8A/B/D/E` WARN（`R8D` 豁免案例／圖表／摘要）；`R8C` BLOCK | 校準台灣法律用語（豁免引號／書名號與「合同行為」；對岸脈絡加註供自行確認）、刪 AI 填充詞與套語、禁簡報條列體、提醒檢視章節標題冒號與主標題套板尾綴 |
| `R9A–R9E` | 異常書目年份、缺查證錨點、標題層級混用、AI 來源連結與台灣法源編號邊界 | `R9A/R9E` BLOCK / `R9B/C/D` WARN | 擋下異常出版年與超出台灣常用法典條號上限、釋字 1–813、憲判字 111 年起之不存在編號；補瀏覽日與頁碼；統一標題序號；連結含 `utm_source=chatgpt.com` 等參數時溫和提醒核對一手來源（不代表代寫） |

### 選配串接免費台灣法律 MCP（非必要）
- 離線檢查時，`scripts/verify_report.py` 已內建台灣常用法典條號上限、釋字第 1–813 號與憲判字民國 111 年起的邊界查核（`R9E`），無須連網即可攔截明顯虛構字號。
- 若使用支援 MCP 的 AI 環境（如 Claude Desktop、Claude Code、Cursor、Antigravity），可視需要掛載以下免費、免 API Key 的台灣法律 MCP，在執行 `citations` 後進一步核對條文現行文字與判決歷審狀態：
  - **`legaltechtw/taiwan-law-mcp`**（https://github.com/legaltechtw/taiwan-law-mcp）：免費遠端或 Docker MCP（免 API Key），可查全國法規、司法院裁判、憲法法庭釋憲與立法歷程。
  - **`lawchat-oss/mcp-taiwan-legal-db`**（https://github.com/lawchat-oss/mcp-taiwan-legal-db，MIT）：本機開源 Python MCP，唯讀連線司法院裁判書、全國法規資料庫、大法官釋字與憲判字。
- 掛載 MCP 後，查證結果須附上官方網址供作者最終確認；若環境未掛載或連線失敗，維持 `citations` 待查清單，禁止推測或擅自改動原稿法源字號。
- 撰寫**台灣／歐陸法學學術報告正文**時，避免無意識混用律師意見書／實務備忘錄的「結論先行」模板；若確採英美法、實務意見書或 IRAC 寫作，選分流 `1b`（`--ignore R1`）即可。
