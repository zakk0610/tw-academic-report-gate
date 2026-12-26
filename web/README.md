# 報告檢查網站（web/）

免安裝的網頁版，讓人貼上報告、選擇檔案或按「載入範例報告試跑」，就能在瀏覽器內執行 [verify_report.py](../scripts/verify_report.py) 的 `paper`、`citations`、`slides` 與 `drill` 檢查（每筆書目與法源附司法院、全國法規資料庫、憲法法庭或 Google Scholar 查證連結；簡報與口試練習分頁附簡報配時檢查、Q1–Q5 考點卡、一鍵複製口試 Prompt 與上台分段計時器），並收集規則誤報與漏抓回饋。

## 運作方式

- 檢查在使用者瀏覽器內用 [Pyodide](https://pyodide.org/) 執行，報告與簡報內容不會上傳，也不要求登入或填寫 API Key；「隱私與安裝」頁附資料去向兩欄對照與自行驗證原始碼步驟。
- 網站直接載入 repo 裡同一份 `scripts/verify_report.py`（部署時複製進去），規則改了網站會自動同步，不用維護兩套程式。
- 只有使用者按回饋按鈕、勾選「附上原句」或送出「回報沒抓到的問題」時，才會把資料送到 Google Sheet（見 [apps-script/README.md](../apps-script/README.md)）。送出前會在瀏覽器端先遮蔽信箱、電話、身分證字號與學號。

| 檔案 | 用途 |
| :--- | :--- |
| `index.html`／`style.css` | 頁面與樣式（檢查、書目與法源清單、簡報與口試練習、回報沒抓到的問題、隱私與安裝含「網頁版 vs. Skill」對照） |
| `app.js` | 介面邏輯、範例試跑、查證連結產生、一鍵複製「請 AI 深度複查」Prompt、簡報配時與 Q1–Q5 口試 Prompt、上台分段計時器、個資遮蔽與送出回饋 |
| `worker.js` | 背景執行 Pyodide（module worker），處理 `check`、`slides`、`drill` 避免畫面卡住 |
| `bridge.py` | Python 端橋接，呼叫 CLI 同一組函式（`paper`／`citations`／`slides`／`drill`）並回傳 JSON |
| `config.js` | 回饋網址（`feedbackEndpoint`）與 Pyodide 位置（`pyodideBase`） |
| `test_bridge.py` | CI 測試，確認 `bridge.py` 與 `verify_report.py` 介面一致 |

## 本機預覽

```bash
mkdir -p _site && cp web/*.html web/*.css web/*.js web/bridge.py scripts/verify_report.py _site/
python3 -m http.server 8000 -d _site
```

然後開 `http://localhost:8000`。第一次檢查會從 jsDelivr 下載 Pyodide（約 10 MB，之後瀏覽器會快取）。

## 部署

推到 `main` 後，[.github/workflows/pages.yml](../.github/workflows/pages.yml) 會自動組裝並部署到 GitHub Pages。第一次需要在 repo 的 **Settings → Pages → Source** 選 **GitHub Actions**。

## 已知限制

- PDF 會在第一次使用時另外下載 `pypdf`，抽字品質比命令列的 `pdftotext` 差一些，註腳可能混進內文；掃描檔無法檢查。
- 網頁版目前已提供 `paper`、`citations`、`slides` 與 `drill`；教師評語草稿與全班 `.zip` 批次初篩（`batch`）預計於下一階段加入。
- 回饋用 `no-cors` 送到 Apps Script，瀏覽器讀不到回應，畫面上的「已送出」代表已發出請求，不保證寫入成功。
