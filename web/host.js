// Browser edition of the Microelectronics Workbench.
// The UI talks to "/api/..." as usual; this script answers those requests in the page:
// the Python service runs in a Pyodide worker and ngspice runs as WebAssembly in another.
(function () {
  "use strict";
  var RUNTIME = new URL(".", document.currentScript.src).href;
  var nativeFetch = window.fetch.bind(window);
  var nextId = 1;
  var waiting = new Map();
  var overlay = null;
  var ready = false;
  var failed = null;
  var readyWaiters = [];

  function showOverlay(text, isError) {
    if (!document.body) { document.addEventListener("DOMContentLoaded", function () { showOverlay(text, isError); }); return; }
    if (!overlay) {
      overlay = document.createElement("div");
      overlay.setAttribute("role", "status");
      overlay.style.cssText = "position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;" +
        "background:rgba(250,250,252,.96);font:15px system-ui,sans-serif;color:#1d2433;text-align:center;padding:24px";
      document.body.appendChild(overlay);
    }
    overlay.innerHTML = "";
    var box = document.createElement("div");
    box.style.maxWidth = "520px";
    var h = document.createElement("div");
    h.style.cssText = "font-size:18px;font-weight:600;margin-bottom:8px";
    h.textContent = isError ? "The workbench could not start in this browser" : "Starting the workbench in your browser";
    var p = document.createElement("div");
    p.textContent = text;
    var s = document.createElement("div");
    s.style.cssText = "margin-top:12px;font-size:13px;color:#5b6478";
    s.textContent = isError
      ? "Try a current Chrome, Edge, Firefox or Safari. You can also run the full version in GitHub Codespaces (see the repository README)."
      : "Everything runs on this computer: Python and ngspice as WebAssembly. The first visit downloads about 40 MB; later visits load from the browser cache.";
    box.appendChild(h); box.appendChild(p); box.appendChild(s);
    overlay.appendChild(box);
  }
  function hideOverlay() { if (overlay) { overlay.remove(); overlay = null; } }

  showOverlay("Loading…");
  var py = new Worker(RUNTIME + "py-worker.mjs", { type: "module" });
  var spice = null;
  var spiceTimers = new Map();

  function startSpice() {
    spice = new Worker(RUNTIME + "spice-worker.mjs", { type: "module" });
    spice.onmessage = function (ev) {
      var t = spiceTimers.get(ev.data.job);
      if (t) { clearTimeout(t); spiceTimers.delete(ev.data.job); }
      py.postMessage({ type: "finish", job: ev.data.job, result: ev.data.result });
    };
  }
  startSpice();

  function runJobs(jobs) {
    (jobs || []).forEach(function (j) {
      // A hung or crashed engine is replaced; the run is reported as timed out.
      spiceTimers.set(j.id, setTimeout(function () {
        spiceTimers.delete(j.id);
        spice.terminate();
        startSpice();
        py.postMessage({ type: "finish", job: j.id, result: { exit_code: null, error: "ngspice (WebAssembly) did not finish within 120 s and was restarted.", log: "" } });
      }, 120000));
      spice.postMessage({ job: j.id, deck: j.deck });
    });
  }

  py.onmessage = function (ev) {
    var m = ev.data;
    if (m.type === "status") {
      if (m.text === "ready") {
        ready = true; hideOverlay();
        readyWaiters.splice(0).forEach(function (f) { f(); });
      } else showOverlay(m.text);
    } else if (m.type === "fatal") {
      failed = m.text; showOverlay(m.text, true);
      readyWaiters.splice(0).forEach(function (f) { f(); });
    } else if (m.type === "response") {
      var w = waiting.get(m.id);
      waiting.delete(m.id);
      runJobs(m.jobs);
      if (w) w(m);
    }
  };
  py.onerror = function (e) { failed = e.message || "worker error"; showOverlay(failed, true); };

  function isApi(url) {
    try {
      var u = new URL(url, location.href);
      return u.origin === location.origin && u.pathname.indexOf("/api/") === 0 ? u : null;
    } catch (e) { return null; }
  }

  async function apiFetch(req) {
    if (!ready && !failed) await new Promise(function (r) { readyWaiters.push(r); });
    if (failed) throw new TypeError("Workbench runtime failed: " + failed);
    var u = new URL(req.url);
    var body = req.method === "GET" || req.method === "HEAD" ? new ArrayBuffer(0) : await req.arrayBuffer();
    var headers = [];
    req.headers.forEach(function (v, k) { headers.push([k, v]); });
    var id = nextId++;
    var m = await new Promise(function (resolve) {
      waiting.set(id, resolve);
      py.postMessage({ type: "request", id: id, method: req.method, url: u.pathname + u.search, headers: headers, body: body }, [body]);
    });
    var nullBody = m.status === 204 || m.status === 304 || req.method === "HEAD";
    return new Response(nullBody ? null : m.body, { status: m.status, headers: m.headers });
  }

  window.fetch = function (input, init) {
    var url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (isApi(url)) {
      var req = new Request(new URL(url, location.href).href, init || (typeof input === "object" && !(input instanceof URL) ? input : undefined));
      return apiFetch(req);
    }
    return nativeFetch(input, init);
  };

  // Links and new windows that point at the API (downloads, reports) are answered here too.
  async function openApi(u, target, preopened) {
    var res = await apiFetch(new Request(u.href));
    var blob = await res.blob();
    var cd = res.headers.get("content-disposition") || "";
    var name = (/filename="?([^";]+)"?/.exec(cd) || [])[1];
    var href = URL.createObjectURL(blob);
    if (name && !preopened) {
      var a = document.createElement("a");
      a.href = href; a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
    } else if (preopened) {
      preopened.location.href = href;
    } else if (target === "_blank") {
      window.open(href, "_blank");
    } else {
      var a2 = document.createElement("a");
      a2.href = href; a2.download = u.pathname.split("/").pop() || "download";
      document.body.appendChild(a2); a2.click(); a2.remove();
    }
    setTimeout(function () { URL.revokeObjectURL(href); }, 60000);
  }

  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button !== 0) return;
    var a = e.target && e.target.closest && e.target.closest("a[href]");
    if (!a || a.hasAttribute("download")) return;
    var u = isApi(a.getAttribute("href"));
    if (!u) return;
    e.preventDefault();
    var pre = a.target === "_blank" ? window.open("", "_blank") : null;
    openApi(u, a.target, pre).catch(function (err) { if (pre) pre.close(); alert("Download failed: " + err.message); });
  }, true);

  var nativeOpen = window.open.bind(window);
  window.open = function (url, target, features) {
    var u = url && isApi(String(url));
    if (!u) return nativeOpen(url, target, features);
    var w = nativeOpen("", target || "_blank", features);
    openApi(u, "_blank", w).catch(function () { if (w) w.close(); });
    return w;
  };
})();
