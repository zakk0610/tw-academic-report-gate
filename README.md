# 台灣法律與社科報告檢查與口試演練（tw-academic-report-gate）

台灣法律與社會科學報告、口頭簡報的 **AI 檢查、書目查核與口試演練工具**。支援「法學」與「社會科學」兩套檢查標準避免跨領域誤判；沒指定用途時，AI 會先用兩題快選確認你要做學生檢查與修訂、教師初篩，還是口試演練（修訂稿件前會先列清單，等你確認才會修改）。除了可直接開[線上網頁版](https://zakk0610.github.io/tw-academic-report-gate/)檢查報告，也支援 ChatGPT、Claude、Gemini 等主流 AI 聊天室。

> **設計理念：不猜「像不像 AI」，只檢查「經不經得起查證與追問」。**
>
> 用 AI 輔助寫作本身不是問題，真正傷害成績與名聲的是署名交出未經查證的內容（錯誤法條、不存在的判決或文獻）、口試答不出自己寫的論點，或違反課程的 AI 揭露規定。
>
> 實測 100 篇學生報告發現，84% 單憑文體無法分辨人機（見[實證研究](docs/student-law-100-ai-study.md)），所以本工具把重點放在**查證清單（citations）**與**口試演練（drill）**，不輸出 AI 機率百分比。

## 線上網頁版（免安裝）

直接開啟 **[法律／社科報告檢查網頁版](https://zakk0610.github.io/tw-academic-report-gate/)** 就能使用：

- **報告檢查與查證清單**：貼上文字、選擇 `.docx`／`.pdf`／`.md`／`.txt`，或按「載入範例報告試跑」，直接在瀏覽器裡完成報告檢查（含台灣常用法典條號與釋字／憲判字邊界查核）與書目法源清單（每筆附司法院、全國法規資料庫或 Google Scholar 查證連結），**內容不會上傳**。
- **簡報與口試練習**：上傳 `.pptx`／`.pdf`／Markdown 簡報檢查配時與直抄原文，抽出 Q1–Q5 真實考點卡、一鍵複製口試模擬 Prompt（免 API Key），並內建五段上台計時器。
- 若需要 AI 直接協助修訂段落或教師全班批次初篩，請改用下方的 AI 聊天室版本。

## 快速使用（AI 聊天視窗）

1. 點本頁右上角綠色 **`Code`** → **`Download ZIP`** 下載。
2. 打開 ChatGPT、Claude 或 Gemini，上傳 `.zip` 與你的報告或簡報（支援 Word `.docx`、簡報 `.pptx`、`.pdf` 報告與簡報，以及 `.md`／`.txt`）。
   - *註：若介面不能直接傳 `.zip`（如部分 Gemini 介面），請先解壓縮，改傳 [`SKILL.md`](SKILL.md)、[`scripts/verify_report.py`](scripts/verify_report.py)、`references/` 資料夾內的檔案，以及你的報告或簡報。*
3. 看你的需求挑一段貼上送出（若只想直接上傳檔案，也可以只說「請照 SKILL.md 開始」，AI 會先問一次模式與領域）：
   - *若會德文／日文、改走社科標準，或報告時間不是 20 分鐘，貼上後改掉【】內的字即可。*

### 用法 A｜學生檢查報告或簡報（含待查書目清單）
```text
請讀取 SKILL.md（若我上傳的是壓縮檔請先解壓縮），照裡面步驟執行 scripts/verify_report.py 檢查我上傳的檔案。
- 如果我上傳的是報告，領域是【法學／英美法 IRAC／社會科學】，我能親自核對原文的語言只有：【中文、英文】，並請順便產出待查證的法源與書目清單（citations）。
- 如果我上傳的是簡報，我的報告時間上限是【20】分鐘。
請先列出所有檢查出的問題與修改建議清單，等我確認後再改寫，不要擅自改掉我的法條、判決字號或原意。
```

### 用法 B｜教師／助教初篩與約談出題（唯讀，支援單份或全班 `.zip` 批次）
```text
請讀取 SKILL.md（若我上傳的是工具壓縮檔請先解壓縮），進入「模式 B｜教授／助教初篩與約談出題（唯讀）」，領域為【法學／社會科學】。請不要修改原檔，也不要輸出分數、排名或 AI 機率。
- 若我上傳單份報告：請先用 scripts/verify_report.py 列出需優先人工抽查的書目／法源、結構疑點與 3–5 題辦公室約談追問題。
- 若我上傳多份報告或全班作業 .zip：請直接執行 scripts/verify_report.py batch 產出唯讀彙總表（單檔解析失敗請列出原因並繼續掃描其餘檔案）。
```
- *註：本工具本身不連網；批次上傳學生作業至雲端 AI 前，請依貴校與課程規定留意學生個資與所用 AI 平台的資料設定。*

### 用法 C｜教授口試模擬演練（一問一答）
```text
請讀取 SKILL.md（若我上傳的是壓縮檔請先解壓縮），進入「模式 C｜教授口試模擬演練」。先用 scripts/verify_report.py drill 抽出我上傳稿件的考點，扮演指導教授一次問我一題，等我回答後追問一輪並講評，5 題結束後幫我整理上台急救卡。
```

- **免費版或無法執行腳本的純文字對話**：直接複製 [`SKILL.md`](SKILL.md) 貼在對話開頭，再貼上你的報告或簡報內容，請 AI 逐段檢查、整理待查書目或模擬教授口試演練。

---

## 進階安裝（免每次重傳）

### AI Agent（Antigravity / Claude Code / Codex / Gemini CLI / Cursor）
不用手動下載，直接貼給 Agent 安裝：

```text
幫我從 GitHub 安裝這個 Skill：https://github.com/zakk0610/tw-academic-report-gate
```

### 網頁版 AI 長期安裝
- **Claude 網頁版**：`Customize > Skills` 上傳 `.zip`（需先在設定開啟程式碼執行功能／Code Execution）。
- **ChatGPT 網頁版**：`Plugins > Plugin Directory > Skills` 上傳 `.zip`（依方案開放）。
- **Gemini 網頁版**：在 Skills 建立新技能，貼入 `SKILL.md` 內容並附加 `scripts/verify_report.py` 與 `references/` 檔案（不支援直接上傳 `.zip`）。

---

## 實證設計依據

- [100 篇台灣學生法學報告 AI 鑑識與可判斷性實證研究](docs/student-law-100-ai-study.md)：以 50 篇 ChatGPT 問世前純人類學生法學報告對照 50 篇 2025–2026 AI 時代報告（共 958,411 字、去識別化），實測哪些數位痕跡可客觀確證 AI 參與、為何 84% 報告單憑文體無法區分人機，以及本工具堅持「只做品質閘門與口試出題、不輸出 AI 機率百分比」的實證理由。
- [開發歷程報告](docs/development-report.md)：設計原則、版本演進、品質把關方法（文件文案檢查、規則與改動行覆蓋率、CI）與踩過的坑。

---

## 回饋與問題回報

遇到誤判、想補充規則，或不同科系有需要調整的地方，歡迎聯絡作者：
- **Email**：`zakk0610@gmail.com`（直接寄信附上問題說明或匿名例句即可）
- **GitHub 問題回報**：[線上填寫回報（GitHub Issues）](https://github.com/zakk0610/tw-academic-report-gate/issues)

---

<details>
<summary>開發者參考（手動指令、選配法源工具與檔案結構）</summary>

本專案遵循 [Agent Skills (`agentskills.io`)](https://agentskills.io/) 標準，腳本僅使用 Python 3.9+ 標準函式庫（免 `pip install`）。

```bash
# 跨平台 Skills CLI 安裝
npx skills add zakk0610/tw-academic-report-gate

# 本機執行檢查、法源書目清單、全班唯讀批次初篩、抽出口試考點與文件文案檢查
python3 scripts/verify_report.py doctor
python3 scripts/verify_report.py paper 報告.docx --profile law --readable-langs zh,en
python3 scripts/verify_report.py paper 報告.docx --profile social --readable-langs zh,en
python3 scripts/verify_report.py citations 報告.docx
python3 scripts/verify_report.py batch 全班作業.zip --profile law
python3 scripts/verify_report.py slides 簡報.pptx --minutes 20 --paper 報告.docx
python3 scripts/verify_report.py drill 報告.docx --slides 簡報.pptx --minutes 20
python3 -B scripts/lint_docs.py
python3 -B scripts/test_verify_report.py
python3 -B scripts/check_coverage.py
```

- 開發與測試規範（含防誤報測試與覆蓋閘門要求）：[CONTRIBUTING.md](CONTRIBUTING.md)
- 選配免費台灣法源查證 MCP（非必要、免 API Key）：[legaltechtw/taiwan-law-mcp](https://github.com/legaltechtw/taiwan-law-mcp)（遠端／Docker）、[lawchat-oss/mcp-taiwan-legal-db](https://github.com/lawchat-oss/mcp-taiwan-legal-db)（本機 MIT）
- 檔案結構：`SKILL.md`、`CONTRIBUTING.md`、`scripts/verify_report.py`、`scripts/lint_docs.py`、`scripts/test_verify_report.py`、`scripts/check_coverage.py`、`references/rewrite-patterns.md`、`references/presentation-protocol.md`、`references/adversarial-audit.md`、`references/oral-defense-drill.md`、`docs/student-law-100-ai-study.md`、`docs/development-report.md`

</details>

---

## 免責聲明與授權

- 通過檢查僅代表符合文字與格式規範，**不代表**法理正確、引註為真或免除學術倫理責任；法條、判決、外文與數據仍須作者親自核對。上傳前請先移除個人隱私或具保密義務的資料。
- 本專案採 [MIT License](LICENSE) 開源；用自動化腳本把關寫作規則的設計理念受 [pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT）啟發，所有規則與程式碼均獨立撰寫。
