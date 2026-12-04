"""Parser for SPICE ASCII raw files (ngspice `write` with filetype=ascii)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Plot:
    title: str = ""
    plotname: str = ""
    flags: str = "real"
    variables: list[tuple[str, str]] = field(default_factory=list)  # (name, type)
    # columns: name -> list of floats; complex vectors become name#re / name#im
    data: dict[str, list[float]] = field(default_factory=dict)
    complex_: bool = False
    points: int = 0


class RawFileError(ValueError):
    pass


def parse_ascii_raw(text: str) -> list[Plot]:
    plots: list[Plot] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if not line.startswith("Title:"):
            raise RawFileError(f"Unexpected line {i + 1} in raw file: {line[:60]!r}")
        p = Plot(title=line[6:].strip())
        nvars = npts = None
        i += 1
        while i < len(lines) and not lines[i].startswith("Variables:"):
            key, _, val = lines[i].partition(":")
            key, val = key.strip().lower(), val.strip()
            if key == "plotname":
                p.plotname = val
            elif key == "flags":
                p.flags = val
                p.complex_ = "complex" in val
            elif key == "no. variables":
                nvars = int(val)
            elif key == "no. points":
                npts = int(val)
            i += 1
        if nvars is None or npts is None:
            raise RawFileError("Raw file header is missing variable or point counts.")
        i += 1
        for _ in range(nvars):
            parts = lines[i].split()
            p.variables.append((parts[1], parts[2] if len(parts) > 2 else ""))
            i += 1
        if not lines[i].startswith("Values:"):
            raise RawFileError("Raw file is missing the Values section.")
        i += 1
        tokens: list[str] = []
        need = nvars * npts
        while len(tokens) < need + npts and i < len(lines):
            if lines[i].startswith("Title:"):
                break
            tokens.extend(lines[i].split())
            i += 1
        # Each point: index, then nvars values.
        vals: list[str] = []
        k = 0
        for _pt in range(npts):
            if k >= len(tokens):
                break
            k += 1  # point index
            vals.extend(tokens[k:k + nvars])
            k += nvars
        got = len(vals) // nvars
        p.points = got
        names = [n for n, _ in p.variables]
        # ngspice repeats the first vector as scale for an operating point; keep unique names.
        for j, name in enumerate(names):
            col = vals[j::nvars][:got]
            key = name if name not in p.data and name + "#re" not in p.data else f"{name}#{j}"
            if p.complex_:
                re_, im_ = [], []
                for t in col:
                    a, _, b = t.partition(",")
                    re_.append(float(a))
                    im_.append(float(b or 0.0))
                p.data[key + "#re"] = re_
                p.data[key + "#im"] = im_
            else:
                p.data[key] = [float(t) for t in col]
        plots.append(p)
    return plots
