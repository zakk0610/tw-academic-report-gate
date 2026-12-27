/* 法律／社科報告檢查 — front-end logic.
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
  if (CFG.repoUrl) {
    const cleanRepo = CFG.repoUrl.replace(/\/$/, "");
    if ($("#webSourceLink")) $("#webSourceLink").href = `${cleanRepo}/tree/main/web`;
    if ($("#skillFileLink")) $("#skillFileLink").href = `${cleanRepo}/blob/main/SKILL.md`;
  }
  if (!ENDPOINT) {
    $("#feedbackNotice").textContent = "回饋功能尚未開放，目前只提供檢查。";
  }

  // ---------------------------------------------------------------- sample report
  const SAMPLE_REPORT = `# 數位平台個人資料告知義務與實務見解評析

## 壹、前言

本文探討數位平台於收集使用者行為紀錄時，依個人資料保護法第8條與民法第184條所負之告知義務與損害賠償責任，並對照釋字第791號解釋與111年憲判字第13號判決之資訊隱私權脈絡。

## 貳、實務見解整理

最高法院 110 年度台上字第 1234 號判決、最高法院 109 年度台上字第 567 號判決與臺灣高等法院 108 年度上字第 89 號判決均認為應從嚴認定告知範圍。此外，有論者誤引個人資料保護法第99條與釋字第850號作為立論基礎，實務於司法實踐中亦尚待檢視。

## 參、結論

平台告知義務應以具體明確為原則。惟本文受限於篇幅，未來仍有待進一步研究。

## 參考文獻

王澤鑑（2020），《侵權行為法》，台北：自版，頁 112-135。
法務部全國法規資料庫，https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=I0050021`;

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
  $("#loadSample").addEventListener("click", () => {
    fileInput.value = "";
    $("#clearFile").hidden = true;
    paste.disabled = false;
    $("#profile").value = "law";
    paste.value = SAMPLE_REPORT;
    $("#run").click();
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
  let lastPaperSource = null;

  function updatePaperReuseHint() {
    const hint = $("#reuseCheckPaperHint");
    if (!hint) return;
    if (fileInput.files.length) {
      hint.textContent = `目前「檢查」分頁已選檔案：${fileInput.files[0].name}`;
    } else if (paste.value.trim()) {
      hint.textContent = `目前「檢查」分頁已貼上報告文字（約 ${paste.value.trim().length} 字）`;
    } else if (lastPaperSource) {
      hint.textContent = `沿用上次檢查的報告：${lastPaperSource.filename === "input.md" ? "貼上的報告文字" : lastPaperSource.filename}`;
    } else {
      hint.textContent = "目前「檢查」分頁尚未載入報告，也可於下方另選檔案。";
    }
  }
  paste.addEventListener("input", updatePaperReuseHint);
  fileInput.addEventListener("change", updatePaperReuseHint);
  $("#clearFile").addEventListener("click", updatePaperReuseHint);

  $("#run").addEventListener("click", async () => {
    const status = $("#status");
    const runBtn = $("#run");
    let filename, bytes;
    if (fileInput.files.length) {
      const f = fileInput.files[0];
      if (f.size > 20 * 1024 * 1024) {
        status.innerHTML = '<span class="error">檔案超過 20 MB，請改貼文字。</span>';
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
    lastPaperSource = { filename, bytes: bytes.slice(0) };
    updatePaperReuseHint();
    const opts = currentOptions();
    runBtn.disabled = true;
    status.textContent = scriptVersion ? "檢查中……" : "第一次使用要先載入檢查程式，約 5–15 秒……";
    try {
      await engineReady();
      status.textContent = filename.toLowerCase().endsWith(".pdf") ? "讀取 PDF 中……" : "檢查中……";
      const t0 = performance.now();
      const result = await call(
        "check",
        { filename, bytes, profile: opts.profile, readableLangs: opts.readableLangs, ignore: opts.ignore },
        [bytes]
      );
      lastRun = { result, opts, filename };
      render(result, opts);
      status.textContent = `完成（${((performance.now() - t0) / 1000).toFixed(1)} 秒）`;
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
    if (/scan|掃描|no extractable|無法抽出/i.test(msg)) return "讀不到文字，可能是掃描檔。請改用 Word 檔或貼上文字。";
    if (/BadZipFile|not a zip/i.test(msg)) return "無法讀取這個檔案，請確認是 .docx，或改貼文字。";
    if (/PYODIDE_LOAD_FAILED|importScripts|fetch|network|Failed to load/i.test(msg)) return "檢查程式載入失敗，請確認網路後再按一次「開始檢查」。";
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
      summary.innerHTML = '<span class="pill ok">沒抓到問題</span>';
    } else {
      if (blocks) summary.insertAdjacentHTML("beforeend", `<span class="pill block">需修正 ${blocks}</span>`);
      if (warns) summary.insertAdjacentHTML("beforeend", `<span class="pill warn">提醒 ${warns}</span>`);
    }

    const box = $("#findings");
    box.innerHTML = "";
    if (!result.findings.length) {
      box.innerHTML = '<div class="card empty">這次沒抓到問題。程式無法看出所有邏輯疏漏，交稿前還是建議再讀一遍。</div>';
    }
    const tpl = $("#tpl-finding");
    result.findings.forEach((f, i) => box.appendChild(buildFinding(tpl, f, i, opts)));
    renderCitations(result.citations);
    if ($("#copyDeepAuditStatus")) $("#copyDeepAuditStatus").textContent = "";
    $$(".subtab")[0].click();
  }

  function buildDeepAuditPrompt(run) {
    const res = run.result || {};
    const findings = res.findings || [];
    const cit = res.citations || {};
    const isSocial = run.opts.choice === "social";
    const profileLabel = isSocial
      ? "社會科學／實證研究"
      : run.opts.choice === "law-irac"
        ? "英美法／實務意見書（IRAC）"
        : "台灣法學報告／判決評析";
    const lines = [
      `我剛用規則工具跑過這份「${profileLabel}」報告的表層檢查，接下來請以${isSocial ? "社會科學指導教授" : "台灣法學指導教授"}視角，依下方三項交稿前盲審清單做第二層文意複查。`,
      "",
      "【請嚴格遵守以下原則】",
      "1. 只先列編號問題與修改建議清單，列出後先停住問我要先處理哪幾項；不要直接覆寫全文，也不要擅自改掉我的引用來源、條號、數據或原意。",
      "2. 不要給分數、排名或猜測 AI 機率；若我只貼上部分章節或文內無相關法源／數據，請直接標註「不適用／未提供」，切勿腦補。",
      "3. 依以下三項逐一檢核：",
      "   (1) 問題意識與實質論證攻防：能否用 30 字以內問句說出核心問題、100 字以內肯定句說出本文主張？重點判決／文獻是否拆解核心理由並回應反面見解？結論建議是否確實從本文分析推導出來，而非泛泛建言？",
      "   (2) 法源時效、數據因果與外文查核：引用的法條、大法庭裁定或憲法法庭裁判是否為現行有效版本（請標出需人工核對處，勿自行捏造條文）？指標定義、因果方向與數據是否邏輯自洽？外國法選樣理由是否清楚？",
      "   (3) 中文論述氣口與連貫性：段落之間是否清楚承接、沒有像拼貼卡片般的邏輯斷層？段尾是否緊扣具體論點，沒有面面俱到卻沒說重點的空話？",
    ];
    if (findings.length) {
      const shownF = findings.slice(0, 10);
      const truncF = findings.length > shownF.length ? `，僅列前 ${shownF.length} 項` : "";
      lines.push("", `【本機規則已抓出的提醒（共 ${findings.length} 項${truncF}，請先核對是否屬誤報再給改法）】`);
      shownF.forEach((f) => {
        const snippet = f.excerpt ? `（原句節錄：${String(f.excerpt).slice(0, 50)}）` : "";
        lines.push(`- [${f.rule_id}] ${f.location}：${f.message}${snippet}`);
      });
    }
    const allAuths = (cit.authorities || []).map((x) => x.authority);
    const allStats = (cit.statutes || []).map((x) => x.statute);
    const auths = allAuths.slice(0, 8);
    const stats = allStats.slice(0, 10);
    if (auths.length || stats.length) {
      lines.push("", "【報告引用的主要法源（請特別留意現行時效與內容是否誤引）】");
      if (stats.length) {
        const suffix = allStats.length > stats.length ? `（共 ${allStats.length} 條，僅列前 ${stats.length} 條）` : "";
        lines.push(`- 法條${suffix}：${stats.join("、")}`);
      }
      if (auths.length) {
        const suffix = allAuths.length > auths.length ? `（共 ${allAuths.length} 項，僅列前 ${auths.length} 項）` : "";
        lines.push(`- 裁判／釋憲${suffix}：${auths.join("、")}`);
      }
    }
    lines.push("", "【以下是我的報告內容（請自己貼在下方，貼上前可先移除姓名與學號）】", "（請在此貼上報告全文或欲複查的章節）");
    return lines.join("\n");
  }

  async function copyTextToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (_) {
        // Fall through to execCommand fallback (e.g., restricted/non-focused contexts).
      }
    }
    const tmp = document.createElement("textarea");
    tmp.value = text;
    tmp.setAttribute("readonly", "");
    tmp.style.position = "fixed";
    tmp.style.opacity = "0";
    document.body.appendChild(tmp);
    tmp.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_) {
      ok = false;
    }
    document.body.removeChild(tmp);
    return ok;
  }

  $("#copyDeepAuditPrompt").addEventListener("click", async () => {
    if (!lastRun) return;
    const text = buildDeepAuditPrompt(lastRun);
    const st = $("#copyDeepAuditStatus");
    const ok = await copyTextToClipboard(text);
    st.textContent = ok
      ? "已複製！貼到 ChatGPT、Claude 或 Gemini 後補貼報告段落即可複查。"
      : "無法自動複製，請改至「隱私與安裝」頁直接複製 SKILL.md。";
  });

  $("#gotoSkillInstall").addEventListener("click", () => {
    $('.tab[data-page="about"]').click();
    const target = $("#skillCompare");
    if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  });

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
        x.has_ai_tracking && "網址帶有 AI 工具標記，請自己開啟原始網頁確認",
      ].filter(Boolean),
    ],
    [
      "foreign_jurisdictions",
      "外國法",
      (x) => `${x.jurisdiction}（出現 ${x.mentions} 次）`,
      (x) => [!x.has_original_anchor && "找不到原文出處，請補上原文或註明轉引"].filter(Boolean),
    ],
  ];

  function stripAiTracking(rawUrl) {
    try {
      const u = new URL(rawUrl);
      u.searchParams.delete("utm_source");
      u.searchParams.delete("ref");
      return u.toString();
    } catch (_) {
      return rawUrl;
    }
  }

  function citationLinks(key, item) {
    const links = [];
    if (key === "authorities") {
      const text = item.authority || "";
      const mJy = text.match(/釋字第\s*(\d+)\s*號/);
      if (mJy) {
        links.push({
          label: "憲法法庭（釋字）",
          href: `https://cons.judicial.gov.tw/jcc/zh-tw/jep03/show?expno=${encodeURIComponent(mJy[1])}`,
        });
      } else if (/憲[判裁]字/.test(text)) {
        links.push({
          label: "憲法法庭",
          href: "https://cons.judicial.gov.tw/jcc/zh-tw/jud01",
          copyText: text,
          title: "開啟憲法法庭裁判查詢（點擊時同步複製字號）",
        });
        links.push({
          label: "司法院裁判書",
          href: `https://judgment.judicial.gov.tw/FJUD/default.aspx?kw=${encodeURIComponent(text)}`,
          copyText: text,
          title: "開啟司法院裁判書系統（點擊時同步複製字號方便貼上）",
        });
      } else {
        links.push({
          label: "司法院裁判書",
          href: `https://judgment.judicial.gov.tw/FJUD/default.aspx?kw=${encodeURIComponent(text)}`,
          copyText: text,
          title: "開啟司法院裁判書系統（點擊時同步複製字號方便貼上）",
        });
      }
      links.push({
        label: "Google Scholar",
        href: `https://scholar.google.com/scholar?q=${encodeURIComponent(text)}`,
      });
    } else if (key === "statutes") {
      const text = item.statute || "";
      const mTw = text.match(/^([\u4e00-\u9fff]+)第([0-9一二三四五六七八九十百千]+)/);
      if (mTw) {
        const kw = `${mTw[1]} ${mTw[2]}`;
        links.push({
          label: "全國法規資料庫",
          href: `https://law.moj.gov.tw/Law/LawSearchResult.aspx?ty=ONEBAR&kw=${encodeURIComponent(kw)}`,
        });
      }
      links.push({
        label: "Google Scholar",
        href: `https://scholar.google.com/scholar?q=${encodeURIComponent(text)}`,
      });
    } else if (key === "bibliography") {
      const raw = (item.entry || "").trim();
      const mTitle = raw.match(/[《〈]([^》〉]{4,60})[》〉]/);
      const q = mTitle ? mTitle[1] : raw.slice(0, 90);
      links.push({
        label: "Google Scholar",
        href: `https://scholar.google.com/scholar?q=${encodeURIComponent(q)}`,
      });
    } else if (key === "dois") {
      const doi = item.doi || "";
      if (doi) {
        links.push({ label: "開啟 DOI", href: `https://doi.org/${encodeURI(doi)}` });
        links.push({
          label: "Google Scholar",
          href: `https://scholar.google.com/scholar?q=${encodeURIComponent(doi)}`,
        });
      }
    } else if (key === "urls") {
      const raw = item.url || "";
      if (/^https?:\/\//i.test(raw)) {
        const href = item.has_ai_tracking ? stripAiTracking(raw) : raw;
        links.push({
          label: item.has_ai_tracking ? "移除追蹤參數開啟" : "開啟原網址",
          href,
        });
      }
    } else if (key === "foreign_jurisdictions") {
      const jur = item.jurisdiction || "";
      if (jur) {
        links.push({
          label: "Google Scholar",
          href: `https://scholar.google.com/scholar?q=${encodeURIComponent(jur)}`,
        });
      }
    }
    return links;
  }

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
        const wrap = document.createElement("div");
        wrap.className = "cit-item";
        const row = document.createElement("label");
        row.className = "cit-check-row";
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
        wrap.appendChild(row);

        const links = citationLinks(key, item);
        if (links.length) {
          const linkBar = document.createElement("div");
          linkBar.className = "cit-links";
          for (const lk of links) {
            const a = document.createElement("a");
            a.className = "cit-link";
            a.href = lk.href;
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            a.textContent = `${lk.label} ↗`;
            if (lk.title) a.title = lk.title;
            if (lk.copyText && navigator.clipboard && navigator.clipboard.writeText) {
              a.addEventListener("click", () => {
                navigator.clipboard.writeText(lk.copyText).catch(() => {});
              });
            }
            linkBar.appendChild(a);
          }
          wrap.appendChild(linkBar);
        }
        card.appendChild(wrap);
      }
      box.appendChild(card);
    }
    if (!total) box.innerHTML = '<div class="card empty">沒有找到判決、法條、文獻或網址。</div>';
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
        const linkMd = citationLinks(key, item)
          .map((lk) => `[${lk.label}](${lk.href})`)
          .join("｜");
        lines.push(
          `- [ ] ${label(item)}${item.location ? `（${item.location}）` : ""}${extra.length ? ` ⚠ ${extra.join("；")}` : ""}${linkMd ? ` — ${linkMd}` : ""}`
        );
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
      alert("請至少貼上一句完整的話。");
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
      missedStatus.textContent = "已送出，謝謝！";
      $("#missedSend").disabled = true;
      $("#missedText").value = "";
      $("#missedNote").value = "";
    } catch (err) {
      missedStatus.textContent = err.message;
    }
  });

  // ---------------------------------------------------------------- practice (slides + drill + stage timer)
  const SAMPLE_SLIDES = `# 數位平台個人資料告知義務評析

---

## 報告架構與時間分配（20 分鐘）
- 問題意識與架構（2 分鐘）
- 個資法告知義務沿革（3 分鐘）
- 代表判決與核心爭點評析（10 分鐘）
- 結論與修法建議（3 分鐘，留 2 分鐘緩衝）
Notes: 今天報告共 20 分鐘，會把背景壓在 5 分鐘內，重點放在代表判決評析與具體建議。

---

## 立法沿革回顧
- 民國 84 年電腦處理個人資料保護法
- 民國 99 年改制個人資料保護法
- 111 年憲判字第 13 號強化資訊隱私權保障
Notes: 這頁只交代與告知義務直接相關的修法節點，不細講早年法制史。

---

## 實務爭議：告知範圍為何從嚴認定？
- 最高法院 110 年度台上字第 1234 號判決、最高法院 109 年度台上字第 567 號判決與臺灣高等法院 108 年度上字第 89 號判決均認為應從嚴認定告知範圍。
- 核心爭點：概括同意條款是否符合個資法第 8 條
Notes: 這頁對照實務見解與本文對概括同意條款的批評，刻意留一條直抄原文的句子示範 R5B 檢查。

---

## 結論與修法建議
- 平台收集行為紀錄須明示具體用途與保存期間
- 明確化舉證責任由資料蒐集者負擔
Notes: 最後收束核心回答，若現場剩三分鐘會跳過次要案例直接切到這頁。`;

  const ROLE_LABELS = {
    cover: "封面",
    outline: "大綱",
    background: "背景／沿革",
    core: "核心分析",
    conclusion: "結論／建議",
    references: "參考文獻",
  };

  $$(".psubtab").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".psubtab").forEach((b) => b.classList.toggle("active", b === btn));
      $$(".psubpage").forEach((p) => p.classList.toggle("active", p.id === `psub-${btn.dataset.psub}`));
    })
  );

  const slidesFileInput = $("#slidesFile");
  const slidesPaste = $("#slidesPaste");
  const practicePaperFile = $("#practicePaperFile");
  const talkMinutesInput = $("#talkMinutes");

  slidesFileInput.addEventListener("change", () => {
    const has = slidesFileInput.files.length > 0;
    $("#clearSlidesFile").hidden = !has;
    slidesPaste.disabled = has;
  });
  $("#clearSlidesFile").addEventListener("click", () => {
    slidesFileInput.value = "";
    $("#clearSlidesFile").hidden = true;
    slidesPaste.disabled = false;
  });
  practicePaperFile.addEventListener("change", () => {
    $("#clearPracticePaper").hidden = !practicePaperFile.files.length;
  });
  $("#clearPracticePaper").addEventListener("click", () => {
    practicePaperFile.value = "";
    $("#clearPracticePaper").hidden = true;
  });

  function currentTalkMinutes() {
    const n = parseInt(talkMinutesInput.value, 10);
    return Number.isFinite(n) && n >= 1 ? Math.min(120, n) : 20;
  }

  function syncMinutePresets(mins) {
    $$(".min-preset").forEach((b) => b.classList.toggle("active", Number(b.dataset.min) === mins));
  }
  $$(".min-preset").forEach((btn) =>
    btn.addEventListener("click", () => {
      talkMinutesInput.value = btn.dataset.min;
      syncMinutePresets(Number(btn.dataset.min));
      renderStageConfig();
    })
  );
  talkMinutesInput.addEventListener("change", () => {
    const mins = currentTalkMinutes();
    talkMinutesInput.value = String(mins);
    syncMinutePresets(mins);
    renderStageConfig();
  });

  async function resolveSlidesInput() {
    if (slidesFileInput.files.length) {
      const f = slidesFileInput.files[0];
      if (f.size > 20 * 1024 * 1024) throw new Error("簡報檔超過 20 MB，請改貼 Markdown 簡報。");
      return { filename: f.name, bytes: await f.arrayBuffer() };
    }
    const text = slidesPaste.value.trim();
    if (!text) return null;
    return { filename: "slides.md", bytes: new TextEncoder().encode(text).buffer };
  }

  async function resolvePracticePaperInput() {
    if (practicePaperFile.files.length) {
      const f = practicePaperFile.files[0];
      if (f.size > 20 * 1024 * 1024) throw new Error("報告檔超過 20 MB，請改貼文字。");
      return { filename: f.name, bytes: await f.arrayBuffer() };
    }
    if ($("#reuseCheckPaper").checked) {
      if (fileInput.files.length) {
        const f = fileInput.files[0];
        if (f.size <= 20 * 1024 * 1024) return { filename: f.name, bytes: await f.arrayBuffer() };
      }
      const pText = paste.value.trim();
      if (pText) return { filename: "input.md", bytes: new TextEncoder().encode(pText).buffer };
      if (lastPaperSource) return { filename: lastPaperSource.filename, bytes: lastPaperSource.bytes.slice(0) };
    }
    return null;
  }

  function renderReadonlyFinding(f) {
    const card = document.createElement("article");
    card.className = "card finding";
    const head = document.createElement("div");
    head.className = "finding-head";
    const sev = document.createElement("span");
    sev.className = `sev ${f.severity === "BLOCK" ? "block" : "warn"}`;
    sev.textContent = f.severity === "BLOCK" ? "需修正" : "提醒";
    const rule = document.createElement("code");
    rule.className = "rule";
    rule.textContent = f.rule_id;
    const loc = document.createElement("span");
    loc.className = "loc muted";
    loc.textContent = f.location;
    head.append(sev, rule, loc);

    const msg = document.createElement("p");
    msg.className = "msg";
    msg.textContent = f.message;
    const excerpt = document.createElement("blockquote");
    excerpt.className = "excerpt";
    excerpt.textContent = f.excerpt;
    const fix = document.createElement("p");
    fix.className = "fix";
    const fixLabel = document.createElement("span");
    fixLabel.className = "muted";
    fixLabel.textContent = "怎麼改：";
    const fixText = document.createElement("span");
    fixText.textContent = f.fix;
    fix.append(fixLabel, fixText);
    card.append(head, msg, excerpt, fix);
    return card;
  }

  function renderSlideResults(slidesRes, minutes) {
    const metricsBox = $("#slideMetrics");
    const findingsBox = $("#slideFindings");
    const outlineWrap = $("#slideOutlineWrap");
    const outlineBody = $("#slideOutlineBody");
    findingsBox.innerHTML = "";
    outlineBody.innerHTML = "";

    if (!slidesRes) {
      metricsBox.innerHTML = `<p class="muted">本次未提供簡報，已依書面報告產出 Q1–Q5 口試考點與模擬口試 Prompt。補上簡報後可再比對配時與直抄原文。</p>`;
      outlineWrap.hidden = true;
      return;
    }

    const st = slidesRes.stats || {};
    const contentCount = st.content_slides || 0;
    const bgCount = st.background_slides || 0;
    const bgPct = contentCount ? `${Math.round((bgCount / contentCount) * 100)}%` : "0%";
    const notesText = st.notes_supported
      ? `${st.slides_with_notes || 0}/${st.total_slides || 0} 頁（約 ${((st.total_notes_spoken_units || 0) / 210).toFixed(1)} 分）`
      : "PDF 無備忘稿欄";
    const bgLimitMin = Math.max(1, Math.round(minutes * 0.25));
    const coreEndMin = Math.max(bgLimitMin + 1, Math.round(minutes * 0.75));
    const conclEndMin = Math.max(coreEndMin + 1, Math.round(minutes * 0.9));

    metricsBox.innerHTML = "";
    const grid = document.createElement("div");
    grid.className = "metrics-grid";
    const cards = [
      ["總頁數／實質頁", `${st.total_slides || 0}／${contentCount} 頁`],
      ["背景沿革佔比", `${bgCount} 頁（${bgPct}，上限 25%）`],
      ["核心／結論頁", `${st.core_slides || 0}／${st.conclusion_slides || 0} 頁`],
      ["備忘稿覆蓋", notesText],
    ];
    for (const [k, v] of cards) {
      const box = document.createElement("div");
      box.className = "metric-box";
      const ks = document.createElement("span");
      ks.className = "metric-k";
      ks.textContent = k;
      const vs = document.createElement("span");
      vs.className = "metric-v";
      vs.textContent = v;
      box.append(ks, vs);
      grid.appendChild(box);
    }
    const paceHint = document.createElement("p");
    paceHint.className = "hint";
    paceHint.textContent = `${minutes} 分鐘建議檢查點：第 ${bgLimitMin} 分鐘結束背景 → 第 ${coreEndMin} 分鐘結束核心分析 → 第 ${conclEndMin} 分鐘講完結論（留緩衝時間）。${st.paper_crosscheck_enabled ? " 已同步比對書面報告（R5B）。" : ""}`;
    metricsBox.append(grid, paceHint);

    if (!slidesRes.findings.length) {
      findingsBox.innerHTML = '<div class="card empty">簡報結構與配時沒抓到問題。上台前仍建議開下方分段計時器從頭試講一次。</div>';
    } else {
      slidesRes.findings.forEach((f) => findingsBox.appendChild(renderReadonlyFinding(f)));
    }

    const outline = slidesRes.slides_outline || [];
    if (outline.length) {
      outlineWrap.hidden = false;
      for (const s of outline) {
        const tr = document.createElement("tr");
        const tdIdx = document.createElement("td");
        tdIdx.textContent = `#${s.index}`;
        const tdRole = document.createElement("td");
        const tag = document.createElement("span");
        tag.className = `role-tag role-${s.role}`;
        tag.textContent = ROLE_LABELS[s.role] || s.role;
        tdRole.appendChild(tag);
        const tdTitle = document.createElement("td");
        tdTitle.textContent = s.title;
        const tdChars = document.createElement("td");
        tdChars.textContent = `${s.char_count} 字`;
        tr.append(tdIdx, tdRole, tdTitle, tdChars);
        outlineBody.appendChild(tr);
      }
    } else {
      outlineWrap.hidden = true;
    }
  }

  function buildOralDefensePrompt(drillRes) {
    const plan = drillRes.plan || {};
    const mins = drillRes.target_minutes || 20;
    const slots = plan.exam_blueprint || [];
    const isSocial = currentOptions().choice === "social";
    const sh = plan.slide_hotspots || {};
    const hasSlides = Boolean(sh.total_slides);
    const auths = plan.cited_authorities || [];
    const roleLabel = isSocial ? "台灣社會科學指導教授" : "台灣法學院指導教授";
    const skeletonCore = isSocial ? "核心研究發現／文獻依據" : "核心法條／判決理由";
    const rescueTail = hasSlides
      ? `加上 ${mins} 分鐘場次剩 3 分鐘響鈴時的跳頁應變表`
      : `加上 ${mins} 分鐘場次剩 3 分鐘響鈴時的口頭精簡收尾版`;
    const lines = [
      `請扮演${roleLabel}，依照下方從我稿件抽出的真實考點，進行「一問一答」模擬口試演練。`,
      "",
      "【互動硬規則（請嚴格遵守）】",
      "1. 一次只問 1 題（共 5 題，依序對應 Q1 到 Q5），丟出第 1 題後立刻停住等我回答，不要一次列出 5 題。",
      "2. 禁止編造不存在的判決字號、法條或文獻；每題必須緊扣下方真實考點。",
      "3. 收到我回答後，先抓出最模糊或最容易被評審質疑的缺口，追問 1 輪（1 句即可）再停住等我回應。",
      `4. 追問結束後給 3 行直白講評（不要空泛稱讚）：判定（過關／險過／破功）、最危險的破綻一句、60 秒答題骨架（結論 → ${skeletonCore} → 適用界線），接著拋出下一題。`,
      `5. 5 題全部結束後，幫我整理一份「上台急救卡」（最弱 3 題的 60 秒答題骨架與切忌踩雷句，${rescueTail}）。`,
      "",
      `【本次稿件真實考點（目標報告時間：${mins} 分鐘）】`,
    ];
    for (const s of slots) {
      lines.push(`- ${s.slot}`);
      lines.push(`  抽考點：${s.target}`);
      lines.push(`  追問方向：${s.angle}`);
    }
    if (auths.length) {
      lines.push("", "【稿件實際引用裁判／法源】");
      auths.forEach((a) => lines.push(`- ${a.authority}（${a.location}）`));
    }
    const fjs = plan.foreign_jurisdictions || [];
    if (fjs.length) {
      lines.push("", "【稿件涉及之外國法制】");
      fjs.forEach((f) => lines.push(`- ${f.jurisdiction}（出現 ${f.mentions} 次，${f.has_original_anchor ? "已見原文錨點" : "未見原文錨點"}）`));
    }
    if (hasSlides) {
      lines.push("", `【簡報熱點（共 ${sh.total_slides} 頁）】`);
      if (sh.densest_slide) lines.push(`- 字數最多頁：#${sh.densest_slide.index} ${sh.densest_slide.title}（${sh.densest_slide.char_count} 字）`);
      if (sh.history_slides && sh.history_slides.length) lines.push(`- 背景／沿革頁：${sh.history_slides.join("、")}`);
    }
    if (!auths.length && !hasSlides) {
      lines.push("", "【可選：若考點偏概括，可在下方補貼報告摘要或章節目錄，讓 AI 追問更貼合你的題目】");
    }
    lines.push("", "請現在直接從【第 1 / 5 題】開始發問並停住等我回答。");
    return lines.join("\n");
  }

  function renderDrillResults(drillRes) {
    const plan = drillRes.plan || {};
    const cardsBox = $("#drillCards");
    const evBox = $("#drillEvidence");
    cardsBox.innerHTML = "";

    const slots = plan.exam_blueprint || [];
    for (const s of slots) {
      const card = document.createElement("article");
      card.className = "card";
      const head = document.createElement("div");
      head.className = "drill-card-head";
      const title = document.createElement("span");
      title.className = "drill-slot";
      title.textContent = s.slot;
      const timeBadge = document.createElement("span");
      timeBadge.className = "drill-time";
      timeBadge.textContent = s.slot.startsWith("Q4") ? "建議 30 秒口說" : "建議 45–60 秒口說";
      head.append(title, timeBadge);

      const target = document.createElement("p");
      target.className = "drill-target";
      const tLabel = document.createElement("b");
      tLabel.textContent = "抽考點：";
      target.append(tLabel, document.createTextNode(s.target));

      const angle = document.createElement("p");
      angle.className = "drill-angle";
      angle.textContent = `追問方向：${s.angle}`;

      const note = document.createElement("details");
      note.className = "drill-note";
      const sum = document.createElement("summary");
      sum.textContent = "寫下我的答題骨架（只留本機瀏覽器）";
      const ta = document.createElement("textarea");
      ta.rows = 3;
      ta.placeholder = "結論一句 → 核心法條／判決理由 → 適用界線收尾";
      note.append(sum, ta);

      card.append(head, target, angle, note);
      cardsBox.appendChild(card);
    }

    const evLines = [];
    if (plan.cited_authorities && plan.cited_authorities.length) {
      evLines.push(`實際引用裁判／法源：${plan.cited_authorities.map((a) => a.authority).join("、")}`);
    }
    if (plan.foreign_jurisdictions && plan.foreign_jurisdictions.length) {
      evLines.push(
        `涉及外國法：${plan.foreign_jurisdictions.map((f) => `${f.jurisdiction}（${f.has_original_anchor ? "有原文錨點" : "未見原文錨點"}）`).join("、")}`
      );
    }
    if (plan.slide_hotspots && plan.slide_hotspots.densest_slide) {
      const ds = plan.slide_hotspots.densest_slide;
      evLines.push(`字數最多投影片：#${ds.index}「${ds.title}」（${ds.char_count} 字）`);
    }
    if (evLines.length) {
      evBox.hidden = false;
      evBox.innerHTML = "";
      const h = document.createElement("h3");
      h.style.marginTop = "0";
      h.textContent = "從稿件抽出的真實素材";
      const ul = document.createElement("ul");
      ul.style.margin = "0";
      ul.style.paddingLeft = "18px";
      for (const line of evLines) {
        const li = document.createElement("li");
        li.className = "small";
        li.textContent = line;
        ul.appendChild(li);
      }
      evBox.append(h, ul);
    } else {
      evBox.hidden = true;
    }

    $("#drillPromptText").value = buildOralDefensePrompt(drillRes);
    $("#copyDrillStatus").textContent = "";
  }

  $("#copyDrillPrompt").addEventListener("click", async () => {
    const ta = $("#drillPromptText");
    const st = $("#copyDrillStatus");
    const text = ta.value.trim();
    if (!text) return;
    const ok = await copyTextToClipboard(text);
    if (ok) {
      st.textContent = "已複製！直接貼到 ChatGPT、Claude 或 Gemini 就能開始口試演練。";
    } else {
      ta.select();
      st.textContent = "已全選文字，請按 Ctrl+C／Cmd+C 複製。";
    }
  });

  $("#runPractice").addEventListener("click", async () => {
    const status = $("#practiceStatus");
    const btn = $("#runPractice");
    const minutes = currentTalkMinutes();
    let slidesInput, paperInput;
    try {
      slidesInput = await resolveSlidesInput();
      paperInput = await resolvePracticePaperInput();
    } catch (err) {
      status.innerHTML = `<span class="error">${err.message}</span>`;
      return;
    }
    if (!slidesInput && !paperInput) {
      status.innerHTML = '<span class="error">請先貼上或選擇簡報，或先在「檢查」分頁載入報告。</span>';
      return;
    }

    btn.disabled = true;
    status.textContent = scriptVersion ? "分析中……" : "第一次使用要先載入檢查程式，約 5–15 秒……";
    try {
      await engineReady();
      status.textContent = "分析簡報配時與抽出口試考點中……";
      const t0 = performance.now();

      let slidesRes = null;
      if (slidesInput) {
        const sBuf = slidesInput.bytes.slice(0);
        const pBuf = paperInput ? paperInput.bytes.slice(0) : null;
        const transfer = pBuf ? [sBuf, pBuf] : [sBuf];
        slidesRes = await call(
          "slides",
          {
            slidesFilename: slidesInput.filename,
            slidesBytes: sBuf,
            minutes,
            paperFilename: paperInput ? paperInput.filename : "",
            paperBytes: pBuf,
            ignore: "",
          },
          transfer
        );
      }

      const dPaperBuf = paperInput ? paperInput.bytes.slice(0) : null;
      const dSlidesBuf = slidesInput ? slidesInput.bytes.slice(0) : null;
      const dTransfer = [dPaperBuf, dSlidesBuf].filter(Boolean);
      const drillRes = await call(
        "drill",
        {
          paperFilename: paperInput ? paperInput.filename : "",
          paperBytes: dPaperBuf,
          slidesFilename: slidesInput ? slidesInput.filename : "",
          slidesBytes: dSlidesBuf,
          minutes,
        },
        dTransfer
      );

      $("#practiceResults").hidden = false;
      const summary = $("#practiceSummary");
      summary.innerHTML = "";
      if (slidesRes) {
        const blocks = slidesRes.findings.filter((f) => f.severity === "BLOCK").length;
        const warns = slidesRes.findings.length - blocks;
        if (!slidesRes.findings.length) {
          summary.insertAdjacentHTML("beforeend", '<span class="pill ok">簡報配時沒抓到問題</span>');
        } else {
          if (blocks) summary.insertAdjacentHTML("beforeend", `<span class="pill block">簡報需修正 ${blocks}</span>`);
          if (warns) summary.insertAdjacentHTML("beforeend", `<span class="pill warn">簡報提醒 ${warns}</span>`);
        }
      }
      summary.insertAdjacentHTML("beforeend", `<span class="pill ok">已抽出 Q1–Q5 考點</span>`);

      renderSlideResults(slidesRes, minutes);
      renderDrillResults(drillRes);
      $(`.psubtab[data-psub="${slidesRes ? "slides" : "drill"}"]`).click();
      status.textContent = `完成（${((performance.now() - t0) / 1000).toFixed(1)} 秒）`;
    } catch (err) {
      status.innerHTML = "";
      const span = document.createElement("span");
      span.className = "error";
      span.textContent = friendlyError(err.message);
      status.appendChild(span);
    } finally {
      btn.disabled = false;
    }
  });

  $("#loadSamplePractice").addEventListener("click", () => {
    slidesFileInput.value = "";
    $("#clearSlidesFile").hidden = true;
    slidesPaste.disabled = false;
    slidesPaste.value = SAMPLE_SLIDES;
    if (!fileInput.files.length && !paste.value.trim()) {
      paste.value = SAMPLE_REPORT;
      updatePaperReuseHint();
    }
    $("#reuseCheckPaper").checked = true;
    talkMinutesInput.value = "20";
    syncMinutePresets(20);
    renderStageConfig();
    $("#runPractice").click();
  });

  // ---------------------------------------------------------------- stage timer
  function buildStages(minutes) {
    const totalSec = Math.max(60, Math.round(minutes * 60));
    const specs = [
      ["1. 開場架構", 0.0, 0.1],
      ["2. 背景沿革", 0.1, 0.25],
      ["3. 核心分析", 0.25, 0.75],
      ["4. 結論建議", 0.75, 0.9],
      ["5. 安全緩衝", 0.9, 1.0],
    ];
    return specs.map(([name, sFrac, eFrac]) => ({
      name,
      startSec: Math.round(totalSec * sFrac),
      endSec: Math.round(totalSec * eFrac),
    }));
  }

  function formatMMSS(sec) {
    const neg = sec < 0;
    const abs = Math.abs(Math.floor(sec));
    const m = String(Math.floor(abs / 60)).padStart(2, "0");
    const s = String(abs % 60).padStart(2, "0");
    return `${neg ? "-" : ""}${m}:${s}`;
  }

  function playGentleBeep(freq = 660) {
    if (!$("#timerBeep").checked) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.2);
    } catch (_) { /* ignore audio restrictions */ }
  }

  let timerRunning = false;
  let timerStartMs = 0;
  let timerElapsedMs = 0;
  let timerId = null;
  let lastStageIdx = -1;
  let warned3Min = false;

  function stageIndexFor(elapsedSec, stages) {
    for (let i = 0; i < stages.length; i++) {
      if (elapsedSec < stages[i].endSec) return i;
    }
    return stages.length;
  }

  function renderStageConfig() {
    const mins = currentTalkMinutes();
    const stages = buildStages(mins);
    const box = $("#timerStages");
    box.innerHTML = "";
    stages.forEach((st, idx) => {
      const div = document.createElement("div");
      div.className = "timer-stage";
      div.dataset.idx = String(idx);
      const name = document.createElement("span");
      name.className = "timer-stage-name";
      name.textContent = st.name;
      const range = document.createElement("span");
      range.className = "timer-stage-range";
      range.textContent = `${formatMMSS(st.startSec)}–${formatMMSS(st.endSec)}`;
      div.append(name, range);
      box.appendChild(div);
    });
    updateTimerDisplay();
  }

  function updateTimerDisplay() {
    const mins = currentTalkMinutes();
    const totalSec = Math.max(60, mins * 60);
    const stages = buildStages(mins);
    const nowElapsedMs = timerRunning ? timerElapsedMs + (performance.now() - timerStartMs) : timerElapsedMs;
    const elapsedSec = nowElapsedMs / 1000;
    const remainingSec = totalSec - elapsedSec;

    const disp = $("#timerDisplay");
    const countdown = $("#timerCountdown").checked;
    disp.textContent = countdown ? formatMMSS(remainingSec) : formatMMSS(elapsedSec);

    const fill = $("#timerBarFill");
    const pct = Math.min(100, (elapsedSec / totalSec) * 100);
    fill.style.width = `${pct.toFixed(1)}%`;

    const isOver = elapsedSec >= totalSec;
    const isLast3Min = !isOver && totalSec >= 300 && remainingSec <= 180 && elapsedSec > 0;
    disp.classList.toggle("over", isOver);
    disp.classList.toggle("warn", isLast3Min);
    fill.classList.toggle("over", isOver);
    fill.classList.toggle("warn", isLast3Min);

    const alertEl = $("#timerAlert");
    if (isOver) {
      alertEl.hidden = false;
      alertEl.className = "timer-alert over";
      alertEl.textContent = "已超過預計報告時間，請立即收束結論。";
    } else if (isLast3Min) {
      alertEl.hidden = false;
      alertEl.className = "timer-alert";
      alertEl.textContent = "剩餘不到 3 分鐘：建議跳過次要案例頁，直接切入研究結果與結論。";
      if (!warned3Min && timerRunning) {
        warned3Min = true;
        playGentleBeep(880);
      }
    } else {
      alertEl.hidden = true;
    }

    const idx = elapsedSec === 0 && !timerRunning ? -1 : stageIndexFor(elapsedSec, stages);
    const labelEl = $("#timerStageLabel");
    if (idx === -1) {
      labelEl.className = "pill ok";
      labelEl.textContent = "準備開始";
    } else if (idx >= stages.length) {
      labelEl.className = "pill block";
      labelEl.textContent = "已超時";
    } else {
      labelEl.className = idx === 4 ? "pill warn" : "pill ok";
      labelEl.textContent = stages[idx].name;
    }

    if (timerRunning && idx !== lastStageIdx && lastStageIdx !== -1) {
      playGentleBeep(idx >= stages.length ? 520 : 660);
    }
    if (timerRunning) lastStageIdx = idx;

    $$("#timerStages .timer-stage").forEach((el, i) => {
      el.classList.toggle("current", i === idx);
      el.classList.toggle("done", idx !== -1 && i < idx);
    });
  }

  $("#timerToggle").addEventListener("click", () => {
    if (!timerRunning) {
      timerRunning = true;
      timerStartMs = performance.now();
      $("#timerToggle").textContent = "暫停";
      $("#timerLap").disabled = false;
      updateTimerDisplay();
      timerId = setInterval(updateTimerDisplay, 250);
    } else {
      timerElapsedMs += performance.now() - timerStartMs;
      timerRunning = false;
      clearInterval(timerId);
      timerId = null;
      $("#timerToggle").textContent = "繼續計時";
      updateTimerDisplay();
    }
  });

  $("#timerLap").addEventListener("click", () => {
    const mins = currentTalkMinutes();
    const stages = buildStages(mins);
    const nowElapsedSec = (timerRunning ? timerElapsedMs + (performance.now() - timerStartMs) : timerElapsedMs) / 1000;
    const idx = stageIndexFor(nowElapsedSec, stages);
    const stageName = idx < stages.length ? stages[idx].name : "超時區段";
    const laps = $("#timerLaps");
    laps.hidden = false;
    const li = document.createElement("li");
    li.textContent = `第 ${laps.children.length + 1} 次換段：${formatMMSS(nowElapsedSec)}（當時進度：${stageName}）`;
    laps.appendChild(li);
  });

  $("#timerReset").addEventListener("click", () => {
    timerRunning = false;
    timerElapsedMs = 0;
    lastStageIdx = -1;
    warned3Min = false;
    clearInterval(timerId);
    timerId = null;
    $("#timerToggle").textContent = "開始計時";
    $("#timerLap").disabled = true;
    $("#timerLaps").innerHTML = "";
    $("#timerLaps").hidden = true;
    updateTimerDisplay();
  });
  $("#timerCountdown").addEventListener("change", updateTimerDisplay);

  renderStageConfig();
})();
