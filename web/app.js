/* 法律／社科報告自檢 — front-end logic.
 * Report text stays in the browser. Only explicit feedback actions call
 * sendFeedback(), and only when APP_CONFIG.feedbackEndpoint is set.
 */
(() => {
  "use strict";

  const CFG = window.APP_CONFIG || {};
  const ENDPOINT = (CFG.feedbackEndpoint || "").trim();
  const SESSION = crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2);
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  // ---------------------------------------------------------------- worker
  const worker = new Worker("worker.js", { type: "module" });
  let seq = 0;
  const pending = new Map();
  worker.onmessage = (e) => {
    const { id, ok, result, error } = e.data;
    const p = pending.get(id);
    if (!p) return;
    pending.delete(id);
    ok ? p.resolve(result) : p.reject(new Error(error));
  };
  worker.onerror = (e) => {
    // Worker crashed outright: fail every pending call instead of hanging.
    for (const p of pending.values()) p.reject(new Error(e.message || "PYODIDE_LOAD_FAILED"));
    pending.clear();
  };
  function call(type, payload, transfer = []) {
    const id = ++seq;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      worker.postMessage({ id, type, payload }, transfer);
    });
  }

  let scriptVersion = "";
  let enginePromise = null;
  function engineReady() {
    if (!enginePromise) {
      enginePromise = call("init", { pyodideBase: CFG.pyodideBase || "" }).then((r) => {
        scriptVersion = r.version;
        $("#versionText").textContent = r.version;
        return r;
      });
      enginePromise.catch(() => { enginePromise = null; });
    }
    return enginePromise;
  }
  engineReady().catch(() => { /* reported when the user clicks 開始檢查 */ });

  // ---------------------------------------------------------------- privacy masking
  const MASKS = [
    [/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, "〔信箱〕"],
    [/(?:\+886[-\s]?|\b0)9\d{2}[-\s]?\d{3}[-\s]?\d{3}\b/g, "〔電話〕"],
    [/\b[A-Z][12]\d{8}\b/g, "〔身分證字號〕"],
    [/(學號|姓名|指導教授|授課教師|學生|作者)\s*[:：]\s*[^\s，。、；]+/g, "$1：〔已遮蔽〕"],
    [/\b[A-Za-z]{1,2}\d{7,9}\b/g, "〔學號〕"],
  ];
  function mask(text) {
    return MASKS.reduce((t, [re, rep]) => t.replace(re, rep), String(text || ""));
  }

  // ---------------------------------------------------------------- feedback transport
  async function sendFeedback(payload) {
    if (!ENDPOINT) throw new Error("回饋功能尚未開放");
    const body = JSON.stringify({ v: 1, session: SESSION, script_version: scriptVersion, ...payload });
    // Apps Script web apps don't return CORS headers; a text/plain no-cors POST
    // is delivered but the response is opaque, so we can't read a status.
    await fetch(ENDPOINT, {
      method: "POST",
      mode: "no-cors",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body,
    });
  }

  // ---------------------------------------------------------------- tabs
  $$(".tab").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".tab").forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-selected", b === btn ? "true" : "false");
      });
      $$(".page").forEach((p) => p.classList.toggle("active", p.id === `page-${btn.dataset.page}`));
    })
  );
  $$(".subtab").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".subtab").forEach((b) => b.classList.toggle("active", b === btn));
      $$(".subpage").forEach((p) => p.classList.toggle("active", p.id === `sub-${btn.dataset.sub}`));
    })
  );
  $("#repoLink").href = CFG.repoUrl || "#";
  if (!ENDPOINT) {
    $("#feedbackNotice").textContent = "回饋功能尚未開放，目前只提供檢查。";
  }

  // ---------------------------------------------------------------- input
  const fileInput = $("#file");
  const paste = $("#paste");
  fileInput.addEventListener("change", () => {
    const has = fileInput.files.length > 0;
    $("#clearFile").hidden = !has;
    paste.disabled = has;
  });
  $("#clearFile").addEventListener("click", () => {
    fileInput.value = "";
    $("#clearFile").hidden = true;
    paste.disabled = false;
  });

  function currentOptions() {
    const choice = $("#profile").value;
    const langs = ["zh", ...$$(".langs input:checked").map((i) => i.value)];
    return {
      choice,
      profile: choice === "social" ? "social" : "law",
      ignore: choice === "law-irac" ? "R1" : "",
      readableLangs: langs.join(","),
    };
  }

  let lastRun = null;

  $("#run").addEventListener("click", async () => {
    const status = $("#status");
    const runBtn = $("#run");
    let filename, bytes;
    if (fileInput.files.length) {
      const f = fileInput.files[0];
      if (f.size > 20 * 1024 * 1024) {
        status.innerHTML = '<span class="error">檔案超過 20 MB，請改傳文字或 Word 檔。</span>';
        return;
      }
      filename = f.name;
      bytes = await f.arrayBuffer();
    } else {
      const text = paste.value.trim();
      if (!text) {
        status.innerHTML = '<span class="error">請先貼上內容或選擇檔案。</span>';
        return;
      }
      filename = "input.md";
      bytes = new TextEncoder().encode(text).buffer;
    }
    const opts = currentOptions();
    runBtn.disabled = true;
    status.textContent = scriptVersion ? "檢查中…" : "第一次使用要載入檢查程式，約需 5–15 秒…";
    try {
      await engineReady();
      status.textContent = filename.toLowerCase().endsWith(".pdf") ? "讀取 PDF 中…" : "檢查中…";
      const t0 = performance.now();
      const result = await call(
        "check",
        { filename, bytes, profile: opts.profile, readableLangs: opts.readableLangs, ignore: opts.ignore },
        [bytes]
      );
      lastRun = { result, opts, filename };
      render(result, opts);
      status.textContent = `完成，用了 ${((performance.now() - t0) / 1000).toFixed(1)} 秒`;
    } catch (err) {
      status.innerHTML = "";
      const span = document.createElement("span");
      span.className = "error";
      span.textContent = friendlyError(err.message);
      status.appendChild(span);
    } finally {
      runBtn.disabled = false;
    }
  });

  function friendlyError(msg) {
    if (/scan|掃描|no extractable|無法抽出/i.test(msg)) return "讀不到文字，可能是掃描圖片檔。請改傳 Word 檔或貼上文字。";
    if (/BadZipFile|not a zip/i.test(msg)) return "檔案格式無法讀取，請確認是 .docx，或改貼上文字。";
    if (/PYODIDE_LOAD_FAILED|importScripts|fetch|network|Failed to load/i.test(msg)) return "檢查程式載入失敗，可能是網路問題或被瀏覽器擋下。請確認網路後再按一次「開始檢查」。";
    return `檢查失敗：${msg}`;
  }

  // ---------------------------------------------------------------- render findings
  function render(result, opts) {
    $("#results").hidden = false;
    const blocks = result.findings.filter((f) => f.severity === "BLOCK").length;
    const warns = result.findings.length - blocks;
    const summary = $("#summaryText");
    summary.innerHTML = "";
    if (!result.findings.length) {
      summary.innerHTML = '<span class="pill ok">沒有發現問題</span>';
    } else {
      if (blocks) summary.insertAdjacentHTML("beforeend", `<span class="pill block">需修正 ${blocks}</span>`);
      if (warns) summary.insertAdjacentHTML("beforeend", `<span class="pill warn">提醒 ${warns}</span>`);
    }

    const box = $("#findings");
    box.innerHTML = "";
    if (!result.findings.length) {
      box.innerHTML = '<div class="card empty">規則沒有抓到問題。規則不是萬能的，仍建議自己再讀一遍。</div>';
    }
    const tpl = $("#tpl-finding");
    result.findings.forEach((f, i) => box.appendChild(buildFinding(tpl, f, i, opts)));
    renderCitations(result.citations);
    $$(".subtab")[0].click();
  }

  function buildFinding(tpl, f, index, opts) {
    const node = tpl.content.firstElementChild.cloneNode(true);
    const sev = $(".sev", node);
    sev.textContent = f.severity === "BLOCK" ? "需修正" : "提醒";
    sev.classList.add(f.severity === "BLOCK" ? "block" : "warn");
    $(".rule", node).textContent = f.rule_id;
    $(".loc", node).textContent = f.location;
    $(".msg", node).textContent = f.message;
    $(".excerpt", node).textContent = f.excerpt;
    $(".fix-text", node).textContent = f.fix;

    const findingKey = `${f.rule_id}|${f.location}|${index}`;
    const base = {
      type: "rating",
      finding_key: findingKey,
      rule_id: f.rule_id,
      severity: f.severity,
      location: f.location,
      message: f.message,
      profile: opts.choice,
      readable_langs: opts.readableLangs,
    };

    const fb = $(".fb", node);
    if (!ENDPOINT) {
      fb.hidden = true;
      return node;
    }
    let verdict = null;
    const done = $(".fb-done", node);
    $$(".fb-btn", node).forEach((btn) =>
      btn.addEventListener("click", async () => {
        verdict = btn.dataset.verdict;
        $$(".fb-btn", node).forEach((b) => b.classList.toggle("selected", b === btn));
        $(".attach", node).hidden = false;
        try {
          await sendFeedback({ ...base, verdict });
          done.textContent = "已記錄，謝謝";
        } catch (err) {
          done.textContent = err.message;
        }
      })
    );

    const check = $(".attach-check", node);
    const body = $(".attach-body", node);
    const text = $(".attach-text", node);
    check.addEventListener("change", () => {
      body.hidden = !check.checked;
      if (check.checked && !text.value) text.value = mask(f.excerpt).slice(0, 500);
    });
    $(".attach-send", node).addEventListener("click", async () => {
      const st = $(".attach-status", node);
      const excerpt = mask(text.value).trim().slice(0, 500);
      if (!excerpt) {
        st.textContent = "內容是空的";
        return;
      }
      text.value = excerpt;
      try {
        await sendFeedback({
          ...base,
          verdict,
          excerpt,
          note: mask($(".attach-note", node).value).trim().slice(0, 300),
        });
        st.textContent = "已送出，謝謝";
        $(".attach-send", node).disabled = true;
      } catch (err) {
        st.textContent = err.message;
      }
    });
    return node;
  }

  // ---------------------------------------------------------------- citations
  const CIT_GROUPS = [
    ["authorities", "裁判與函釋", (x) => x.authority, () => []],
    ["statutes", "法條", (x) => x.statute, () => []],
    ["bibliography", "參考文獻與註腳", (x) => x.entry, () => []],
    ["dois", "DOI", (x) => x.doi, () => []],
    [
      "urls",
      "網址",
      (x) => x.url,
      (x) => [
        !x.has_access_date && "缺最後瀏覽日期",
        x.has_ai_tracking && "連結帶有 AI 工具來源參數，請親自開啟原始頁面確認",
      ].filter(Boolean),
    ],
    [
      "foreign_jurisdictions",
      "外國法",
      (x) => `${x.jurisdiction}（出現 ${x.mentions} 次）`,
      (x) => [!x.has_original_anchor && "未見原文出處，請確認是自己讀原文或註明轉引"].filter(Boolean),
    ],
  ];

  function renderCitations(inv) {
    const box = $("#citations");
    box.innerHTML = "";
    let total = 0;
    for (const [key, title, label, flags] of CIT_GROUPS) {
      const items = inv[key] || [];
      if (!items.length) continue;
      total += items.length;
      const card = document.createElement("div");
      card.className = "card cit-group";
      const h = document.createElement("h3");
      h.textContent = `${title}（${items.length}）`;
      card.appendChild(h);
      for (const item of items) {
        const row = document.createElement("label");
        row.className = "cit-item";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        const main = document.createElement("span");
        main.className = "cit-main";
        main.textContent = label(item);
        for (const fl of flags(item)) {
          const s = document.createElement("span");
          s.className = "cit-flag";
          s.textContent = `⚠ ${fl}`;
          main.appendChild(s);
        }
        if (item.location) {
          const loc = document.createElement("span");
          loc.className = "cit-loc";
          loc.textContent = item.location;
          main.appendChild(loc);
        }
        row.append(cb, main);
        card.appendChild(row);
      }
      box.appendChild(card);
    }
    if (!total) box.innerHTML = '<div class="card empty">沒有抽出任何判決、法條、文獻或網址。</div>';
  }

  $("#exportCitations").addEventListener("click", () => {
    if (!lastRun) return;
    const inv = lastRun.result.citations;
    const lines = [`# 書目與法源核對清單`, ``, `來源：${lastRun.filename === "input.md" ? "貼上的文字" : lastRun.filename}`, ``];
    for (const [key, title, label, flags] of CIT_GROUPS) {
      const items = inv[key] || [];
      if (!items.length) continue;
      lines.push(`## ${title}`, "");
      for (const item of items) {
        const extra = flags(item);
        lines.push(`- [ ] ${label(item)}${item.location ? `（${item.location}）` : ""}${extra.length ? ` ⚠ ${extra.join("；")}` : ""}`);
      }
      lines.push("");
    }
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "書目與法源核對清單.md";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  // ---------------------------------------------------------------- missed report
  const missedStatus = $("#missedStatus");
  if (!ENDPOINT) {
    $("#missedPreview").disabled = true;
    $("#missedPreview").insertAdjacentHTML("afterend", '<span class="muted">回饋功能尚未開放</span>');
  }
  $("#missedPreview").addEventListener("click", () => {
    const raw = $("#missedText").value.trim();
    if (raw.length < 10) {
      $("#missedPreviewBox").hidden = true;
      alert("請至少貼上一句完整的段落。");
      return;
    }
    $("#missedFinal").value = mask(raw).slice(0, 1500);
    $("#missedPreviewBox").hidden = false;
    $("#missedSend").disabled = false;
    missedStatus.textContent = "";
  });
  $("#missedSend").addEventListener("click", async () => {
    const text = mask($("#missedFinal").value).trim().slice(0, 1500);
    if (!text) return;
    try {
      await sendFeedback({
        type: "missed",
        category: $("#missedCategory").value,
        profile: $("#missedProfile").value,
        text,
        note: mask($("#missedNote").value).trim().slice(0, 300),
        hp: $("#missedWebsite").value,
      });
      missedStatus.textContent = "已送出，謝謝你的回報";
      $("#missedSend").disabled = true;
      $("#missedText").value = "";
      $("#missedNote").value = "";
    } catch (err) {
      missedStatus.textContent = err.message;
    }
  });
})();
