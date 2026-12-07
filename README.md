# tw-academic-report-gate

台灣法律與社會科學報告、口頭簡報的 **AI 自檢與口試演練 Skill**。交稿前先讓 AI 自動檢查（先列修改清單，你同意才改，不會自己亂改原文），上台前也能扮演教授一問一答抽考演練。支援 ChatGPT、Claude、Gemini 與 Antigravity。

## 快速使用（AI 聊天視窗）

1. 點本頁右上角綠色 **`Code`** → **`Download ZIP`** 下載。
2. 打開 AI 聊天視窗（ChatGPT / Claude / Gemini），上傳 `.zip` 與你的報告或簡報（`.docx`、`.md`、`.pptx`）。
   - *註：若介面不支援上傳 `.zip`（例如部分 Gemini 介面），請先解壓，改傳裡面的 `SKILL.md`、`scripts/verify_report.py` 與你的檔案。*
3. 看你要檢查還是練口試，挑一段貼上送出：

### 用法 A｜檢查報告或簡報
```text
先解壓並讀取這個壓縮檔裡的 SKILL.md，照裡面的步驟執行 scripts/verify_report.py 檢查我上傳的檔案。
- 如果我上傳的是報告，我能親自核對原文的外語只有：中文、英文（若會德文或日文請自行修改）。
- 如果我上傳的是簡報，我的報告時間上限是 20 分鐘（請依實際時間修改）。
請先列出所有被擋下來的問題與修改建議清單，等我確認過再動手改寫，不要擅自改掉我的法條、判決字號或原意。
```

### 用法 B｜模擬教授口試演練（一問一答）
```text
先解壓並讀取這個壓縮檔裡的 SKILL.md，進入「口試模擬模式」。先用 scripts/verify_report.py drill 抽出我上傳的報告或簡報考點，扮演指導教授一次問我一題，等我回答後再追問並給講評，5 題結束後幫我整理上台急救卡。
```

---

### 如果你用的是 AI Agent（Antigravity / Claude Code / Codex / Gemini CLI / Cursor）
不用手動下載，直接貼這句給你的 Agent 幫你裝就好：

```text
幫我從 GitHub 安裝這個 Skill：https://github.com/zakk0610/tw-academic-report-gate
```

### 想長期裝在網頁版 AI（免每次重傳）
- **Claude 網頁版**：`Customize > Skills` 上傳 `.zip`（需開啟 Code Execution）。
- **ChatGPT 網頁版**：`Plugins > Plugin Directory > Skills` 上傳 `.zip`（依方案開放）。
- **Gemini 網頁版**：在 Skills 建立新技能，貼入 `SKILL.md` 內容並附加 `scripts/verify_report.py` 與 `references/` 檔案（不支援直接上傳 `.zip`）。
- **不能執行 Python 的純文字對話**：複製 [`SKILL.md`](SKILL.md) 貼在對話開頭，再貼上報告請 AI 逐段檢查或模擬口試提問。

---

## 回饋與問題回報

遇到誤判、想補充規則，或不同科系有需要調整的地方，歡迎聯絡作者：
- **Email**：`zakk0610@gmail.com`（直接寄信附上問題說明或匿名例句即可）
- **GitHub Issues**：[開啟新 Issue](https://github.com/zakk0610/tw-academic-report-gate/issues)

---

<details>
<summary>開發者參考（手動指令、選配法源工具與檔案結構）</summary>

本專案遵循 [Agent Skills (`agentskills.io`)](https://agentskills.io/) 標準，腳本僅使用 Python 3.9+ 標準函式庫（免 `pip install`）。

```bash
# 跨平台 Skills CLI 安裝
npx skills add zakk0610/tw-academic-report-gate

# 本機執行檢查、抽出試題考點與文件自檢
python3 scripts/verify_report.py doctor
python3 scripts/verify_report.py paper 報告.docx --readable-langs zh,en
python3 scripts/verify_report.py slides 簡報.pptx --minutes 20 --paper 報告.docx
python3 scripts/verify_report.py drill 報告.docx --slides 簡報.pptx --minutes 20
python3 -B scripts/lint_docs.py
python3 -B scripts/test_verify_report.py
```

- 選配台灣法源檢索 MCP（零強制相依）：[lawchat-oss/mcp-taiwan-legal-db](https://github.com/lawchat-oss/mcp-taiwan-legal-db)（MIT）
- 檔案結構：`SKILL.md`、`scripts/verify_report.py`、`scripts/lint_docs.py`、`scripts/test_verify_report.py`、`references/rewrite-patterns.md`、`references/presentation-protocol.md`、`references/adversarial-audit.md`、`references/oral-defense-drill.md`

</details>

---

## 免責聲明與授權

- 腳本通過僅代表通過文字與格式檢查，**不代表**法理正確、引註為真或免除學術倫理責任；法條、判決、外文與數據仍須作者親自核對。
- 本專案採 [MIT License](LICENSE) 開源；將規則編碼為驗證腳本的設計理念受 [pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT）啟發，所有規則與程式碼均獨立撰寫。
