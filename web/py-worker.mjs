// Runs the workbench Python service (FastAPI) inside Pyodide. Projects are kept in the
// browser's IndexedDB, so they survive a reload on the same computer and browser.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const base = new URL(".", import.meta.url).href;
let wb = null;
let py = null;
let chain = Promise.resolve();
let persistent = false;

const status = (text) => postMessage({ type: "status", text });

// Write changes to IndexedDB before answering, so a save the UI has seen survives a reload.
function persist() {
  if (!persistent) return Promise.resolve();
  return new Promise((res) => py.FS.syncfs(false, (e) => { if (e) console.warn("Saving projects failed", e); res(); }));
}

async function boot() {
  status("Loading Python (WebAssembly)…");
  const manifest = await (await fetch(base + "manifest.json")).json();
  // Archives (standard library, wheels, the workbench package) ship base64-encoded in one JSON
  // file, so any static host, including ones that only serve web file types, can serve them.
  const bundle = await (await fetch(base + manifest.bundle)).json();
  const bytes = (name) => Uint8Array.from(atob(bundle[name]), (c) => c.charCodeAt(0));
  const stdLibURL = URL.createObjectURL(new Blob([bytes("python_stdlib.zip")], { type: "application/zip" }));
  py = await loadPyodide({ indexURL: base + "pyodide/", stdLibURL });
  const sp = py.runPython("import sysconfig; sysconfig.get_paths()['purelib']");
  status("Loading the workbench service…");
  for (const w of manifest.wheels) py.unpackArchive(bytes(w), "wheel", { extractDir: sp });
  py.unpackArchive(bytes("workbench.zip"), "zip", { extractDir: sp });
  py.FS.mkdirTree("/data");
  try {
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
    await new Promise((res) => py.FS.syncfs(true, (e) => { if (e) console.warn("Loading saved projects failed", e); res(); }));
    persistent = true;
  } catch (e) {
    console.warn("IndexedDB is not available; projects last until the tab is closed.", e);
  }
  py.runPython("import os; os.environ['MWB_DATA'] = '/data'");
  wb = py.pyimport("wbweb");
  wb.set_engine(manifest.engine.version, JSON.stringify(manifest.engine.build));
  status("ready");
}

const booted = boot().catch((e) => { postMessage({ type: "fatal", text: String(e && e.message || e) }); throw e; });

async function request(m) {
  await booted;
  const r = await wb.handle(m.method, m.url, JSON.stringify(m.headers), new Uint8Array(m.body || new ArrayBuffer(0)));
  const o = r.toJs({ dict_converter: Object.fromEntries });
  r.destroy();
  const body = o.body instanceof Uint8Array ? o.body : new Uint8Array(o.body);
  const jobs = JSON.parse(wb.take_jobs());
  if (m.method !== "GET" && m.method !== "HEAD") await persist();
  return { status: o.status, headers: o.headers, body: body.buffer.slice(body.byteOffset, body.byteOffset + body.byteLength), jobs };
}

onmessage = (ev) => {
  const m = ev.data;
  chain = chain.then(async () => {
    try {
      if (m.type === "request") {
        const r = await request(m);
        postMessage({ type: "response", id: m.id, ...r }, [r.body]);
      } else if (m.type === "finish") {
        await booted;
        wb.finish_job(m.job, JSON.stringify(m.result));
        await persist();
      }
    } catch (e) {
      const text = new TextEncoder().encode(JSON.stringify({ detail: "Browser runtime error: " + String(e && e.message || e) }));
      if (m.type === "request") postMessage({ type: "response", id: m.id, status: 500, headers: [["content-type", "application/json"]], body: text.buffer, jobs: [] }, [text.buffer]);
      console.error(e);
    }
  });
};
