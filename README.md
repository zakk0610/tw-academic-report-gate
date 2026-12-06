# tw-academic-report-gate

給台灣法律／社會科學期末報告與口頭簡報用的 **AI 自檢 Skill**。交稿或上台前交給你的 AI 跑一遍，自動抓出最容易被老師一眼看穿的 AI 破綻（句首結論先行、段末免責套話、章節標題冒號、堆判決沒分析、結論亂寫研究限制、不懂外文硬做比較法、把全文塞進 PPT 講不完）。

> 這裡不是「把 AI 文章洗白躲偵測」的工具，而是交作業前的自我健檢器——把偷懶沒分析、沒核對原文、簡報會超時的地方先退件給你補齊。學生可以自檢，老師也可以拿來當批改初篩工具。

---

## 最快上手：只會用 ChatGPT / Claude / Gemini 聊天視窗怎麼用？

完全不需要懂程式，跟著下面 3 步就好：

1. **下載這包檔案**：點本頁右上角綠色的 **`Code`** → **`Download ZIP`**，把壓縮檔存到電腦（不用解壓縮也可以）。
2. **上傳給你的 AI**：打開 ChatGPT、Claude 或其他支援讀檔／跑 Python 的 AI 聊天視窗，**把剛下載的 `.zip` 檔，連同你的報告（`.docx` 或 `.md`）或簡報（`.pptx`）一起上傳**。
3. **複製貼上這段話送出**：

```text
請先解壓並讀取這個壓縮檔裡的 SKILL.md，照裡面的步驟執行 scripts/verify_report.py 檢查我上傳的檔案。
- 如果我上傳的是報告，我能親自核對原文的外語只有：中文、英文（若會德文或日文請自行修改）。
- 如果我上傳的是簡報，我的報告時間上限是 20 分鐘（請依實際時間修改）。
請先列出所有被擋下來的問題與修改建議清單，等我確認過再動手改寫，不要擅自改掉我的法條、判決字號或原意。
```

### 如果想「裝一次以後每次都能直接叫出來」（選用）
- **Claude 網頁版**：左側選單 `Customize > Skills` → 直接上傳剛下載的 `.zip`（需開啟 Code Execution）。
- **ChatGPT 網頁版**：側邊欄 `Plugins > Plugin Directory > Skills` → 上傳 `.zip`（依帳號方案開放）。
- **沒辦法上傳 ZIP 的純文字聊天視窗**：點開本頁的 [`SKILL.md`](SKILL.md)，按右上角複製全文貼到對話開頭，接著把你的報告貼在下面，請它依清單逐段抓問題即可（完整機械檢查仍建議使用可執行 Python 的對話模式）。

---

## 這個 Skill 會幫你抓哪 8 種地雷？

| 規則碼 | 常見地雷 | 具體在抓什麼 |
| :--- | :--- | :--- |
| `R1` | 句首直接下結論 | 英文開門見山寫法，中文本文第一句直接丟斷言，缺脈絡與理由 |
| `R2` | 段末免責條款 | 正面講完突然補一句「不過，單一判決尚不足以代表整體趨勢」類空洞免責句 |
| `R3` | 用語籠統蒙混 | 只寫「兩國背景不同」「各有優缺點」，同段卻沒交代具體要件或制度差異 |
| `R4` | 堆判決沒自己分析 | 單段塞 3 件以上判決／座談會卻沒評析；只列肯定說／否定說不表態；全文沒作者立場 |
| `R5` | 簡報直倒與超時 | 單頁字太多（>160 字）、直接複製報告長句、法制史／背景超過 35%、缺結論頁、講稿超時 |
| `R6` | 結論重提研究限制 | 研究限制沒在緒論處理完，反而跑進結論章節 |
| `R7` | 外文沒核對與離題比較法 | 分析你看不懂原文的外國法；非常規比較法沒交代選樣理由；長篇談外法卻零原文錨點 |
| `R8` | AI 標題與用語破綻 | **章節標題出現冒號（`R8D`，必擋）**、報告寫成 `- **標籤：**` 條列體、大陸法學用語、未區分罰金／罰鍰／違約金或誤寫「民事起訴書」 |

**雙重防呆設計**：
- **不會擅自洗稿**：AI 第一輪只能列清單給你確認，避免你沒看過就直接覆寫原檔。
- **不亂改法律精確字眼**：改寫時鎖死法條條號、判決字號、數據、引文與要件限定語。
- **腳本過關後還有 5 題教授盲審**：見 [`references/adversarial-audit.md`](references/adversarial-audit.md)，幫你提前演練口試最常被追問的實質問題。

---

## 回饋與問題回報

這套規則需要靠大家實際寫報告的經驗持續調校。如果你遇到以下情況，非常歡迎直接聯絡作者：
- 正常的寫法被腳本**誤判**（false positive）
- 老師又點名了新的 AI 破綻、想加進檢查規則
- 不同科系（公法、民商、刑法、政治、社會、經濟等）有需要微調的地方

**聯絡方式**：
- **Email**：`zakk0610@gmail.com`（直接寄信附上問題描述或匿名範例段落即可，不用懂 GitHub 也能回報）
- **GitHub Issues**：若你有 GitHub 帳號，也可以直接在本倉庫的 [Issues](https://github.com/zakk0610/tw-academic-report-gate/issues) 留言

---

## 給進階使用者／開發者（AI Agent CLI 與本機執行）

本專案遵循開放標準 [Agent Skills (`agentskills.io`)](https://agentskills.io/)，腳本僅使用 Python 3.9+ 標準函式庫（免 `pip install`）。

### 一行安裝至 AI Coding Agent
```bash
# 支援 Claude Code / Codex / Antigravity / Cursor 等
npx skills add zakk0610/tw-academic-report-gate
```
- **Antigravity / Codex CLI**：手動放入 `.agents/skills/tw-academic-report-gate/`
- **Claude Code**：手動放入 `.claude/skills/tw-academic-report-gate/`

### 本機終端機直接跑驗證腳本
```bash
# 環境檢查
python3 scripts/verify_report.py doctor

# 檢查報告（支援 .docx / .md / .txt；若能核對德文原文請加 de）
python3 scripts/verify_report.py paper 期末報告.docx --readable-langs zh,en

# 檢查簡報與 20 分鐘時間配比（可附 --paper 交叉比對有無抄回報告長句）
python3 scripts/verify_report.py slides 口頭簡報.pptx --minutes 20 --paper 期末報告.docx

# 跑內建 10 項行為測試
python3 -B scripts/test_verify_report.py
```

### 選配上游台灣法源工具（零強制相依）
本工具專注於寫作結構與簡報檢查，不負責即時查詢法條與判決。撰稿前若需查證條文現行效力或判決是否遭上級審廢棄，可另搭配開源 MCP 工具如 [lawchat-oss/mcp-taiwan-legal-db](https://github.com/lawchat-oss/mcp-taiwan-legal-db)（MIT）。

---

## 檔案結構

```text
tw-academic-report-gate/
├── SKILL.md                           # AI Agent 讀取的主流程與強制底線
├── README.md                          # 使用手冊（AI 聊天室與本機皆適用）
├── LICENSE                            # MIT License
├── scripts/
│   ├── verify_report.py               # 零依賴 Python 驗證腳本（支援 .docx/.pptx/.md/.txt）
│   └── test_verify_report.py          # 端對端行為測試套件
└── references/
    ├── rewrite-patterns.md            # R1–R4、R6–R8 改寫前後對照
    ├── presentation-protocol.md       # 人工節錄三步驟與 20 分鐘配時表
    └── adversarial-audit.md           # 腳本 PASS 後的 5 題教授盲審清單
```

---

## 免責聲明與授權

- 腳本回傳 `PASS` 僅代表通過靜態結構與表達檢查，**不代表**法理正確、引註真實或免除學術倫理責任；所有法條、判決、外文與數據仍須作者親自核對。
- 本專案採 [MIT License](LICENSE) 開源；腳本閘門設計理念受 [pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT）啟發，所有規則與程式碼均獨立撰寫。
