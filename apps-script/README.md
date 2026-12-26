# 回饋接收程式設定（Google Sheet）

網站上的「有幫助／可接受／誤報」按鈕和「回報沒抓到的問題」會把資料送到這個程式，寫進你自己的 Google 試算表。沒有設定之前，網站照樣可以檢查，只是不會送出任何回饋。

## 設定步驟（約 5 分鐘）

1. 到 [Google 試算表](https://sheets.new) 建一個新的試算表，名稱例如「報告檢查回饋」。
2. 選單「擴充功能 → Apps Script」，刪掉預設內容，把 [Code.gs](Code.gs) 整份貼上，存檔。
3. 右上角「部署 → 新增部署作業」：
   - 類型選「網頁應用程式」
   - 「執行身分」選**我**
   - 「誰可以存取」選**所有人**
4. 按「部署」，第一次會要求授權（只會要求存取這一份試算表）：
   - 選擇你的 Google 帳號。
   - 出現「**Google 尚未驗證這個應用程式**」（Google hasn't verified this app）是正常的：這是你自己剛建立、還沒送 Google 審查的程式。點左下角「**進階**」（Advanced）→「**前往『專案名稱』（不安全）**」（Go to … (unsafe)）→「**允許**」。
   - 這個警告只有你部署時會看到，網站使用者送回饋時不會看到，也不需要登入。
5. 複製「網頁應用程式網址」（`https://script.google.com/macros/s/.../exec`）。
6. 打開 [web/config.js](../web/config.js)，把網址填進 `feedbackEndpoint`，commit 後網站就會開始收資料。

> 「所有人」指的是任何人都能**送資料進來**，不是能看到試算表。試算表仍然只有你看得到。

## 收到的資料

程式會自動建立兩張工作表：

| 工作表 | 每一列是 | 主要欄位 |
| :--- | :--- | :--- |
| `ratings` | 使用者對某條提醒的回答 | `rule_id`、`location`、`verdict`（`TP`／`BORDERLINE`／`FP`）、`excerpt`（使用者主動附上才有）、`script_version` |
| `missed` | 使用者回報的漏抓段落 | `category`（對應規則類別）、`text`、`note` |

使用時的注意事項：

- 同一個 `session`＋`finding_key` 可能有多列（使用者改了答案或補送原句），**以最後一列為準**。
- `script_version` 是 `verify_report.py` 內容雜湊的前 12 碼，規則改版後可以只看新版本的回饋。
- 使用者標的 `FP` 只是線索，學生傾向把擋住自己的規則標成誤報。請依 [validation-protocol.md](../docs/validation-protocol.md) §3 自行複核後再改規則。
- `missed` 與附上的原句請當作私有語料，不要放進公開 repo（可存進已被 `.gitignore` 排除的 `eval/private/`）。

## 防濫用

- 欄位白名單與長度上限，格式不符直接丟棄
- 隱藏欄位擋機器人
- 每個 session 每小時最多 300 筆
- 以 `=`、`+`、`-`、`@` 開頭的內容會先加上 `'` 再寫入，避免試算表公式注入

若遇到大量灌水，可在 Apps Script 重新部署新版本（舊網址會失效），或考慮改用 Firestore。

## 更新程式

修改 `Code.gs` 後，要到「部署 → 管理部署作業 → 編輯 → 版本選『新版本』」才會生效，網址不變。
