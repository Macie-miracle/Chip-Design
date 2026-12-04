"""Starting catalog of flagship products and SKUs.

These records name real, publicly announced products. Their headline specifications follow public
announcements and are marked "Estimated" until someone checks them against the manufacturer's
datasheet and sets `last_verified`. Orderable SKUs and manufacturer model codes are left empty
because none were verified for this release; the Library shows them as "Not verified".

Engineering assets (assembly, drawings, schematics) for commercial products are generated from
generic templates and are labelled "Reference Concept": they illustrate the architecture and are
not the manufacturer's board-level design.
"""
from __future__ import annotations

from typing import Any

CATALOG_VERSION = "2026.12.0"

BRANDS: list[dict[str, str]] = [
    {"name": n, "kind": "Laptop and workstation"}
    for n in ["Lenovo", "HP", "Dell", "Apple", "ASUS", "Acer", "MSI", "Microsoft", "Samsung", "Razer"]
] + [{"name": "NVIDIA", "kind": "Processor and graphics"}, {"name": "AMD", "kind": "Processor and graphics"}]

CATEGORIES: list[dict[str, str]] = [
    {"id": "gaming-laptop", "label": "Gaming laptop"},
    {"id": "creator-laptop", "label": "Creator laptop"},
    {"id": "mobile-workstation", "label": "Mobile workstation"},
    {"id": "cpu", "label": "CPU"},
    {"id": "gpu", "label": "GPU"},
    {"id": "ai-accelerator", "label": "AI accelerator"},
    {"id": "server-board", "label": "Server board"},
    {"id": "rack-platform", "label": "Rack-scale platform"},
]

STATUSES = ["Released", "Announced", "Roadmap", "Discontinued", "Internal Concept"]
EVIDENCE = ["Manufacturer-verified", "Measured", "Estimated", "Concept"]

_CONCEPT_ASSETS = {"assembly": "Concept", "drawings": "Concept", "schematics": "Concept",
                   "calculations": "Estimated", "bom": "Estimated"}


def _spec(label: str, value: str, evidence: str = "Estimated") -> dict[str, str]:
    return {"label": label, "value": value, "evidence": evidence}


def _rev(rev: str, date: str, note: str, approval: str = "Released") -> dict[str, Any]:
    return {"rev": rev, "date": date, "note": note, "approval": approval}


def _sku(sid: str, name: str, region: str, overrides: dict[str, Any] | None = None, rev: str = "A",
         keyboard: str = "US English") -> dict[str, Any]:
    return {"id": sid, "name": name, "orderable_sku": "", "region": region, "revision": rev,
            "keyboard": keyboard, "overrides": overrides or {}}


def _product(pid: str, brand: str, category: str, family: str, model: str, generation: str, year: int, *,
             flagship: bool, status: str = "Released", template: str | None, params: dict[str, Any] | None = None,
             config: dict[str, Any] | None = None, specs: list[dict[str, str]] | None = None,
             skus: list[dict[str, Any]] | None = None, revisions: list[dict[str, Any]] | None = None,
             regions: list[str] | None = None, notes: str = "") -> dict[str, Any]:
    skus = skus or []
    for i, s in enumerate(skus, 1):
        s.setdefault("project_sku", f"LIB-{pid.upper()[:18]}-{i:02d}")
    return {
        "id": pid, "brand": brand, "category": category, "family": family, "model": model,
        "generation": generation, "release_year": year, "flagship": flagship, "model_code": "",
        "status": status, "regions": regions or sorted({s["region"] for s in skus}) or ["Global"],
        "template": template, "params": params or {}, "base_config": config or {},
        "key_specs": specs or [], "skus": skus,
        "revisions": revisions or [_rev("A", f"{year}", "Initial catalog record from the flagship list")],
        "sources": [{"title": f"{brand} public product announcement ({year})", "url": "", "kind": "announcement"}],
        "last_verified": None, "asset_evidence": dict(_CONCEPT_ASSETS) if template else {},
        "notes": notes, "origin": "seed",
    }


def _laptop(pid: str, brand: str, category: str, family: str, model: str, gen: str, year: int, *,
            chassis: tuple[float, float, float, float], config: dict[str, Any], skus: list[dict[str, Any]],
            flagship: bool = True, specs: list[dict[str, str]] | None = None, **kw: Any) -> dict[str, Any]:
    w, d, h, lid = chassis
    base = {"memory_qty": 2, "ssd_qty": 1, "keyboard": "kbd-per-key-rgb", "enclosure": "encl-al-unibody",
            "io_left": "io-usba-rj45", "io_right": "io-usbc-tb5", "touchpad": "touchpad-glass",
            "chassis_w": w, "chassis_d": d, "chassis_h": h, "lid_h": lid}
    base.update(config)
    return _product(pid, brand, category, family, model, gen, year, flagship=flagship, template="laptop",
                    config=base, skus=skus, specs=specs, **kw)


def _gpu_card(pid: str, brand: str, family: str, model: str, gen: str, year: int, *, config: dict[str, Any],
              skus: list[dict[str, Any]], specs: list[dict[str, str]], flagship: bool = True,
              **kw: Any) -> dict[str, Any]:
    base = {"card_l": 304, "card_h": 137, "pcb_l": 180, "slots": 2, "vram_qty": 16, "vrm_phases": 24,
            "bracket": "bracket-io-2slot", "backplate": "backplate-al"}
    base.update(config)
    return _product(pid, brand, "gpu", family, model, gen, year, flagship=flagship, template="gpu-card",
                    config=base, skus=skus, specs=specs, **kw)


PRODUCTS: list[dict[str, Any]] = [
    # ----------------------------------------------------------- laptops
    _laptop("lenovo-legion-9i-gen10", "Lenovo", "gaming-laptop", "Legion", "Legion 9i", "Gen 10 (2025)", 2025,
            chassis=(405, 300, 20, 5.5),
            config={"cpu": "intel-cu9-275hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-6400-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-18-3840-240-mled", "battery": "batt-99wh",
                    "adapter": "adp-400w", "cooling": "cool-vc-3fan"},
            skus=[_sku("l9i-us-5090", "RTX 5090 Laptop, 64 GB, 2 TB", "US"),
                  _sku("l9i-us-5080", "RTX 5080 Laptop, 32 GB, 2 TB", "US",
                       {"gpu": "nv-rtx5080-laptop", "memory": "ddr5-5600-sodimm-16"}),
                  _sku("l9i-de-5080", "RTX 5080 Laptop, 32 GB, 1 TB, German keyboard", "EU (DE)",
                       {"gpu": "nv-rtx5080-laptop", "memory": "ddr5-5600-sodimm-16", "ssd": "ssd-gen4-1tb"},
                       keyboard="German (QWERTZ)")],
            specs=[_spec("Processor", "Up to Intel Core Ultra 9 275HX"), _spec("Graphics", "Up to RTX 5090 Laptop GPU"),
                   _spec("Display", '18" mini-LED')]),
    _laptop("lenovo-thinkpad-p16-gen2", "Lenovo", "mobile-workstation", "ThinkPad P", "ThinkPad P16", "Gen 2 (2023)",
            2023, flagship=True, chassis=(363, 278, 24, 6),
            config={"cpu": "intel-i9-14900hx", "gpu": "nv-rtx5000ada-laptop", "memory": "ddr5-5600-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-3200-120-oled", "battery": "batt-90wh",
                    "adapter": "adp-240w", "cooling": "cool-vc-2fan", "keyboard": "kbd-backlit",
                    "enclosure": "encl-mg-alloy", "gpu_tgp_w": 110},
            skus=[_sku("p16g2-us-5000", "RTX 5000 Ada, 64 GB, 2 TB", "US")],
            specs=[_spec("Processor", "Up to Intel Core i9 HX (14th gen)"), _spec("Graphics", "Up to RTX 5000 Ada Laptop")]),
    _laptop("hp-zbook-fury-16-g11", "HP", "mobile-workstation", "ZBook", "ZBook Fury 16", "G11 (2024)", 2024,
            chassis=(359, 257, 23, 5.5),
            config={"cpu": "intel-i9-14900hx", "gpu": "nv-rtx5000ada-laptop", "memory": "ddr5-5600-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-3200-120-oled", "battery": "batt-80wh",
                    "adapter": "adp-240w", "cooling": "cool-vc-2fan", "keyboard": "kbd-backlit", "gpu_tgp_w": 110},
            skus=[_sku("zbf16g11-us-5000", "RTX 5000 Ada, 64 GB, 2 TB, OLED", "US"),
                  _sku("zbf16g11-uk-2000", "RTX 2000 Ada, 32 GB, 1 TB", "UK",
                       {"gpu": "nv-rtx2000ada-laptop", "memory": "ddr5-5600-sodimm-16", "ssd": "ssd-gen4-1tb",
                        "display": "disp-16-2560-240-ips", "gpu_tgp_w": 80}, keyboard="UK English")],
            specs=[_spec("Processor", "Up to Intel Core i9-14900HX"), _spec("Graphics", "Up to RTX 5000 Ada Laptop")]),
    _laptop("hp-omen-max-16", "HP", "gaming-laptop", "OMEN", "OMEN MAX 16", "2025", 2025,
            chassis=(358, 272, 24, 5.5),
            config={"cpu": "intel-cu9-275hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-5600-sodimm-16",
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-2560-240-ips", "battery": "batt-80wh",
                    "adapter": "adp-330w", "cooling": "cool-vc-3fan"},
            skus=[_sku("omax16-us-5090", "RTX 5090 Laptop, 32 GB, 2 TB", "US")],
            specs=[_spec("Processor", "Up to Intel Core Ultra 9 275HX"), _spec("Graphics", "Up to RTX 5090 Laptop GPU")]),
    _laptop("dell-alienware-18-area51", "Dell", "gaming-laptop", "Alienware", "Alienware 18 Area-51", "2025", 2025,
            chassis=(410, 320, 26, 6),
            config={"cpu": "intel-cu9-275hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-6400-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-18-2560-240-mled", "battery": "batt-99wh",
                    "adapter": "adp-400w", "cooling": "cool-vc-xl-3fan"},
            skus=[_sku("aw18a51-us-5090", "RTX 5090 Laptop, 64 GB, 2 TB", "US")],
            specs=[_spec("Processor", "Up to Intel Core Ultra 9 275HX"), _spec("Graphics", "Up to RTX 5090 Laptop GPU")]),
    _laptop("dell-precision-7680", "Dell", "mobile-workstation", "Precision", "Precision 7680", "2023", 2023,
            flagship=False, chassis=(358, 252, 24, 5.5), status="Discontinued",
            config={"cpu": "intel-i9-14900hx", "gpu": "nv-rtx5000ada-laptop", "memory": "ddr5-5600-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-2560-240-ips", "battery": "batt-80wh",
                    "adapter": "adp-240w", "cooling": "cool-vc-2fan", "keyboard": "kbd-backlit", "gpu_tgp_w": 110},
            skus=[_sku("p7680-us", "RTX 5000 Ada, 64 GB, 2 TB", "US")],
            notes="Successor sold under the Dell Pro Max name; status to be verified.",
            specs=[_spec("Graphics", "Up to RTX 5000 Ada Laptop")]),
    _laptop("apple-macbook-pro-16-m4", "Apple", "creator-laptop", "MacBook Pro", "MacBook Pro 16-inch", "M4 Max (2024)",
            2024, chassis=(356, 248, 14, 2.8),
            config={"cpu": "apple-m4-max", "gpu": "none-gpu", "memory": "lpddr5x-8533-64-unified", "memory_qty": 1,
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-3456-120-xdr", "battery": "batt-99wh",
                    "adapter": "adp-140w-usbc", "cooling": "cool-hp-2fan-slim", "keyboard": "kbd-backlit",
                    "io_left": "io-usbc-tb5", "io_right": "io-usbc-tb5"},
            skus=[_sku("mbp16-m4max-us", "M4 Max, 64 GB, 2 TB", "US")],
            notes="Storage is soldered on the logic board in the real product; the concept models it as a module.",
            specs=[_spec("Chip", "Apple M4 Max"), _spec("Display", '16.2" mini-LED')]),
    _laptop("asus-rog-strix-scar-18-2025", "ASUS", "gaming-laptop", "ROG Strix", "ROG Strix SCAR 18", "2025", 2025,
            chassis=(399, 298, 26, 6),
            config={"cpu": "intel-cu9-275hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-5600-sodimm-32",
                    "ssd": "ssd-gen4-2tb", "display": "disp-18-2560-240-mled", "battery": "batt-90wh",
                    "adapter": "adp-400w", "cooling": "cool-vc-3fan"},
            skus=[_sku("scar18-us-5090", "RTX 5090 Laptop, 64 GB, 2 TB", "US"),
                  _sku("scar18-us-5080", "RTX 5080 Laptop, 32 GB, 1 TB", "US",
                       {"gpu": "nv-rtx5080-laptop", "memory": "ddr5-5600-sodimm-16", "ssd": "ssd-gen4-1tb",
                        "adapter": "adp-330w"}),
                  _sku("scar18-fr-5080", "RTX 5080 Laptop, 32 GB, 1 TB, French keyboard", "EU (FR)",
                       {"gpu": "nv-rtx5080-laptop", "memory": "ddr5-5600-sodimm-16", "ssd": "ssd-gen4-1tb",
                        "adapter": "adp-330w"}, keyboard="French (AZERTY)")],
            specs=[_spec("Processor", "Up to Intel Core Ultra 9 275HX"), _spec("Graphics", "Up to RTX 5090 Laptop GPU"),
                   _spec("Display", '18" 2.5K 240 Hz mini-LED')]),
    _laptop("asus-proart-p16", "ASUS", "creator-laptop", "ProArt", "ProArt P16", "2024", 2024, flagship=False,
            chassis=(355, 246, 17, 4),
            config={"cpu": "amd-r9-hx370", "gpu": "nv-rtx4070-laptop", "memory": "lpddr5x-7500-32", "memory_qty": 1,
                    "ssd": "ssd-gen4-1tb", "display": "disp-16-3200-120-oled", "battery": "batt-90wh",
                    "adapter": "adp-180w", "cooling": "cool-hp-2fan", "keyboard": "kbd-backlit",
                    "platform_limit_w": 115},
            skus=[_sku("proartp16-us", "RTX 4070 Laptop, 32 GB, 1 TB", "US")],
            specs=[_spec("Processor", "AMD Ryzen AI 9 HX 370"), _spec("Graphics", "Up to RTX 4070 Laptop GPU")]),
    _laptop("acer-predator-helios-18-ai", "Acer", "gaming-laptop", "Predator", "Predator Helios 18 AI", "2025", 2025,
            chassis=(404, 313, 25, 6),
            config={"cpu": "intel-cu9-275hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-6400-sodimm-32",
                    "ssd": "ssd-gen5-2tb", "display": "disp-18-3840-240-mled", "battery": "batt-90wh",
                    "adapter": "adp-400w", "cooling": "cool-vc-3fan"},
            skus=[_sku("ph18ai-us-5090", "RTX 5090 Laptop, 64 GB, 2 TB", "US")],
            specs=[_spec("Graphics", "Up to RTX 5090 Laptop GPU")]),
    _laptop("msi-titan-18-hx-ai", "MSI", "gaming-laptop", "Titan", "Titan 18 HX AI", "2025", 2025,
            chassis=(404, 308, 24, 8),
            config={"cpu": "intel-cu9-285hx", "gpu": "nv-rtx5090-laptop", "memory": "ddr5-6400-sodimm-32",
                    "ssd": "ssd-gen5-4tb", "display": "disp-18-3840-240-mled", "battery": "batt-99wh",
                    "adapter": "adp-400w", "cooling": "cool-vc-3fan"},
            skus=[_sku("titan18-us-5090", "RTX 5090 Laptop, 64 GB, 4 TB", "US")],
            specs=[_spec("Processor", "Up to Intel Core Ultra 9 285HX"), _spec("Graphics", "Up to RTX 5090 Laptop GPU")]),
    _laptop("microsoft-surface-laptop-studio-2", "Microsoft", "creator-laptop", "Surface", "Surface Laptop Studio 2",
            "2023", 2023, chassis=(323, 230, 18, 4.5),
            config={"cpu": "intel-i7-13800h", "gpu": "nv-rtx2000ada-laptop", "memory": "lpddr5x-6400-32",
                    "memory_qty": 2, "platform_limit_w": 80, "ssd": "ssd-gen4-1tb", "display": "disp-14-2880-120-oled", "battery": "batt-58wh",
                    "adapter": "adp-140w-usbc", "cooling": "cool-hp-2fan-slim", "keyboard": "kbd-backlit",
                    "io_left": "io-usbc-tb5", "io_right": "io-usbc-tb5"},
            skus=[_sku("sls2-us-2000", "RTX 2000 Ada, 64 GB, 1 TB", "US")],
            specs=[_spec("Processor", "Intel Core i7-13800H"), _spec("Display", '14.4" 120 Hz touch')]),
    _laptop("samsung-galaxy-book4-ultra", "Samsung", "creator-laptop", "Galaxy Book", "Galaxy Book4 Ultra", "2024",
            2024, chassis=(355, 250, 17, 4),
            config={"cpu": "intel-cu9-185h", "gpu": "nv-rtx4070-laptop", "memory": "lpddr5x-7467-32", "memory_qty": 1,
                    "gpu_tgp_w": 80, "platform_limit_w": 90,
                    "ssd": "ssd-gen4-1tb", "display": "disp-16-3200-120-oled", "battery": "batt-80wh",
                    "adapter": "adp-140w-usbc", "cooling": "cool-hp-2fan-slim", "keyboard": "kbd-backlit"},
            skus=[_sku("gb4u-us-4070", "RTX 4070 Laptop, 32 GB, 1 TB", "US"),
                  _sku("gb4u-kr-4070", "RTX 4070 Laptop, 32 GB, 1 TB, Korean keyboard", "KR",
                       keyboard="Korean")],
            specs=[_spec("Processor", "Intel Core Ultra 9 185H"), _spec("Graphics", "RTX 4070 Laptop GPU")]),
    _laptop("razer-blade-16-2025", "Razer", "gaming-laptop", "Blade", "Blade 16", "2025", 2025,
            chassis=(355, 245, 14.5, 3.5),
            config={"cpu": "amd-r9-hx370", "gpu": "nv-rtx5090-laptop", "memory": "lpddr5x-7500-32", "memory_qty": 1,
                    "gpu_tgp_w": 160, "platform_limit_w": 200,
                    "ssd": "ssd-gen4-2tb", "display": "disp-16-2560-240-ips", "battery": "batt-90wh",
                    "adapter": "adp-280w", "cooling": "cool-vc-2fan-slim", "keyboard": "kbd-backlit"},
            skus=[_sku("blade16-us-5090", "RTX 5090 Laptop, 32 GB, 2 TB", "US")],
            notes="Thin chassis: the concept uses a slim vapor chamber and a low-profile keyboard.",
            specs=[_spec("Processor", "AMD Ryzen AI 9 HX 370"), _spec("Graphics", "Up to RTX 5090 Laptop GPU")]),
    # ----------------------------------------------------------- graphics cards
    _gpu_card("nvidia-geforce-rtx-5090", "NVIDIA", "GeForce RTX 50", "GeForce RTX 5090", "Blackwell (GB202)", 2025,
              config={"gpu": "nv-gb202-5090", "vram": "gddr7-16gb", "vram_qty": 16, "gpu-cooler": "gcool-fe-2slot",
                      "power-conn": "conn-12v2x6", "vrm_phases": 30},
              skus=[_sku("rtx5090-fe", "Founders Edition", "Global")],
              specs=[_spec("Architecture", "Blackwell"), _spec("CUDA cores", "21,760"),
                     _spec("Memory", "32 GB GDDR7, 512-bit"), _spec("Total graphics power", "575 W")]),
    _gpu_card("nvidia-geforce-rtx-5080", "NVIDIA", "GeForce RTX 50", "GeForce RTX 5080", "Blackwell (GB203)", 2025,
              flagship=False,
              config={"gpu": "nv-gb203-5080", "vram": "gddr7-16gb", "vram_qty": 8, "gpu-cooler": "gcool-fe-2slot",
                      "power-conn": "conn-12v2x6", "vrm_phases": 20},
              skus=[_sku("rtx5080-fe", "Founders Edition", "Global")],
              specs=[_spec("Architecture", "Blackwell"), _spec("CUDA cores", "10,752"),
                     _spec("Memory", "16 GB GDDR7, 256-bit"), _spec("Total graphics power", "360 W")]),
    _gpu_card("nvidia-rtx-pro-6000-blackwell", "NVIDIA", "RTX PRO Blackwell", "RTX PRO 6000 Blackwell Workstation Edition",
              "Blackwell (GB202)", 2025,
              config={"gpu": "nv-gb202-pro6000", "vram": "gddr7-24gb", "vram_qty": 32, "gpu-cooler": "gcool-fe-2slot",
                      "power-conn": "conn-12v2x6", "vrm_phases": 30},
              skus=[_sku("rtxpro6000-ws", "Workstation Edition", "Global")],
              notes="32 memory devices in clamshell; the concept places half on the rear of the PCB.",
              specs=[_spec("Architecture", "Blackwell"), _spec("Memory", "96 GB GDDR7 with ECC"),
                     _spec("Board power", "600 W")]),
    _gpu_card("amd-radeon-rx-9070-xt", "AMD", "Radeon RX 9000", "Radeon RX 9070 XT", "RDNA 4 (Navi 48)", 2025,
              config={"gpu": "amd-navi48-9070xt", "vram": "gddr6-16gb", "vram_qty": 8,
                      "gpu-cooler": "gcool-3fan-3slot", "power-conn": "conn-8pin-x2", "vrm_phases": 16,
                      "card_l": 300, "card_h": 125, "slots": 3, "pcb_l": 220},
              skus=[_sku("rx9070xt-ref", "16 GB, partner-board reference concept", "Global")],
              notes="Sold through board partners; the concept follows a typical 3-fan partner layout.",
              specs=[_spec("Architecture", "RDNA 4"), _spec("Stream processors", "4,096"),
                     _spec("Memory", "16 GB GDDR6, 256-bit"), _spec("Total board power", "304 W")]),
    _gpu_card("amd-radeon-rx-7900-xtx", "AMD", "Radeon RX 7000", "Radeon RX 7900 XTX", "RDNA 3 (Navi 31)", 2022,
              flagship=False,
              config={"gpu": "amd-navi31-7900xtx", "vram": "gddr6-16gb", "vram_qty": 12,
                      "gpu-cooler": "gcool-3fan-3slot", "power-conn": "conn-8pin-x2", "vrm_phases": 20,
                      "card_l": 287, "card_h": 123, "slots": 3, "pcb_l": 260},
              skus=[_sku("rx7900xtx-ref", "Reference board", "Global")],
              specs=[_spec("Architecture", "RDNA 3"), _spec("Memory", "24 GB GDDR6, 384-bit"),
                     _spec("Total board power", "355 W")]),
    # ----------------------------------------------------------- CPUs
    _product("amd-ryzen-9-9950x3d", "AMD", "cpu", "Ryzen 9000", "Ryzen 9 9950X3D", "Zen 5 (Granite Ridge)", 2025,
             flagship=True, template="cpu-package",
             config={"substrate": "cpu-substrate-am5", "ihs": "cpu-ihs-am5", "ccd": "die-ccd-zen5", "ccd_qty": 2,
                     "iod": "die-iod-6nm", "vcache": "die-vcache-64mb", "tdp_w": 170},
             skus=[_sku("9950x3d-box", "Boxed processor", "Global")],
             specs=[_spec("Cores / threads", "16 / 32"), _spec("Default TDP", "170 W"), _spec("Socket", "AM5")]),
    _product("amd-ryzen-ai-max-plus-395", "AMD", "cpu", "Ryzen AI Max", "Ryzen AI Max+ 395", "Zen 5 + RDNA 3.5 (Strix Halo)",
             2025, flagship=True, template=None,
             specs=[_spec("Cores", "16"), _spec("Integrated graphics", "Radeon 8060S (40 CU)")],
             skus=[_sku("aimax395-oem", "OEM processor", "Global")]),
    _product("nvidia-grace-cpu-superchip", "NVIDIA", "cpu", "Grace", "Grace CPU Superchip", "Arm Neoverse V2", 2023,
             flagship=True, template=None, specs=[_spec("Cores", "144 (two dies)"), _spec("Memory", "LPDDR5X")],
             skus=[_sku("grace-superchip", "Superchip module", "Global")]),
    # ----------------------------------------------------------- AI accelerators
    _product("nvidia-h100-sxm5", "NVIDIA", "ai-accelerator", "Hopper", "H100 SXM5", "Hopper (GH100)", 2022,
             flagship=False, template=None,
             specs=[_spec("Memory", "80 GB HBM3"), _spec("Max power", "700 W")],
             skus=[_sku("h100-sxm5-80", "SXM5 80 GB", "Global")]),
    _product("nvidia-b200", "NVIDIA", "ai-accelerator", "Blackwell", "B200", "Blackwell", 2024, flagship=True,
             template=None, specs=[_spec("Memory", "HBM3e"), _spec("Form factor", "SXM module (HGX)")],
             skus=[_sku("b200-sxm", "SXM module", "Global")]),
    _product("amd-instinct-mi300x", "AMD", "ai-accelerator", "Instinct", "Instinct MI300X", "CDNA 3", 2023,
             flagship=False, template=None,
             specs=[_spec("Memory", "192 GB HBM3"), _spec("Board power", "750 W")],
             skus=[_sku("mi300x-oam", "OAM module", "Global")]),
    _product("amd-instinct-mi355x", "AMD", "ai-accelerator", "Instinct", "Instinct MI355X", "CDNA 4", 2025,
             flagship=True, template=None, specs=[_spec("Memory", "288 GB HBM3E")],
             skus=[_sku("mi355x-oam", "OAM module", "Global")]),
    # ----------------------------------------------------------- server boards and racks
    _product("concept-2p-sp5-server-board", "AMD", "server-board", "EPYC platform", "2P SP5 reference server board",
             "EPYC 9005 (Zen 5)", 2025, flagship=False, status="Internal Concept", template="server-board",
             params={}, config={"cpu": "amd-epyc-9965", "cpu_qty": 2, "memory": "ddr5-6400-rdimm-64",
                                "dimms_per_cpu": 12, "cpu-cooler": "hs-sp5-2u", "board_w": 420, "board_d": 330,
                                "chassis_h": 87, "pcie_slots": 4, "vrm_phases": 16, "psu_w": 2400},
             skus=[_sku("sp5-2p-2u-9965", "2U, 2 × EPYC 9965, 1.5 TB", "Global"),
                   _sku("sp5-2p-1u-9575f", "1U, 2 × EPYC 9575F, 1.5 TB", "Global",
                        {"cpu": "amd-epyc-9575f", "cpu-cooler": "hs-sp5-1u", "chassis_h": 43.5})],
             notes="Internal concept, not a product. Built to exercise the server-board template."),
    _product("nvidia-gb200-nvl72", "NVIDIA", "rack-platform", "Blackwell", "GB200 NVL72", "Grace Blackwell", 2024,
             flagship=True, template=None,
             specs=[_spec("GPUs / CPUs", "72 Blackwell GPUs, 36 Grace CPUs"), _spec("Cooling", "Liquid-cooled rack")],
             skus=[_sku("gb200-nvl72-rack", "Full rack", "Global")]),
    _product("amd-helios-rack", "AMD", "rack-platform", "Instinct", "Helios rack", "Instinct MI400 series", 2026,
             flagship=True, status="Announced", template=None,
             specs=[_spec("Accelerators", "Instinct MI400 series")],
             skus=[_sku("helios-rack", "Full rack", "Global")],
             notes="Announced for 2026; check current availability before relying on this record."),
]
