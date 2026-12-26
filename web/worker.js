/* Runs verify_report.py inside Pyodide, off the main thread.
 * Nothing in this worker makes network requests except loading Pyodide,
 * verify_report.py / bridge.py (same origin) and, only for PDF files, pypdf.
 */
const DEFAULT_PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

let ready = null;
let pdfReady = null;

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function init(base) {
  const indexURL = base || DEFAULT_PYODIDE_BASE;
  let loadPyodide;
  try {
    // Pyodide 0.28+/314 requires a module worker (see app.js `type: "module"`).
    ({ loadPyodide } = await import(`${indexURL}pyodide.mjs`));
  } catch (e) {
    throw new Error(`PYODIDE_LOAD_FAILED: ${e && e.message}`);
  }
  const py = await loadPyodide({ indexURL });
  const [scriptText, bridgeText] = await Promise.all([
    fetch("verify_report.py").then((r) => {
      if (!r.ok) throw new Error("無法載入檢查程式（verify_report.py）");
      return r.text();
    }),
    fetch("bridge.py").then((r) => r.text()),
  ]);
  py.FS.mkdirTree("/app");
  py.FS.writeFile("/app/verify_report.py", scriptText);
  py.FS.writeFile("/app/bridge.py", bridgeText);
  py.runPython("import sys; sys.path.insert(0, '/app')");
  const bridge = py.pyimport("bridge");
  const version = (await sha256Hex(scriptText)).slice(0, 12);
  return { py, bridge, version };
}

async function ensurePdf(py) {
  if (!pdfReady) {
    pdfReady = (async () => {
      await py.loadPackage("micropip");
      const micropip = py.pyimport("micropip");
      await micropip.install("pypdf");
    })();
  }
  return pdfReady;
}

let pyodideBase = null;

async function writeTemp(py, stem, filename, bytes) {
  const ext = (filename.match(/\.[^.]+$/) || [".txt"])[0].toLowerCase();
  if (ext === ".pdf") await ensurePdf(py);
  const path = `/tmp/${stem}${ext}`;
  py.FS.writeFile(path, new Uint8Array(bytes));
  return path;
}

function safeUnlink(py, path) {
  if (!path) return;
  try { py.FS.unlink(path); } catch (_) { /* already gone */ }
}

self.onmessage = async (event) => {
  const { id, type, payload } = event.data;
  try {
    if (type === "init" && payload && payload.pyodideBase) pyodideBase = payload.pyodideBase;
    if (!ready) {
      ready = init(pyodideBase);
      ready.catch(() => { ready = null; }); // allow a retry on the next click
    }
    const { py, bridge, version } = await ready;
    if (type === "init") {
      self.postMessage({ id, ok: true, result: { version } });
      return;
    }
    if (type === "check") {
      const { filename, bytes, profile, readableLangs, ignore } = payload;
      const path = await writeTemp(py, "input", filename, bytes);
      try {
        const out = bridge.run_check(path, profile, readableLangs, ignore);
        self.postMessage({ id, ok: true, result: { ...JSON.parse(out), version } });
      } finally {
        safeUnlink(py, path);
      }
      return;
    }
    if (type === "slides") {
      const { slidesFilename, slidesBytes, minutes, paperFilename, paperBytes, ignore } = payload;
      let slidesPath = "";
      let paperPath = "";
      try {
        slidesPath = await writeTemp(py, "slides", slidesFilename, slidesBytes);
        if (paperFilename && paperBytes) {
          paperPath = await writeTemp(py, "paper", paperFilename, paperBytes);
        }
        const out = bridge.run_slides(slidesPath, Number(minutes) || 20, paperPath, ignore || "");
        self.postMessage({ id, ok: true, result: { ...JSON.parse(out), version } });
      } finally {
        safeUnlink(py, slidesPath);
        safeUnlink(py, paperPath);
      }
      return;
    }
    if (type === "drill") {
      const { paperFilename, paperBytes, slidesFilename, slidesBytes, minutes } = payload;
      let paperPath = "";
      let slidesPath = "";
      try {
        if (paperFilename && paperBytes) {
          paperPath = await writeTemp(py, "drill_paper", paperFilename, paperBytes);
        }
        if (slidesFilename && slidesBytes) {
          slidesPath = await writeTemp(py, "drill_slides", slidesFilename, slidesBytes);
        }
        const out = bridge.run_drill(paperPath, slidesPath, Number(minutes) || 20);
        self.postMessage({ id, ok: true, result: { ...JSON.parse(out), version } });
      } finally {
        safeUnlink(py, paperPath);
        safeUnlink(py, slidesPath);
      }
      return;
    }
    throw new Error(`unknown message type: ${type}`);
  } catch (err) {
    const msg = String(err && err.message ? err.message : err);
    // Python tracebacks are long; keep the last line for the UI.
    const lines = msg.trim().split("\n");
    self.postMessage({ id, ok: false, error: lines[lines.length - 1] });
  }
};
