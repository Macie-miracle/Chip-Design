// Library catalog: search, filters, table and card views, and administrator additions / bulk import.
import { useMemo, useState } from "react";
import { hw, type CatalogResp, type Summary } from "./api";

const ASSET_KEYS = ["assembly", "drawings", "schematics", "calculations", "bom"];

export function Catalog({ cat, open, reload }: { cat: CatalogResp; open: (pid: string) => void; reload: () => void }) {
  const [q, setQ] = useState("");
  const [view, setView] = useState<"table" | "cards">(() => {
    try { return (localStorage.getItem("mwb-lib-view") as "table" | "cards") || "table"; } catch { return "table"; }
  });
  const [f, setF] = useState({ brand: "", category: "", year: "", region: "", flagship: "", assets: "", status: "" });
  const [admin, setAdmin] = useState(false);
  const catLabel = Object.fromEntries(cat.categories.map((c) => [c.id, c.label]));
  const years = Array.from(new Set(cat.products.map((p) => p.release_year))).sort((a, b) => b - a);
  const regions = Array.from(new Set(cat.products.flatMap((p) => p.regions))).sort();
  const brands = Array.from(new Set(cat.products.map((p) => p.brand))).sort();
  const rows = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    return cat.products.filter((p) =>
      terms.every((t) => p.search.includes(t)) &&
      (!f.brand || p.brand === f.brand) && (!f.category || p.category === f.category) &&
      (!f.year || String(p.release_year) === f.year) && (!f.region || p.regions.includes(f.region)) &&
      (!f.status || p.status === f.status) &&
      (!f.flagship || (f.flagship === "yes" ? p.flagship : !p.flagship)) &&
      (!f.assets || (f.assets === "any" ? p.asset_count > 0 : f.assets === "none" ? p.asset_count === 0 : p.assets[f.assets])));
  }, [cat, q, f]);
  const setView2 = (v: "table" | "cards") => { setView(v); try { localStorage.setItem("mwb-lib-view", v); } catch { /* ignore */ } };
  const sel = (key: keyof typeof f, label: string, opts: [string, string][]) => (
    <label>{label}<select value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })} data-testid={`filter-${key}`}>
      <option value="">All</option>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
  );
  return (
    <div className="lib-catalog">
      <div className="card">
        <div className="row-between">
          <h2>Engineering Library</h2>
          <div className="actions">
            <button className={view === "table" ? "on" : ""} onClick={() => setView2("table")}>Table</button>
            <button className={view === "cards" ? "on" : ""} onClick={() => setView2("cards")} data-testid="view-cards">Cards</button>
            <button onClick={() => setAdmin(!admin)} data-testid="admin-toggle">{admin ? "Close admin" : "Add or import"}</button>
          </div>
        </div>
        <p className="muted small">Browse → Inspect → Copy to Project → Customize → Validate → Release. Catalog {cat.version}:
          {" "}{cat.products.length} products, {cat.products.reduce((a, p) => a + p.sku_count, 0)} SKUs. Specifications are marked
          {" "}<i>Estimated</i> until verified against manufacturer data; engineering assets for commercial products are Reference Concepts.</p>
        <input className="search" placeholder="Search brand, model, SKU, CPU, GPU, architecture, part number or asset (e.g. “5090 thermal”)"
          value={q} onChange={(e) => setQ(e.target.value)} data-testid="lib-search" />
        <div className="row filters">
          {sel("brand", "Brand", brands.map((b) => [b, b]))}
          {sel("category", "Category", cat.categories.map((c) => [c.id, c.label]))}
          {sel("year", "Release year", years.map((y) => [String(y), String(y)]))}
          {sel("region", "Region", regions.map((r) => [r, r]))}
          {sel("flagship", "Flagship", [["yes", "Flagship only"], ["no", "Not flagship"]])}
          {sel("status", "Status", cat.statuses.map((s) => [s, s]))}
          {sel("assets", "Assets", [["any", "Has engineering assets"], ["none", "Catalog record only"],
            ...ASSET_KEYS.map((k) => [k, `Has ${cat.asset_labels[k]}`] as [string, string])])}
        </div>
      </div>
      {admin && <Admin cat={cat} reload={reload} />}
      <div className="card">
        <p className="muted small" data-testid="lib-count">{rows.length} of {cat.products.length} products</p>
        {view === "table" ? (
          <table className="table lib-table" data-testid="lib-table">
            <thead><tr><th>Brand</th><th>Model</th><th>Category</th><th>Generation</th><th>Year</th><th>Status</th><th>SKUs</th>
              <th>CPU / GPU</th><th>Assets</th></tr></thead>
            <tbody>{rows.map((p) => (
              <tr key={p.id} onClick={() => open(p.id)} style={{ cursor: "pointer" }} data-testid={`row-${p.id}`}>
                <td>{p.brand}</td><td><b>{p.model}</b>{p.flagship && <span className="tag">Flagship</span>}</td>
                <td>{catLabel[p.category]}</td><td>{p.generation}</td><td>{p.release_year}</td>
                <td><span className={`badge st-${p.status.replace(/\s/g, "")}`}>{p.status}</span></td>
                <td>{p.sku_count}</td><td className="small">{[...p.cpus, ...p.gpus].join(" · ") || p.headline}</td>
                <td><AssetDots s={p} labels={cat.asset_labels} /></td></tr>))}</tbody>
          </table>
        ) : (
          <div className="cards" data-testid="lib-cards">{rows.map((p) => (
            <button key={p.id} className="pcard" onClick={() => open(p.id)} data-testid={`card-${p.id}`}>
              <div className="muted small">{p.brand} · {catLabel[p.category]}</div>
              <div className="pcard-title">{p.model} {p.flagship && <span className="tag">Flagship</span>}</div>
              <div className="small">{p.generation} · {p.release_year}</div>
              <div className="small muted">{p.headline}</div>
              <div className="pcard-foot"><span className={`badge st-${p.status.replace(/\s/g, "")}`}>{p.status}</span>
                <span className="small">{p.sku_count} SKU{p.sku_count === 1 ? "" : "s"}</span><AssetDots s={p} labels={cat.asset_labels} /></div>
            </button>))}</div>
        )}
      </div>
    </div>
  );
}

function AssetDots({ s, labels }: { s: Summary; labels: Record<string, string> }) {
  return <span className="dots" title={ASSET_KEYS.map((k) => `${labels[k]}: ${s.assets[k] ? "available" : "needs reference data"}`).join("\n")}>
    {ASSET_KEYS.map((k) => <i key={k} className={s.assets[k] ? "on" : ""} />)}</span>;
}

function Admin({ cat, reload }: { cat: CatalogResp; reload: () => void }) {
  const [brand, setBrand] = useState({ name: "", kind: "Laptop and workstation" });
  const [p, setP] = useState({ brand: "", category: "gaming-laptop", family: "", model: "", generation: "", release_year: "2026",
    status: "Announced", flagship: false, model_code: "", sku_id: "", sku_name: "", region: "Global" });
  const [imp, setImp] = useState({ format: "csv", payload: "brand,category,family,model,generation,release_year,status,flagship,sku_id,sku_name,region,specs\n" });
  const [msg, setMsg] = useState("");
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg(ok); reload(); } catch (e) { setMsg(`Error: ${(e as Error).message}`); }
  };
  return (
    <div className="card admin">
      <h3>Administrator: add records</h3>
      <p className="muted small">New records start as catalog entries without engineering files; the Library shows which assets still need reference data.</p>
      {msg && <p className={msg.startsWith("Error") ? "error" : "ok"} data-testid="admin-msg">{msg}</p>}
      <div className="grid2">
        <section>
          <h4>Brand</h4>
          <div className="row"><label>Name<input value={brand.name} onChange={(e) => setBrand({ ...brand, name: e.target.value })} data-testid="brand-name" /></label>
            <label>Group<select value={brand.kind} onChange={(e) => setBrand({ ...brand, kind: e.target.value })}>
              <option>Laptop and workstation</option><option>Processor and graphics</option><option>Internal brand</option></select></label>
            <button onClick={() => run(() => hw.addBrand(brand.name, brand.kind), `Brand ${brand.name} added`)} data-testid="brand-add">Add brand</button></div>
          <h4>Product family, model and SKU</h4>
          <div className="row">
            <label>Brand<input list="brands" value={p.brand} onChange={(e) => setP({ ...p, brand: e.target.value })} data-testid="p-brand" /></label>
            <datalist id="brands">{cat.brands.map((b) => <option key={b.name} value={b.name} />)}</datalist>
            <label>Category<select value={p.category} onChange={(e) => setP({ ...p, category: e.target.value })}>
              {cat.categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}</select></label>
            <label>Family<input value={p.family} onChange={(e) => setP({ ...p, family: e.target.value })} data-testid="p-family" /></label>
            <label>Model<input value={p.model} onChange={(e) => setP({ ...p, model: e.target.value })} data-testid="p-model" /></label>
            <label>Generation<input value={p.generation} onChange={(e) => setP({ ...p, generation: e.target.value })} /></label>
            <label>Year<input value={p.release_year} onChange={(e) => setP({ ...p, release_year: e.target.value })} /></label>
            <label>Status<select value={p.status} onChange={(e) => setP({ ...p, status: e.target.value })}>{cat.statuses.map((s) => <option key={s}>{s}</option>)}</select></label>
            <label>Manufacturer model code<input value={p.model_code} onChange={(e) => setP({ ...p, model_code: e.target.value })} /></label>
            <label>SKU code<input value={p.sku_id} onChange={(e) => setP({ ...p, sku_id: e.target.value })} data-testid="p-sku" /></label>
            <label>SKU name<input value={p.sku_name} onChange={(e) => setP({ ...p, sku_name: e.target.value })} /></label>
            <label>Region<input value={p.region} onChange={(e) => setP({ ...p, region: e.target.value })} /></label>
            <label className="chk"><input type="checkbox" checked={p.flagship} onChange={(e) => setP({ ...p, flagship: e.target.checked })} /> Flagship</label>
          </div>
          <button className="primary" data-testid="p-add" onClick={() => run(() => hw.addProduct({
            brand: p.brand, category: p.category, family: p.family, model: p.model, generation: p.generation,
            release_year: Number(p.release_year), status: p.status, flagship: p.flagship, model_code: p.model_code,
            skus: p.sku_id ? [{ id: p.sku_id, name: p.sku_name || p.sku_id, region: p.region }] : undefined,
          }), `${p.model} added to the Library`)}>Add product</button>
        </section>
        <section>
          <h4>Bulk import</h4>
          <div className="row"><label>Format<select value={imp.format} onChange={(e) => setImp({ ...imp, format: e.target.value })}>
            <option value="csv">CSV</option><option value="json">JSON</option></select></label></div>
          <textarea rows={8} value={imp.payload} onChange={(e) => setImp({ ...imp, payload: e.target.value })} data-testid="import-text" />
          <p className="muted small">CSV columns: brand, category ({cat.categories.map((c) => c.id).join(", ")}), family, model, generation,
            release_year, status, flagship, sku_id, sku_name, region, specs (label=value; …). JSON: a list of product objects.</p>
          <button onClick={() => run(async () => {
            const r = await hw.bulkImport(imp.payload, imp.format);
            if (r.errors.length) throw new Error(`${r.added.length} added; ${r.errors.join(" | ")}`);
            return r;
          }, "Import finished")} data-testid="import-run">Import</button>
        </section>
      </div>
    </div>
  );
}
