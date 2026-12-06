# tw-academic-report-gate

給台灣法律與社會科學期末報告、口頭簡報用的**確定性品質檢核閘門（Academic Report & Slide Linter）**。

這不是「把 AI 文章洗白躲偵測」的工具，而是一支交稿與上台前的強制自檢器——把常見的 AI 報告偷懶模式（英文結論先行、段末空泛免責、籠統比較法、堆判決不評析、結論補寫研究限制、不懂外文硬翻比較法、全文倒進 PPT 且 20 分鐘講 15 分鐘法制史）寫成零依賴的 Python 驗證腳本。只要沒過關就直接回傳 `FAIL`（exit code `1`），強迫作者回頭補齊實質論證、核對原文與控管時間。

同時適用兩種對象：
- **學生／研究者**：寫完報告（`.docx` / `.md` / `.txt`）或簡報（`.pptx` / `.md`）後跑一遍，提早攔截低級結構錯誤與超時風險。
- **授課教師／助教**：可作為課程交稿前自檢清單，或在批改前快速掃描常見形式與結構缺陷。

---

## 特色與設計取捨

- **零外部套件依賴**：`scripts/verify_report.py` 僅使用 Python 3.9+ 標準函式庫，透過 `zipfile` + `xml.etree.ElementTree` 直接讀取 `.docx` 與 `.pptx`，不用 `pip install`，離線沙盒與本機皆可跑。
- **跨平台 Agent Skill 開放標準（`agentskills.io`）**：同一份資料夾不需改寫，可直接用於 Antigravity、Claude Code / Claude.ai、Codex CLI / ChatGPT。
- **兩輪人工確認＋凍結法理錨點**：搭配 AI 代理修稿時，強制先列編號清單給作者逐條確認，不允許未授權直接覆寫原檔，也不允許為了語句流暢改動法條條號、判決字號、數據或要件限定語。
- **機械檢查＋教授盲審分離**：可量化與可規則化的破綻全部交給腳本；腳本無法驗證的法理深度、一手外文真確性與脫稿演練，另外收在 `references/adversarial-audit.md`。

---

## 檢查項目一覽（8 類規則）

| 規則碼 | 檢查項目 | 層級 | 實務上抓什麼 |
| :--- | :--- | :---: | :--- |
| `R1A / R1B` | 句首直接下結論 | BLOCK / WARN | 中文本文開頭直接丟出短句結論（英文 Topic Sentence 腔），而非先交代爭點與脈絡再推論 |
| `R2A / R2B` | 段末制式免責保留 | BLOCK / WARN | 正面論述完硬補「不過，單一判決尚不足以代表整體趨勢」類空洞免責句；若已明寫具體條文／事實射程則放行 |
| `R3A / R3B` | 用語籠統無對照 | BLOCK / WARN | 用「兩國立法背景不同」「各有優缺點」蒙混，同段卻沒寫出具體構成要件、主管機關或門檻差異 |
| `R4A / R4B / R4C` | 裁判與學說堆積 | BLOCK / WARN | 單段塞進 ≥3 件判決／座談會卻沒有評析；只列肯定說／否定說不表態；或本文完全沒有作者自行分析段 |
| `R5A–R5F` | 簡報直倒與時間配比 | BLOCK / WARN | 單頁字密（>160 字）、直接複製報告原文長句（`--paper` 比對）、背景／法制史佔實質頁 >35%、缺核心分析或結論頁、講稿字數超過 `--minutes` 預算 |
| `R6A / R6B` | 結論重提研究限制 | BLOCK / WARN | 研究限制沒在緒論處理完，反而跑進結論章節 |
| `R7A / R7B / R7C` | 外文可核對與比較法選樣 | BLOCK / WARN | 分析作者未宣告可閱讀語言（`--readable-langs`）的外國法；非常規比較法樣本缺選樣理由；長篇討論外法卻零原文錨點（緒論「未納入某國法」之排除宣告不誤報） |
| `R8A–R8D` | 台灣用語、條列正文與章節冒號標題 | WARN / BLOCK | 大陸法學用語、未區分「罰金／罰鍰／違約金」或誤用「民事起訴書」、報告寫成 `- **標籤：**` 條列大綱，以及章節標題出現冒號（`R8D`，BLOCK） |

---

## 快速使用（不靠 AI 也能本機直接跑）

### 1. 環境檢查
```bash
python3 scripts/verify_report.py doctor
```

### 2. 檢查期末報告（`.docx` / `.md` / `.txt`）
```bash
# 預設作者可直接核對中文、英文一手文獻
python3 scripts/verify_report.py paper 期末報告.docx --readable-langs zh,en

# 若作者讀得懂德文並已回頭核對原文
python3 scripts/verify_report.py paper 期末報告.docx --readable-langs zh,en,de

# 需要 JSON 輸出或連 WARN 一併擋下
python3 scripts/verify_report.py paper 期末報告.docx --json --strict
```

### 3. 檢查口頭簡報與時間控制（`.pptx` / `.md` / `.txt`）
```bash
# 以 20 分鐘為上限，同時比對是否把報告原文直接複製進簡報
python3 scripts/verify_report.py slides 口頭簡報.pptx --minutes 20 --paper 期末報告.docx
```

### 4. 跑內建測試套件（確認規則正常運作）
```bash
python3 -B scripts/test_verify_report.py
```

---

## 安裝至各平台 AI Agent

本專案遵循開放標準 [Agent Skills (`agentskills.io`)](https://agentskills.io/)，可直接用一行指令安裝：

```bash
# 跨平台 Skills CLI（支援 Claude Code / Codex / Antigravity / Cursor 等）
npx skills add zakk0610/tw-academic-report-gate
```

或手動安裝：
- **Antigravity / Codex CLI**：將本倉庫 clone 或放入專案的 `.agents/skills/tw-academic-report-gate/`（或全域 skills 目錄）。
- **Claude Code**：將本倉庫放入 `.claude/skills/tw-academic-report-gate/`（若同時使用多個 Agent，可保留單一份在 `.agents/skills/` 並建立符號連結至 `.claude/skills/`）。
- **Claude.ai / ChatGPT 網頁版**：下載本倉庫 `.zip`，分別於 Claude 的 `Customize > Skills`（需啟用 Code Execution）或 ChatGPT 的 `Plugins > Plugin Directory > Skills` 上傳。
- **無程式執行環境的純聊天介面**：貼上 `SKILL.md` 作為系統指引，並在本機終端執行 `verify_report.py`，將輸出的 `BLOCK` 清單貼回對話讓模型逐條修正。

---

## 選配上游工具（獨立專案，零強制相依）

本工具專注於**學術論述結構與口頭簡報驗證**，不負責即時檢索台灣法規與司法院裁判。若撰稿前需要查證法條現行效力、歷審判決是否遭廢棄或立法理由，可另行搭配社群開源的台灣法律資料工具，例如：
- [lawchat-oss/mcp-taiwan-legal-db](https://github.com/lawchat-oss/mcp-taiwan-legal-db)（MIT，台灣法規、司法院裁判、憲法法庭與行政函釋 MCP Server）

---

## 檔案結構

```text
tw-academic-report-gate/
├── SKILL.md                           # 跨平台 Agent Skill 進入點與強制流程
├── README.md                          # 專案說明與本機／多平台使用手冊
├── LICENSE                            # MIT License
├── scripts/
│   ├── verify_report.py               # 零依賴 Python 3 驗證 CLI（支援 .md/.txt/.docx/.pptx）
│   └── test_verify_report.py          # 端對端行為測試套件（動態建立 .docx/.pptx 實測）
└── references/
    ├── rewrite-patterns.md            # R1–R4、R6–R8 台灣法學／社科改寫前後對照
    ├── presentation-protocol.md       # 人工節錄三步驟與 20 分鐘配時表
    └── adversarial-audit.md           # 腳本 PASS 後的 5 題教授盲審清單
```

---

## 使用邊界與免責聲明

- 本工具為靜態規則檢查與寫作流程輔助工具；腳本回傳 `PASS` **不代表**文章法理正確、引註真實存在、或通過任何學術倫理審查。
- 所有法條效力、裁判字號、外文翻譯與實證數據，仍須由作者親自核對原始文獻並自負文責。
- 本專案採 [MIT License](LICENSE) 釋出；腳本設計理念受 [pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT）「將重複規則編碼為確定性驗證工具」的工程思維啟發，所有規則與程式碼均獨立撰寫。
