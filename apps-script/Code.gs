/**
 * Google Apps Script receiver for the report self-check website.
 * Bound to a Google Sheet; appends validated feedback rows.
 * Setup: see apps-script/README.md.
 * The annotation below limits the OAuth scope to this one spreadsheet.
 * @OnlyCurrentDoc
 */

const SHEETS = {
  rating: {
    name: "ratings",
    header: ["received_at", "session", "script_version", "finding_key", "rule_id", "severity",
             "location", "message", "verdict", "profile", "readable_langs", "excerpt", "note"],
  },
  missed: {
    name: "missed",
    header: ["received_at", "session", "script_version", "category", "profile", "text", "note"],
  },
};

const LIMITS = { short: 80, location: 200, message: 400, excerpt: 500, note: 300, text: 1500 };
const VERDICTS = ["TP", "BORDERLINE", "FP", ""];
const PROFILES = ["law", "law-irac", "social"];
const CATEGORIES = ["R1", "R2", "R3", "R4", "R6", "R7", "R8", "R9", "OTHER"];
const MAX_PER_SESSION_PER_HOUR = 300;
const MAX_BODY_BYTES = 8000;

function doPost(e) {
  try {
    const raw = (e && e.postData && e.postData.contents) || "";
    if (raw.length > MAX_BODY_BYTES) return reply_("too large");
    const data = JSON.parse(raw);
    if (data.v !== 1) return reply_("bad version");
    if (data.hp) return reply_("ok"); // honeypot filled: silently drop bots

    const session = clip_(data.session, LIMITS.short);
    if (!/^[A-Za-z0-9-]{6,80}$/.test(session)) return reply_("bad session");
    if (!rateOk_(session)) return reply_("rate limited");

    const version = clip_(data.script_version, 20);
    const now = new Date();
    let row, kind;

    if (data.type === "rating") {
      const verdict = clip_(data.verdict, 20);
      const ruleId = clip_(data.rule_id, 10);
      const profile = clip_(data.profile, 20);
      if (VERDICTS.indexOf(verdict) < 0) return reply_("bad verdict");
      if (!/^R\d[A-Z]?$/.test(ruleId)) return reply_("bad rule");
      if (PROFILES.indexOf(profile) < 0) return reply_("bad profile");
      kind = "rating";
      row = [now, session, version, clip_(data.finding_key, LIMITS.location), ruleId,
             clip_(data.severity, 10), clip_(data.location, LIMITS.location),
             clip_(data.message, LIMITS.message), verdict, profile,
             clip_(data.readable_langs, 40), clip_(data.excerpt, LIMITS.excerpt),
             clip_(data.note, LIMITS.note)];
    } else if (data.type === "missed") {
      const category = clip_(data.category, 10);
      const profile = clip_(data.profile, 20);
      const text = clip_(data.text, LIMITS.text);
      if (CATEGORIES.indexOf(category) < 0) return reply_("bad category");
      if (PROFILES.indexOf(profile) < 0) return reply_("bad profile");
      if (text.length < 10) return reply_("too short");
      kind = "missed";
      row = [now, session, version, category, profile, text, clip_(data.note, LIMITS.note)];
    } else {
      return reply_("bad type");
    }

    const lock = LockService.getScriptLock();
    lock.waitLock(5000);
    try {
      sheet_(kind).appendRow(row.map(safeCell_));
    } finally {
      lock.releaseLock();
    }
    return reply_("ok");
  } catch (err) {
    return reply_("error");
  }
}

function doGet() {
  return reply_("feedback receiver is running");
}

function sheet_(kind) {
  const spec = SHEETS[kind];
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(spec.name);
  if (!sh) {
    sh = ss.insertSheet(spec.name);
    sh.appendRow(spec.header);
    sh.setFrozenRows(1);
  }
  return sh;
}

function rateOk_(session) {
  const cache = CacheService.getScriptCache();
  const key = "s:" + session;
  const n = Number(cache.get(key) || 0) + 1;
  cache.put(key, String(n), 3600);
  return n <= MAX_PER_SESSION_PER_HOUR;
}

function clip_(value, max) {
  return String(value == null ? "" : value).slice(0, max);
}

// Prevent spreadsheet formula injection from user-supplied text.
function safeCell_(value) {
  if (typeof value === "string" && /^[=+\-@\t\r]/.test(value)) return "'" + value;
  return value;
}

function reply_(msg) {
  return ContentService.createTextOutput(msg).setMimeType(ContentService.MimeType.TEXT);
}
