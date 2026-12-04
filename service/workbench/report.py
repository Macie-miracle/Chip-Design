"""Self-contained HTML run report: plot, measurements, assumptions, provenance, manifest."""
from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import Any

from .measure import decimate_minmax
from .runs import load_columns
from .store import read_json
from .units import format_eng


def _svg_plot(xs: list[float], series: list[tuple[str, list[float]]], log_x: bool, x_label: str, y_label: str) -> str:
    W, H, L, R, T, B = 720, 320, 70, 20, 20, 45
    colors = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2"]
    fx = (lambda v: math.log10(v)) if log_x else (lambda v: v)
    pts_x = [fx(x) for x in xs if (x > 0 or not log_x)]
    if not pts_x:
        return ""
    x0, x1 = min(pts_x), max(pts_x)
    allv = [v for _, ys in series for v in ys if math.isfinite(v)]
    y0, y1 = (min(allv), max(allv)) if allv else (0, 1)
    if y1 == y0:
        y0, y1 = y0 - 1, y1 + 1
    pad = (y1 - y0) * 0.05
    y0, y1 = y0 - pad, y1 + pad
    sx = lambda v: L + (fx(v) - x0) / ((x1 - x0) or 1) * (W - L - R)
    sy = lambda v: T + (1 - (v - y0) / (y1 - y0)) * (H - T - B)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{html.escape(y_label)} vs {html.escape(x_label)}" '
           'style="font:11px system-ui;background:#fff;border:1px solid #ddd">']
    for k in range(6):
        yv = y0 + (y1 - y0) * k / 5
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{sy(yv):.1f}" y2="{sy(yv):.1f}" stroke="#eee"/>'
                   f'<text x="{L - 6}" y="{sy(yv) + 4:.1f}" text-anchor="end">{format_eng(yv, 3)}</text>')
    if log_x:
        for e in range(math.floor(x0), math.ceil(x1) + 1):
            if x0 <= e <= x1:
                xx = sx(10 ** e)
                out.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{T}" y2="{H - B}" stroke="#eee"/>'
                           f'<text x="{xx:.1f}" y="{H - B + 14}" text-anchor="middle">{format_eng(10 ** e, 3)}</text>')
    else:
        for k in range(6):
            xv = xs[0] + (xs[-1] - xs[0]) * k / 5
            out.append(f'<line x1="{sx(xv):.1f}" x2="{sx(xv):.1f}" y1="{T}" y2="{H - B}" stroke="#eee"/>'
                       f'<text x="{sx(xv):.1f}" y="{H - B + 14}" text-anchor="middle">{format_eng(xv, 3)}</text>')
    for i, (name, ys) in enumerate(series):
        dx, dy = decimate_minmax(xs, ys, 1500)
        pts = " ".join(f"{sx(a):.1f},{sy(b):.1f}" for a, b in zip(dx, dy) if (a > 0 or not log_x) and math.isfinite(b))
        out.append(f'<polyline fill="none" stroke="{colors[i % 6]}" stroke-width="1.5" points="{pts}"/>')
        out.append(f'<text x="{L + 8}" y="{T + 14 + 14 * i}" fill="{colors[i % 6]}">{html.escape(name)}</text>')
    out.append(f'<text x="{(W + L) / 2}" y="{H - 8}" text-anchor="middle">{html.escape(x_label)}</text>')
    out.append(f'<text transform="translate(14,{(H - B + T) / 2}) rotate(-90)" text-anchor="middle">{html.escape(y_label)}</text>')
    out.append("</svg>")
    return "".join(out)


def render_report(rdir: Path) -> str:
    man = read_json(rdir / "manifest.json")
    res = read_json(rdir / "results.json") if (rdir / "results.json").exists() else None
    design = read_json(rdir / "design.json")
    kind = man["analysis_kind"]
    plot = ""
    if res and kind != "op":
        _, cols = load_columns(rdir)
        xs = cols[res["x_name"]]
        if kind == "ac":
            sig = [s for s in res["signals"] if s.startswith("db(v(")]
            plot = _svg_plot(xs, [(s, cols[s]) for s in sig], True, "Frequency (Hz)", "Magnitude (dB)")
            ph = [s for s in res["signals"] if s.startswith("ph(v(")]
            plot += _svg_plot(xs, [(s, cols[s]) for s in ph], True, "Frequency (Hz)", "Phase (deg)")
        else:
            sig = [s for s in res["signals"] if s.startswith("v(")]
            plot = _svg_plot(xs, [(s, cols[s]) for s in sig], False,
                             f"{res['x_name']} ({res['x_unit']})", "Voltage (V)")
    rows = ""
    for m in man.get("measurements", []):
        exp = m.get("expected")
        val = "—" if m.get("value") is None else f"{format_eng(m['value'], 6)}{m['unit']}"
        rows += ("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(m["label"]), html.escape(m["signal"]), val,
            html.escape(f"{format_eng(exp['value'], 6)}{m['unit']} ±{exp['tolerance_pct']}% ({exp['source']})") if exp else "—",
            f"{m['error_pct']:+.4f} %" if m.get("error_pct") is not None else "—",
            ("PASS" if m.get("pass") else "FAIL") if exp else (html.escape(m["error"]) if m.get("error") else "")))
    diags = "".join(f"<li><b>{html.escape(d['severity'])}</b> {html.escape(d['message'])} {html.escape(d.get('hint') or '')}</li>"
                    for d in man.get("diagnostics", [])) or "<li>None</li>"
    models = "".join(f"<li>{html.escape(m['name'])} ({html.escape(m['type'])}) — {html.escape(str(m.get('source')))} v{html.escape(str(m.get('version')))}, "
                     f"{html.escape(str(m.get('license')))}</li>" for m in man.get("models", [])) or "<li>No device models (passive circuit)</li>"
    netlist = (rdir / "netlist.cir").read_text()
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Run report {man['run_id']}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:14px/1.5 system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#111}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:4px 8px;text-align:left}}
pre{{background:#f6f6f6;padding:8px;overflow:auto;font-size:12px}}.tag{{display:inline-block;padding:1px 8px;border-radius:9px;background:#e0e7ff}}</style>
</head><body>
<h1>{html.escape(man.get('project_name') or '')} — {html.escape(man['analysis'].get('name') or kind)}</h1>
<p><span class="tag">{html.escape(man.get('display', ''))}</span> Status: <b>{man['status']}</b> · Run {man['run_id']} ·
Design revision {man['design_revision']} · {html.escape(man['solver']['version'])} · {man.get('finished_at') or ''}</p>
<h2>Results</h2>{plot or '<p>No plot for this analysis.</p>'}
<h2>Measurements vs hand estimates</h2>
<table><tr><th>Measurement</th><th>Signal</th><th>Solver value</th><th>Hand estimate</th><th>Error</th><th>Status</th></tr>{rows or '<tr><td colspan=6>No measurements defined</td></tr>'}</table>
<h2>Design assumptions</h2><p>{html.escape(design.get('notes') or '')}</p><p>{html.escape(man.get('boundaries', ''))}</p>
<p>Tolerances: {html.escape(man['settings']['tolerances'])}. Temperature {html.escape(str(man['settings']['temperature_c']))} °C.</p>
<h2>Model provenance</h2><ul>{models}</ul>
<h2>Diagnostics</h2><ul>{diags}</ul>
<h2>Netlist</h2><pre>{html.escape(netlist)}</pre>
<h2>Run manifest</h2><pre>{html.escape(json.dumps(man, indent=2))}</pre>
</body></html>"""
