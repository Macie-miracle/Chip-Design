// Shared by the browser worker and the Node test: turn a workbench deck into what the
// WebAssembly ngspice (eecircuit-engine) runs, and turn its result into the ASCII raw
// file that the workbench parser (service/workbench/rawfile.py) reads.

/** Split the workbench deck into the circuit (with the analysis as a dot command) and the vector list. */
export function deckToEngine(deck) {
  const lines = deck.split(/\r?\n/);
  const out = [];
  let cmd = null;
  let vecs = [];
  let inControl = false;
  for (const line of lines) {
    const t = line.trim();
    const low = t.toLowerCase();
    if (low === ".control") { inControl = true; continue; }
    if (low === ".endc") { inControl = false; continue; }
    if (inControl) {
      if (!t || low.startsWith("set ")) continue;
      if (low.startsWith("write ")) { vecs = t.split(/\s+/).slice(2); continue; }
      cmd = t;
      continue;
    }
    if (low === ".end") continue;
    out.push(line);
  }
  if (!cmd) throw new Error("The input deck has no analysis command.");
  const kind = cmd.split(/\s+/)[0].toLowerCase();
  out.push("." + cmd, ".end", "");
  return { netlist: out.join("\n"), vecs, kind, cmd };
}

const num = (x) => (Number.isFinite(x) ? x : 0).toExponential(15);

/** Build an ngspice-style ASCII raw file from an eecircuit-engine ResultType. */
export function resultToAsciiRaw(result, { vecs, kind, title }) {
  const data = result.data || [];
  if (!data.length) throw new Error("ngspice returned no vectors.");
  const byName = new Map(data.map((d) => [d.name.toLowerCase(), d]));
  const pick = (n) => byName.get(n.toLowerCase()) ||
    // node voltages may come back as bare node names, branch currents as vsrc#branch
    byName.get(n.toLowerCase().replace(/^v\((.*)\)$/, "$1")) ||
    byName.get(n.toLowerCase().replace(/^i\((.*)\)$/, "$1#branch"));
  const sel = [];
  for (const n of vecs) {
    const d = pick(n);
    if (d) sel.push({ name: n, type: d.type === "notype" ? (n.startsWith("i(") ? "current" : "voltage") : d.type, values: d.values });
  }
  const complex = result.dataType === "complex";
  let vars;
  let plotname;
  if (kind === "op") {
    if (!sel.length) throw new Error("No requested vectors in the operating point.");
    vars = [sel[0], ...sel];
    plotname = "Operating Point";
  } else {
    const scale = data[0];
    const scaleName = kind === "tran" ? "time" : kind === "ac" ? "frequency" : scale.name.includes("(") ? scale.name : `v(${scale.name})`;
    const scaleType = kind === "tran" ? "time" : kind === "ac" ? "frequency" : "voltage";
    vars = [{ name: scaleName, type: scaleType, values: scale.values }, ...sel.filter((s) => s.values !== scale.values)];
    plotname = { tran: "Transient Analysis", ac: "AC Analysis", dc: "DC transfer characteristic" }[kind] || kind;
  }
  const npts = Math.min(...vars.map((v) => v.values.length));
  const L = [];
  L.push(`Title: ${title || "workbench"}`, `Date: ${new Date().toUTCString()}`, `Plotname: ${plotname}`,
    `Flags: ${complex ? "complex" : "real"}`, `No. Variables: ${vars.length}`, `No. Points: ${npts}`, "Variables:");
  vars.forEach((v, i) => L.push(`\t${i}\t${v.name}\t${v.type}`));
  L.push("Values:");
  const fmt = (x) => (complex ? (typeof x === "object" ? `${num(x.real)},${num(x.img)}` : `${num(x)},${num(0)}`) : num(typeof x === "object" ? x.real : x));
  for (let p = 0; p < npts; p++) {
    vars.forEach((v, i) => L.push(i === 0 ? ` ${p}\t${fmt(v.values[p])}` : `\t${fmt(v.values[p])}`));
    L.push("");
  }
  return L.join("\n");
}
