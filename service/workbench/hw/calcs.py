"""Engineering calculation worksheets.

A worksheet records inputs (value, unit, where the value comes from), formulas, results, acceptance
checks, assumptions and references. Linked inputs are pulled from the configuration, the parts list,
the assembly or the BOM, so a hardware change recalculates every dependent worksheet. Required checks
decide Pass/Fail; target checks only warn. A result whose inputs are missing, or whose inputs changed
since it was last reviewed, is marked Needs Review.

All worksheets are engineering estimates (kind "Engineering estimate"), not simulation or measured
results; the UI shows that kind next to every result.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .exprs import ExprError, Missing, evaluate
from .parts import part

KINDS = ["Engineering estimate", "Simulation output", "Measured validation"]


def _in(name: str, label: str, unit: str, value: Any, link: str = "manual", note: str = "") -> dict[str, Any]:
    return {"name": name, "label": label, "unit": unit, "value": value, "link": link, "note": note}


def _f(name: str, label: str, unit: str, expr: str) -> dict[str, Any]:
    return {"name": name, "label": label, "unit": unit, "expr": expr}


def _chk(label: str, expr: str, level: str = "required") -> dict[str, Any]:
    return {"label": label, "expr": expr, "level": level}


def _ws(wid: str, title: str, inputs: list, formulas: list, checks: list, assumptions: list[str],
        references: list[str], depends: list[str]) -> dict[str, Any]:
    return {"id": wid, "title": title, "kind": "Engineering estimate", "inputs": inputs, "formulas": formulas,
            "checks": checks, "assumptions": assumptions, "references": references, "depends": depends}


def _p(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    return part(cfg[key])


# ----------------------------------------------------------------------------- laptop
def laptop_sheets(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = ctx["cfg"]
    cpu, gpu, mem, ssd = _p(cfg, "cpu"), _p(cfg, "gpu"), _p(cfg, "memory"), _p(cfg, "ssd")
    disp, bat, adp, cool, kbd = _p(cfg, "display"), _p(cfg, "battery"), _p(cfg, "adapter"), _p(cfg, "cooling"), _p(cfg, "keyboard")
    mq, sq = int(cfg.get("memory_qty", 1)), int(cfg.get("ssd_qty", 1))
    cpu_w = cfg.get("cpu_pl1_w", cpu["power_w"])
    gpu_w = cfg.get("gpu_tgp_w", gpu["power_w"])
    limit = cfg.get("platform_limit_w", cpu_w + gpu_w)
    power = _ws("power", "Power budget", [
        _in("cpu_w", "CPU sustained power (PL1)", "W", cpu_w, "config.cpu → power" if "cpu_pl1_w" not in cfg else "config.cpu_pl1_w"),
        _in("cpu_turbo_w", "CPU short-term turbo power", "W", cpu["attrs"].get("turbo_w", cpu_w), "config.cpu → turbo"),
        _in("gpu_w", "GPU maximum graphics power", "W", gpu_w, "config.gpu → power" if "gpu_tgp_w" not in cfg else "config.gpu_tgp_w"),
        _in("platform_w", "Combined CPU + GPU platform limit", "W", limit, "config.platform_limit_w" if "platform_limit_w" in cfg else "derived: CPU + GPU"),
        _in("mem_w", "Memory", "W", round(mq * mem["power_w"], 2), "config.memory × qty"),
        _in("ssd_w", "Storage", "W", round(sq * ssd["power_w"], 2), "config.ssd × qty"),
        _in("display_w", "Display", "W", disp["power_w"], "config.display → power"),
        _in("wifi_w", "Wi-Fi module", "W", 3.0, "part wifi7-2230"),
        _in("kbd_w", "Keyboard backlight", "W", kbd["power_w"], "config.keyboard → power"),
        _in("fans_w", "Fans", "W", 1.5 * int(cool["attrs"]["fans"]), "config.cooling → fans × 1.5 W"),
        _in("usb_w", "USB / peripheral allowance", "W", 10.0, "manual"),
        _in("misc_w", "EC, audio, sensors, losses", "W", 5.0, "manual"),
        _in("eff", "Conversion efficiency (adapter to rails)", "", 0.92, "manual"),
        _in("adapter_w", "Adapter rating", "W", adp["attrs"]["rated_w"], "config.adapter → rating"),
    ], [
        _f("rest_w", "Non-compute rail loads", "W", "mem_w + ssd_w + display_w + wifi_w + kbd_w + fans_w + usb_w + misc_w"),
        _f("sustained_w", "Sustained system demand (at adapter)", "W", "(min(cpu_w + gpu_w, platform_w) + rest_w) / eff"),
        _f("peak_w", "Peak system demand (turbo + GPU, at adapter)", "W", "(min(cpu_turbo_w + gpu_w, platform_w * 1.25) + rest_w) / eff"),
        _f("margin_pct", "Adapter design margin at sustained demand", "%", "(adapter_w - sustained_w) / adapter_w * 100"),
        _f("boost_w", "Peak deficit supplied by battery boost", "W", "max(0, peak_w - adapter_w)"),
    ], [
        _chk("Adapter covers sustained demand (margin ≥ 0 %)", "margin_pct >= 0"),
        _chk("Design target: adapter margin ≥ 10 %", "margin_pct >= 10", "target"),
    ], ["CPU and GPU share the platform limit under combined load.", "Peak demand above the adapter rating is supplied by the battery for short periods."],
        ["Adapter sizing practice: sustained load × (1 + margin)."], ["cpu", "gpu", "memory", "ssd", "display", "adapter", "cooling", "keyboard"])
    battery = _ws("battery", "Battery runtime", [
        _in("battery_wh", "Battery capacity", "Wh", bat["attrs"]["wh"], "config.battery → Wh"),
        _in("usable", "Usable fraction (ageing, cut-off)", "", 0.90, "manual"),
        _in("display_w", "Display power", "W", disp["power_w"], "config.display → power"),
        _in("cpu_w", "CPU sustained power", "W", cpu_w, "config.cpu → power"),
        _in("gpu_w", "GPU maximum graphics power", "W", gpu_w, "config.gpu → power"),
        _in("base_w", "Platform idle floor", "W", 3.0, "manual"),
        _in("airline_wh", "Air-travel limit for batteries", "Wh", 100.0, "manual", "Common carry-on limit"),
    ], [
        _f("usable_wh", "Usable battery energy", "Wh", "battery_wh * usable"),
        _f("idle_w", "Idle load (display dimmed)", "W", "base_w + display_w * 0.35"),
        _f("std_w", "Standard workload (office, video)", "W", "idle_w + display_w * 0.3 + cpu_w * 0.10 + 2"),
        _f("heavy_w", "Heavy workload on battery (GPU limited)", "W", "idle_w + display_w * 0.65 + cpu_w * 0.6 + min(gpu_w * 0.5, 80)"),
        _f("idle_h", "Runtime, idle", "h", "usable_wh / idle_w"),
        _f("std_h", "Runtime, standard", "h", "usable_wh / std_w"),
        _f("heavy_h", "Runtime, heavy", "h", "usable_wh / heavy_w"),
    ], [
        _chk("Battery within air-travel limit", "battery_wh <= airline_wh"),
        _chk("Design target: standard runtime ≥ 4 h", "std_h >= 4", "target"),
    ], ["Discrete GPU is off for idle and standard workloads (hybrid graphics).", "Workload factors are planning estimates, not measurements."],
        ["Runtime = usable energy / average load."], ["battery", "display", "cpu", "gpu"])
    thermal = _ws("thermal", "Thermal sizing", [
        _in("cpu_w", "CPU heat load", "W", cpu_w, "config.cpu → power"),
        _in("gpu_w", "GPU heat load", "W", gpu_w, "config.gpu → power"),
        _in("other_w", "Memory, storage and power-stage losses", "W",
            round(mq * mem["power_w"] + 0.08 * (cpu_w + gpu_w), 2), "derived"),
        _in("platform_w", "Combined CPU + GPU platform limit", "W", limit, "config.platform_limit_w" if "platform_limit_w" in cfg else "derived: CPU + GPU"),
        _in("ambient", "Ambient temperature", "°C", 25.0, "manual"),
        _in("rth", "Cooling module resistance (case-to-ambient)", "°C/W", cool["attrs"]["rth"], "config.cooling → rth"),
        _in("cpu_jc", "CPU junction-to-case resistance", "°C/W", cpu["attrs"].get("rth_jc", 0.25), "config.cpu"),
        _in("gpu_jc", "GPU junction-to-case resistance", "°C/W", gpu["attrs"].get("rth_jc", 0.15), "config.gpu"),
        _in("cpu_tj", "CPU maximum junction temperature", "°C", cpu["attrs"]["tj_max"], "config.cpu → Tj max"),
        _in("gpu_tj", "GPU maximum junction temperature", "°C", gpu["attrs"]["tj_max"] or 200, "config.gpu → Tj max"),
    ], [
        _f("share", "Share of CPU + GPU power allowed by the platform limit", "", "min(1, platform_w / max(cpu_w + gpu_w, 1))"),
        _f("heat_w", "Total heat load into the cooling module", "W", "(cpu_w + gpu_w) * share + other_w"),
        _f("t_case", "Cold-plate temperature", "°C", "ambient + heat_w * rth"),
        _f("t_cpu", "CPU junction temperature", "°C", "t_case + cpu_w * share * cpu_jc"),
        _f("t_gpu", "GPU junction temperature", "°C", "t_case + gpu_w * share * gpu_jc"),
        _f("margin_c", "Thermal margin (worst package)", "°C", "min(cpu_tj - t_cpu, gpu_tj - t_gpu)"),
        _f("rth_req", "Required cooling resistance", "°C/W", "(min(cpu_tj - cpu_w * share * cpu_jc, gpu_tj - gpu_w * share * gpu_jc) - ambient) / heat_w"),
    ], [
        _chk("Junction temperatures below Tj max", "margin_c >= 0"),
        _chk("Design target: thermal margin ≥ 5 °C", "margin_c >= 5", "target"),
    ], ["Single shared cold plate; steady state at the sustained power limits.", "Resistances are planning values; validate with CFD or measurement."],
        ["T_j = T_amb + Q·R_ca + P·R_jc"], ["cpu", "gpu", "memory", "cooling"])
    mech = _mech_sheet(ctx, [
        _in("w", "Width", "mm", cfg["chassis_w"], "config.chassis_w"),
        _in("d", "Depth", "mm", cfg["chassis_d"], "config.chassis_d"),
        _in("h", "Thickness (base + lid)", "mm", round(cfg["chassis_h"] + cfg["lid_h"], 2), "config.chassis_h + lid_h"),
    ], target_kg=3.6)
    memws = _ws("memory", "Memory and data interfaces", [
        _in("qty", "Memory modules / packages", "", mq, "config.memory_qty"),
        _in("size_gb", "Capacity per module", "GB", mem["attrs"]["size_gb"], "config.memory → size"),
        _in("bus_bits", "Bus width per module", "bit", mem["attrs"]["bus_bits"], "config.memory → bus width"),
        _in("mem_mts", "Module data rate", "MT/s", mem["attrs"]["mts"], "config.memory → data rate"),
        _in("cpu_mts", "CPU maximum supported data rate", "MT/s", cpu["attrs"]["mem_max_mts"], "config.cpu"),
        _in("type_ok", "Memory type supported by CPU (1 = yes)", "", 1 if mem["attrs"]["mem_type"] in cpu["attrs"]["mem_types"] else 0, "config.cpu × config.memory"),
        _in("gpu_lanes", "GPU PCIe lanes required", "", gpu["attrs"].get("lanes", 0), "config.gpu"),
        _in("cpu_lanes", "CPU PCIe lanes for graphics", "", cpu["attrs"].get("gpu_lanes", 0), "config.cpu"),
        _in("ssd_lanes", "SSD PCIe lanes", "", ssd["attrs"]["lanes"], "config.ssd"),
    ], [
        _f("capacity_gb", "Total memory capacity", "GB", "qty * size_gb"),
        _f("eff_mts", "Effective data rate", "MT/s", "min(mem_mts, cpu_mts)"),
        _f("bandwidth", "Theoretical memory bandwidth", "GB/s", "qty * bus_bits / 8 * eff_mts / 1000"),
        _f("link_width", "Negotiated GPU link width", "lanes", "min(gpu_lanes, cpu_lanes)"),
    ], [
        _chk("Memory type supported by the CPU", "type_ok == 1"),
        _chk("Design target: GPU link at full width", "link_width >= gpu_lanes", "target"),
        _chk("Design target: memory runs at its rated speed", "mem_mts <= cpu_mts", "target"),
    ], ["One memory channel per SO-DIMM; LPDDR packages use their stated bus width."], ["JEDEC DDR5 / LPDDR5X data rates"],
        ["cpu", "gpu", "memory", "ssd"])
    return [power, battery, thermal, mech, memws, _cost_sheet(ctx)]


def _mech_sheet(ctx: dict[str, Any], dims: list[dict[str, Any]], target_kg: float, head: float = 0.3) -> dict[str, Any]:
    a = ctx["assembly"]
    ch = a["checks"]
    heads = [c["headroom_mm"] for c in ch["clearance"] if c.get("headroom_mm") is not None]
    return _ws("mechanical", "Mechanical sizing", dims + [
        _in("mass_g", "Estimated mass (sum of parts)", "g", a["mass_g"], "assembly"),
        _in("target_kg", "Target mass", "kg", target_kg, "manual"),
        _in("clashes", "Interferences found", "", len(ch["interference"]), "assembly check"),
        _in("envelope", "Parts outside the envelope", "", len(ch["envelope"]), "assembly check"),
        _in("mounts", "Mounting-point conflicts", "", len(ch["mounts"]), "assembly check"),
        _in("min_head", "Smallest headroom above cooling / I/O / battery", "mm", round(min(heads), 2) if heads else 0.0, "assembly check"),
        _in("head_target", "Headroom target", "mm", head, "manual"),
    ], [
        _f("volume_l", "Envelope volume", "L", "w * d * h / 1e6"),
        _f("mass_kg", "Estimated mass", "kg", "mass_g / 1000"),
    ], [
        _chk("No interferences", "clashes == 0"),
        _chk("All parts inside the envelope", "envelope == 0"),
        _chk("Mounting points clear of components", "mounts == 0"),
        _chk("Design target: mass within target", "mass_kg <= target_kg", "target"),
        _chk("Design target: headroom at or above target", "min_head >= head_target", "target"),
    ], ["Masses are part estimates; enclosure mass split across covers and lid."], ["Assembly geometry (same model as the 3D view)"],
        ["assembly"])


def _cost_sheet(ctx: dict[str, Any]) -> dict[str, Any]:
    return _ws("cost", "BOM and cost", [
        _in("parts_usd", "BOM parts cost", "USD", round(ctx["bom_cost"], 2), "BOM"),
        _in("lines", "BOM lines", "", ctx["bom_lines"], "BOM"),
        _in("overhead_pct", "Assembly and test overhead", "%", 8.0, "manual"),
        _in("ref_usd", "Reference SKU parts cost", "USD", round(ctx.get("reference_cost", ctx["bom_cost"]), 2),
            "BOM of reference SKU"),
    ], [
        _f("assembly_usd", "Estimated assembled cost", "USD", "parts_usd * (1 + overhead_pct / 100)"),
        _f("delta_usd", "Difference from reference SKU", "USD", "parts_usd - ref_usd"),
    ], [_chk("Cost estimate is positive", "parts_usd > 0")],
        ["Unit costs are planning estimates, not quotes."], ["Library parts list"], ["bom"])


# ----------------------------------------------------------------------------- graphics card
def gpu_card_sheets(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = ctx["cfg"]
    g, v, conn, cool, vrm = _p(cfg, "gpu"), _p(cfg, "vram"), _p(cfg, "power-conn"), _p(cfg, "gpu-cooler"), part("vrm-phase")
    power = _ws("power", "Power budget", [
        _in("board_w", "Total board power", "W", g["power_w"], "config.gpu → power"),
        _in("conn_w", "Auxiliary connector rating", "W", conn["attrs"]["rated_w"], "config.power-conn"),
        _in("slot_w", "PCIe slot power", "W", 75.0, "manual", "PCIe CEM x16 slot"),
        _in("phases", "Core power stages", "", cfg["vrm_phases"], "config.vrm_phases"),
        _in("phase_a", "Current per power stage", "A", vrm["attrs"]["current_a"], "part vrm-phase"),
        _in("core_share", "Share of board power on the core rail", "", 0.75, "manual"),
        _in("vcore", "Core voltage", "V", 1.0, "manual"),
        _in("derate", "Power-stage derating", "", 0.8, "manual"),
    ], [
        _f("avail_w", "Available input power", "W", "conn_w + slot_w"),
        _f("margin_pct", "Input power margin", "%", "(avail_w - board_w) / avail_w * 100"),
        _f("core_a", "Core rail current", "A", "board_w * core_share / vcore"),
        _f("vrm_a", "Power-stage capacity (derated)", "A", "phases * phase_a * derate"),
    ], [
        _chk("Connector + slot cover board power", "margin_pct >= 0"),
        _chk("Power stages cover core current", "vrm_a >= core_a"),
        _chk("Design target: input margin ≥ 10 %", "margin_pct >= 10", "target"),
    ], ["Board power from the GPU's rated total graphics power."], ["PCIe CEM slot power 75 W"],
        ["gpu", "power-conn", "vrm_phases"])
    thermal = _ws("thermal", "Thermal sizing", [
        _in("gpu_w", "GPU heat load", "W", g["power_w"], "config.gpu → power"),
        _in("ambient", "Case air temperature", "°C", 30.0, "manual"),
        _in("rth", "Cooler resistance", "°C/W", cool["attrs"]["rth"], "config.gpu-cooler → rth"),
        _in("jc", "Junction-to-case resistance", "°C/W", g["attrs"].get("rth_jc", 0.02), "config.gpu"),
        _in("tj", "Maximum junction temperature", "°C", g["attrs"]["tj_max"], "config.gpu"),
        _in("capacity_w", "Cooler rated capacity", "W", cool["attrs"]["capacity_w"], "config.gpu-cooler"),
    ], [
        _f("t_case", "Cold-plate temperature", "°C", "ambient + gpu_w * rth"),
        _f("t_j", "GPU junction temperature", "°C", "t_case + gpu_w * jc"),
        _f("margin_c", "Thermal margin", "°C", "tj - t_j"),
        _f("load_pct", "Cooler load", "%", "gpu_w / capacity_w * 100"),
    ], [
        _chk("Junction below Tj max", "margin_c >= 0"),
        _chk("Cooler within rated capacity", "load_pct <= 100"),
        _chk("Design target: thermal margin ≥ 5 °C", "margin_c >= 5", "target"),
    ], ["Memory and power-stage heat is carried by the same cooler (included in board power)."], ["T_j = T_amb + P·(R_ca + R_jc)"],
        ["gpu", "gpu-cooler"])
    mech = _mech_sheet(ctx, [
        _in("w", "Card length", "mm", cfg["card_l"], "config.card_l"),
        _in("d", "Card height", "mm", cfg["card_h"], "config.card_h"),
        _in("h", "Thickness (slots × 20.32 mm)", "mm", round(cfg["slots"] * 20.32, 2), "config.slots"),
    ], target_kg=2.2, head=0.0)
    memws = _ws("memory", "Memory and data interfaces", [
        _in("qty", "Memory devices", "", cfg["vram_qty"], "config.vram_qty"),
        _in("density", "Device density", "Gbit", v["attrs"]["density_gbit"], "config.vram"),
        _in("bus_bits", "GPU memory bus width", "bit", g["attrs"]["bus_bits"], "config.gpu"),
        _in("rate", "Data rate per pin", "Gbit/s", g["attrs"]["data_rate_gbps"], "config.gpu"),
        _in("spec_gb", "GPU specified memory size", "GB", g["attrs"]["vram_gb"], "config.gpu"),
        _in("type_ok", "Device type matches GPU (1 = yes)", "", 1 if g["attrs"]["vram_type"] in v["name"] else 0, "config.gpu × config.vram"),
    ], [
        _f("capacity_gb", "Total memory capacity", "GB", "qty * density / 8"),
        _f("bandwidth", "Theoretical memory bandwidth", "GB/s", "bus_bits / 8 * rate"),
        _f("devices_needed", "Devices for full bus (×1 / clamshell ×2)", "", "bus_bits / 32"),
    ], [
        _chk("Memory type matches the GPU", "type_ok == 1"),
        _chk("Device count fills the bus (normal or clamshell)", "qty == devices_needed or qty == 2 * devices_needed"),
        _chk("Capacity matches the GPU specification", "capacity_gb == spec_gb"),
    ], ["32-bit interface per memory device."], ["JEDEC GDDR6 / GDDR7"], ["gpu", "vram", "vram_qty"])
    return [power, thermal, mech, memws, _cost_sheet(ctx)]


# ----------------------------------------------------------------------------- server board
def server_sheets(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = ctx["cfg"]
    cpu, mem, hs = _p(cfg, "cpu"), _p(cfg, "memory"), _p(cfg, "cpu-cooler")
    n, dpc = int(cfg["cpu_qty"]), int(cfg["dimms_per_cpu"])
    power = _ws("power", "Power budget", [
        _in("cpu_w", "CPU TDP", "W", cpu["power_w"], "config.cpu"), _in("cpus", "Sockets", "", n, "config.cpu_qty"),
        _in("dimm_w", "Power per DIMM", "W", mem["power_w"], "config.memory"), _in("dimms", "DIMMs", "", n * dpc, "config"),
        _in("pcie_w", "PCIe slot allowance", "W", 75.0 * int(cfg["pcie_slots"]), "config.pcie_slots × 75 W"),
        _in("misc_w", "BMC, NICs, fans, storage", "W", 250.0, "manual"), _in("eff", "VRM efficiency", "", 0.92, "manual"),
        _in("psu_w", "PSU rating (per redundant unit)", "W", cfg["psu_w"], "config.psu_w"),
    ], [
        _f("load_w", "Peak DC load", "W", "(cpus * cpu_w + dimms * dimm_w) / eff + pcie_w + misc_w"),
        _f("margin_pct", "PSU margin", "%", "(psu_w - load_w) / psu_w * 100"),
    ], [_chk("PSU covers peak load", "margin_pct >= 0"), _chk("Design target: PSU margin ≥ 15 %", "margin_pct >= 15", "target")],
        ["N+1 redundant PSUs, each rated for full load."], [], ["cpu", "memory", "pcie_slots", "psu_w"])
    thermal = _ws("thermal", "Thermal sizing", [
        _in("cpu_w", "CPU TDP", "W", cpu["power_w"], "config.cpu"), _in("ambient", "Inlet air", "°C", 25.0, "manual"),
        _in("rth", "Heatsink resistance", "°C/W", hs["attrs"]["rth"], "config.cpu-cooler"),
        _in("jc", "Junction-to-case resistance", "°C/W", 0.03, "manual"), _in("tj", "Tj max", "°C", cpu["attrs"]["tj_max"], "config.cpu"),
    ], [
        _f("t_j", "CPU junction temperature", "°C", "ambient + cpu_w * (rth + jc)"),
        _f("margin_c", "Thermal margin", "°C", "tj - t_j"),
    ], [_chk("Junction below Tj max", "margin_c >= 0"), _chk("Design target: margin ≥ 5 °C", "margin_c >= 5", "target")],
        ["Each socket has its own heatsink and airflow lane."], [], ["cpu", "cpu-cooler"])
    memws = _ws("memory", "Memory and data interfaces", [
        _in("cpus", "Sockets", "", n, "config.cpu_qty"), _in("dpc", "DIMMs per CPU", "", dpc, "config.dimms_per_cpu"),
        _in("channels", "Memory channels per CPU", "", 12, "manual", "SP5"),
        _in("size_gb", "DIMM size", "GB", mem["attrs"]["size_gb"], "config.memory"),
        _in("mts", "Data rate", "MT/s", min(mem["attrs"]["mts"], cpu["attrs"]["mem_max_mts"]), "config"),
        _in("type_ok", "Memory type supported (1 = yes)", "", 1 if mem["attrs"]["mem_type"] in cpu["attrs"]["mem_types"] else 0, "config"),
    ], [
        _f("capacity_gb", "Total memory", "GB", "cpus * dpc * size_gb"),
        _f("bandwidth", "Theoretical bandwidth", "GB/s", "cpus * min(dpc, channels) * 8 * mts / 1000"),
    ], [_chk("Memory type supported", "type_ok == 1"), _chk("One DIMM per channel or fewer", "dpc <= channels")],
        [], [], ["cpu", "memory"])
    mech = _mech_sheet(ctx, [
        _in("w", "Board width", "mm", cfg["board_w"], "config.board_w"),
        _in("d", "Board depth", "mm", cfg["board_d"], "config.board_d"),
        _in("h", "Chassis height", "mm", cfg["chassis_h"], "config.chassis_h"),
    ], target_kg=8.0, head=2.0)
    return [power, thermal, memws, mech, _cost_sheet(ctx)]


def cpu_package_sheets(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = ctx["cfg"]
    thermal = _ws("thermal", "Thermal sizing", [
        _in("tdp", "Default TDP", "W", cfg["tdp_w"], "config.tdp_w"),
        _in("ppt_factor", "Package power tracking / TDP", "", 1.35, "manual"),
        _in("ambient", "Case air", "°C", 30.0, "manual"),
        _in("rth_cooler", "Assumed cooler resistance", "°C/W", 0.12, "manual"),
        _in("rth_jc", "Junction-to-case (incl. IHS)", "°C/W", 0.10, "manual"),
        _in("tj", "Tj max", "°C", 89.0, "manual"),
    ], [
        _f("ppt", "Package power limit", "W", "tdp * ppt_factor"),
        _f("t_j", "Junction at TDP", "°C", "ambient + tdp * (rth_cooler + rth_jc)"),
        _f("margin_c", "Thermal margin at TDP", "°C", "tj - t_j"),
    ], [_chk("Junction below Tj max at TDP", "margin_c >= 0")], ["Cooler is not part of the package; value is a design assumption."], [],
        ["tdp_w"])
    mech = _mech_sheet(ctx, [_in("w", "Package width", "mm", 40.0, "assembly"), _in("d", "Package depth", "mm", 40.0, "assembly"),
                             _in("h", "Package height", "mm", 4.8, "assembly")], target_kg=0.05, head=0.0)
    return [thermal, mech, _cost_sheet(ctx)]


SHEETS = {"laptop": laptop_sheets, "gpu-card": gpu_card_sheets, "server-board": server_sheets,
          "cpu-package": cpu_package_sheets}


def inputs_hash(ws: dict[str, Any]) -> str:
    data = {i["name"]: i["value"] for i in ws["inputs"]}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:12]


def evaluate_sheet(ws: dict[str, Any], overrides: dict[str, Any] | None = None,
                   reviewed_hash: str | None = None) -> dict[str, Any]:
    overrides = overrides or {}
    for i in ws["inputs"]:
        if i["name"] in overrides:
            i["value"] = overrides[i["name"]]
            i["overridden"] = True
    env: dict[str, Any] = {i["name"]: i["value"] for i in ws["inputs"]}
    missing: list[str] = []
    for f in ws["formulas"]:
        try:
            v = evaluate(f["expr"], env)
            f["value"] = round(v, 4) if isinstance(v, float) else v
        except Missing as m:
            f["value"] = None
            missing.append(m.name)
        except ExprError as e:
            f["value"] = None
            f["error"] = str(e)
        env[f["name"]] = f["value"]
    fails, warns = [], []
    for c in ws["checks"]:
        try:
            c["ok"] = bool(evaluate(c["expr"], env))
        except Missing as m:
            c["ok"] = None
            missing.append(m.name)
        except ExprError as e:
            c["ok"] = None
            c["error"] = str(e)
        if c["ok"] is False:
            (fails if c["level"] == "required" else warns).append(c["label"])
    h = inputs_hash(ws)
    ws["inputs_hash"] = h
    ws["missing"] = sorted(set(missing))
    stale = reviewed_hash is not None and reviewed_hash != h
    ws["stale"] = stale
    if missing:
        result = "Needs Review"
    elif fails:
        result = "Fail"
    elif warns:
        result = "Pass with warnings"
    else:
        result = "Pass"
    ws["result"] = result
    ws["status"] = "Needs Review" if (missing or stale) else result
    return ws


def build_calcs(ctx: dict[str, Any], overrides: dict[str, dict[str, Any]] | None = None,
                reviewed: dict[str, str] | None = None) -> list[dict[str, Any]]:
    overrides = overrides or {}
    out = []
    for ws in SHEETS[ctx["template"]](ctx):
        rh = reviewed.get(ws["id"]) if reviewed is not None else None
        out.append(evaluate_sheet(ws, overrides.get(ws["id"]), rh))
    return out
