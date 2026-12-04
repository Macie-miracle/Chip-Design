// Library screen: routes between the catalog, product pages, Copy to Project and hardware projects.
// Hash routes: #/library, #/library/p/<pid>/<sku>/<tab>, #/library/projects, #/library/hw/<hid>/<tab>.
import { useCallback, useEffect, useState } from "react";
import { hw, type CatalogResp, type Part } from "./api";
import { Catalog } from "./Catalog";
import { CopyDialog, ProductPage } from "./Product";
import { ProjectList, ProjectPage } from "./Project";

type Route = { kind: "catalog" } | { kind: "product"; pid: string; sku: string | null; tab: string }
  | { kind: "projects" } | { kind: "project"; hid: string; tab: string };

export function parseLibraryHash(h: string): Route {
  const parts = h.replace(/^#\/library\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "p" && parts[1]) {
    return parts.length >= 4 ? { kind: "product", pid: parts[1], sku: parts[2], tab: parts[3] }
      : { kind: "product", pid: parts[1], sku: null, tab: parts[2] || "overview" };
  }
  if (parts[0] === "projects") return { kind: "projects" };
  if (parts[0] === "hw" && parts[1]) return { kind: "project", hid: parts[1], tab: parts[2] || "configure" };
  return { kind: "catalog" };
}

function toHash(r: Route): string {
  const e = encodeURIComponent;
  switch (r.kind) {
    case "product": return r.sku ? `#/library/p/${e(r.pid)}/${e(r.sku)}/${r.tab}` : `#/library/p/${e(r.pid)}/${r.tab}`;
    case "projects": return "#/library/projects";
    case "project": return `#/library/hw/${e(r.hid)}/${r.tab}`;
    default: return "#/library";
  }
}

export function Library() {
  const [route, setRoute] = useState<Route>(() => parseLibraryHash(location.hash));
  const [cat, setCat] = useState<CatalogResp | null>(null);
  const [parts, setParts] = useState<Record<string, Part>>({});
  const [copy, setCopy] = useState<{ pid: string; sku: string; scope: string; items: string[] } | null>(null);
  const [err, setErr] = useState("");

  const reload = useCallback(() => {
    hw.catalog().then(setCat).catch((e) => setErr(e.message));
  }, []);
  useEffect(() => {
    reload();
    hw.parts().then((r) => setParts(Object.fromEntries(r.parts.map((p) => [p.id, p])))).catch((e) => setErr(e.message));
  }, [reload]);
  useEffect(() => {
    const on = () => { if (location.hash.startsWith("#/library")) setRoute(parseLibraryHash(location.hash)); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const go = (r: Route) => {
    const h = toHash(r);
    if (location.hash !== h) history.pushState(null, "", h);
    setRoute(r);
    window.scrollTo?.(0, 0);
  };

  if (err) return <div className="screen"><p className="card error">Cannot load the Library: {err}</p></div>;
  if (!cat) return <div className="screen"><p className="card muted">Loading the Library…</p></div>;

  const inProjects = route.kind === "projects" || route.kind === "project";
  return (
    <div className="lib">
      <div className="subtabs" role="tablist" aria-label="Library sections">
        <button role="tab" aria-selected={!inProjects} className={!inProjects ? "on" : ""} onClick={() => go({ kind: "catalog" })}
          data-testid="lib-tab-catalog">Catalog</button>
        <button role="tab" aria-selected={inProjects} className={inProjects ? "on" : ""} onClick={() => go({ kind: "projects" })}
          data-testid="lib-tab-projects">Hardware projects</button>
      </div>
      {route.kind === "catalog" ? (
        <Catalog cat={cat} reload={reload} open={(pid) => go({ kind: "product", pid, sku: null, tab: "overview" })} />
      ) : route.kind === "product" ? (
        <ProductPage key={route.pid} pid={route.pid} sku={route.sku} tab={route.tab} cat={cat} parts={parts} startCopy={setCopy}
          nav={(pid, sku, tab) => go(pid ? { kind: "product", pid, sku, tab: tab || "overview" } : { kind: "catalog" })} />
      ) : route.kind === "projects" ? (
        <ProjectList open={(hid) => go({ kind: "project", hid, tab: "configure" })} />
      ) : (
        <ProjectPage key={route.hid} hid={route.hid} tab={route.tab} cat={cat} parts={parts}
          nav={(tab) => go(tab === "__projects" ? { kind: "projects" } : { kind: "project", hid: route.hid, tab })} />
      )}
      {copy && <CopyDialog opts={copy} cat={cat} close={() => setCopy(null)}
        created={(hid) => { setCopy(null); go({ kind: "project", hid, tab: "configure" }); }} />}
    </div>
  );
}
