"""Component parts used by the engineering Library.

Every value here is an engineering estimate unless `evidence` says otherwise. Headline figures
(core counts, memory size, rated board power) follow public manufacturer announcements, but they
have not been checked against datasheets in this release, so they carry the evidence status
"Estimated". Package dimensions, masses and unit costs are illustrative planning values.

Dimensions are millimetres as (w, d, h); power is watts; mass is grams; cost is USD.
"""
from __future__ import annotations

from typing import Any

E = "Estimated"


def _part(pid: str, cls: str, name: str, mfr: str, *, mpn: str = "", power: float = 0.0, mass: float = 0.0,
          dims: tuple[float, float, float] = (10, 10, 1), cost: float = 0.0, evidence: str = E,
          **attrs: Any) -> dict[str, Any]:
    return {"id": pid, "cls": cls, "name": name, "manufacturer": mfr, "mpn": mpn,
            "power_w": power, "mass_g": mass, "dims": list(dims), "cost_usd": cost,
            "evidence": evidence, "attrs": attrs}


PARTS_LIST: list[dict[str, Any]] = [
    # ---- mobile CPUs (power = sustained package power used for sizing)
    _part("intel-cu9-275hx", "cpu", "Intel Core Ultra 9 275HX", "Intel", power=55, mass=12, dims=(37.5, 45, 2.2),
          cost=590, turbo_w=160, cores=24, mem_types=["DDR5"], mem_max_mts=6400, gpu_lanes=16, tj_max=105),
    _part("intel-cu9-285hx", "cpu", "Intel Core Ultra 9 285HX", "Intel", power=55, mass=12, dims=(37.5, 45, 2.2),
          cost=640, turbo_w=160, cores=24, mem_types=["DDR5"], mem_max_mts=6400, gpu_lanes=16, tj_max=105),
    _part("intel-i9-14900hx", "cpu", "Intel Core i9-14900HX", "Intel", power=55, mass=12, dims=(37.5, 45, 2.2),
          cost=520, turbo_w=157, cores=24, mem_types=["DDR5"], mem_max_mts=5600, gpu_lanes=16, tj_max=100),
    _part("intel-cu9-185h", "cpu", "Intel Core Ultra 9 185H", "Intel", power=45, mass=8, dims=(25, 50, 1.8),
          cost=450, turbo_w=115, cores=16, mem_types=["LPDDR5X", "DDR5"], mem_max_mts=7467, gpu_lanes=8, tj_max=110),
    _part("intel-i7-13800h", "cpu", "Intel Core i7-13800H", "Intel", power=45, mass=8, dims=(25, 50, 1.8),
          cost=380, turbo_w=115, cores=14, mem_types=["LPDDR5X", "DDR5"], mem_max_mts=6400, gpu_lanes=8, tj_max=100),
    _part("amd-r9-hx370", "cpu", "AMD Ryzen AI 9 HX 370", "AMD", power=54, mass=8, dims=(25, 35, 1.6),
          cost=480, turbo_w=54, cores=12, mem_types=["LPDDR5X", "DDR5"], mem_max_mts=7500, gpu_lanes=8, tj_max=100),
    _part("amd-r9-9955hx3d", "cpu", "AMD Ryzen 9 9955HX3D", "AMD", power=55, mass=12, dims=(40, 40, 2.4),
          cost=610, turbo_w=75, cores=16, mem_types=["DDR5"], mem_max_mts=5600, gpu_lanes=16, tj_max=100),
    _part("apple-m4-max", "cpu", "Apple M4 Max (16-core CPU, 40-core GPU)", "Apple", power=70, mass=20,
          dims=(45, 50, 1.6), cost=900, turbo_w=90, cores=16, mem_types=["LPDDR5X-unified"], mem_max_mts=8533,
          gpu_lanes=0, tj_max=105, integrated_gpu=True),
    # ---- server CPUs
    _part("amd-epyc-9965", "cpu", "AMD EPYC 9965", "AMD", power=500, mass=120, dims=(72, 75.4, 6.5), cost=14800,
          cores=192, mem_types=["DDR5-RDIMM"], mem_max_mts=6400, gpu_lanes=128, tj_max=95, socket="SP5"),
    _part("amd-epyc-9575f", "cpu", "AMD EPYC 9575F", "AMD", power=400, mass=120, dims=(72, 75.4, 6.5), cost=11800,
          cores=64, mem_types=["DDR5-RDIMM"], mem_max_mts=6400, gpu_lanes=128, tj_max=95, socket="SP5"),
    # ---- laptop GPUs (power = maximum graphics power incl. dynamic boost)
    _part("nv-rtx5090-laptop", "gpu", "NVIDIA GeForce RTX 5090 Laptop GPU", "NVIDIA", power=175, mass=30,
          dims=(42, 42, 2.4), cost=1150, vram_gb=24, vram_type="GDDR7", lanes=16, tj_max=87, rth_jc=0.10),
    _part("nv-rtx5080-laptop", "gpu", "NVIDIA GeForce RTX 5080 Laptop GPU", "NVIDIA", power=175, mass=28,
          dims=(40, 40, 2.4), cost=780, vram_gb=16, vram_type="GDDR7", lanes=16, tj_max=87, rth_jc=0.10),
    _part("nv-rtx5070ti-laptop", "gpu", "NVIDIA GeForce RTX 5070 Ti Laptop GPU", "NVIDIA", power=140, mass=24,
          dims=(37.5, 37.5, 2.2), cost=520, vram_gb=12, vram_type="GDDR7", lanes=8, tj_max=87, rth_jc=0.10),
    _part("nv-rtx4070-laptop", "gpu", "NVIDIA GeForce RTX 4070 Laptop GPU", "NVIDIA", power=115, mass=22,
          dims=(35, 35, 2.2), cost=420, vram_gb=8, vram_type="GDDR6", lanes=8, tj_max=87, rth_jc=0.10),
    _part("nv-rtx5000ada-laptop", "gpu", "NVIDIA RTX 5000 Ada Generation Laptop GPU", "NVIDIA", power=175, mass=30,
          dims=(42, 42, 2.4), cost=1900, vram_gb=16, vram_type="GDDR6", lanes=16, tj_max=87, rth_jc=0.10),
    _part("nv-rtx2000ada-laptop", "gpu", "NVIDIA RTX 2000 Ada Generation Laptop GPU", "NVIDIA", power=80, mass=18,
          dims=(33, 33, 2.0), cost=610, vram_gb=8, vram_type="GDDR6", lanes=8, tj_max=87, rth_jc=0.10),
    _part("none-gpu", "gpu", "No discrete GPU", "-", power=0, mass=0, dims=(0, 0, 0), cost=0, vram_gb=0,
          vram_type="", lanes=0, tj_max=0, placeholder=True),
    # ---- desktop / workstation GPU silicon (used on graphics-card assemblies)
    _part("nv-gb202-5090", "gpu", "NVIDIA GB202 (GeForce RTX 5090)", "NVIDIA", power=575, mass=60,
          dims=(55, 55, 3.2), cost=1400, vram_gb=32, vram_type="GDDR7", bus_bits=512, data_rate_gbps=28,
          lanes=16, pcie_gen=5, tj_max=90, cores=21760, rth_jc=0.015),
    _part("nv-gb203-5080", "gpu", "NVIDIA GB203 (GeForce RTX 5080)", "NVIDIA", power=360, mass=50,
          dims=(50, 50, 3.0), cost=650, vram_gb=16, vram_type="GDDR7", bus_bits=256, data_rate_gbps=30,
          lanes=16, pcie_gen=5, tj_max=90, cores=10752),
    _part("nv-gb202-pro6000", "gpu", "NVIDIA GB202 (RTX PRO 6000 Blackwell)", "NVIDIA", power=600, mass=60,
          dims=(55, 55, 3.2), cost=6500, vram_gb=96, vram_type="GDDR7", bus_bits=512, data_rate_gbps=28,
          lanes=16, pcie_gen=5, tj_max=90, cores=24064, rth_jc=0.015),
    _part("amd-navi48-9070xt", "gpu", "AMD Navi 48 (Radeon RX 9070 XT)", "AMD", power=304, mass=45,
          dims=(45, 45, 2.8), cost=420, vram_gb=16, vram_type="GDDR6", bus_bits=256, data_rate_gbps=20,
          lanes=16, pcie_gen=5, tj_max=95, cores=4096),
    _part("amd-navi31-7900xtx", "gpu", "AMD Navi 31 (Radeon RX 7900 XTX)", "AMD", power=355, mass=55,
          dims=(55, 55, 3.0), cost=520, vram_gb=24, vram_type="GDDR6", bus_bits=384, data_rate_gbps=20,
          lanes=16, pcie_gen=4, tj_max=110, cores=6144),
    # ---- graphics memory devices
    _part("gddr7-16gb", "vram", "GDDR7 16 Gb device", "Memory vendor", power=2.5, mass=1.5, dims=(12, 14, 1.1),
          cost=9, density_gbit=16),
    _part("gddr7-24gb", "vram", "GDDR7 24 Gb device", "Memory vendor", power=2.8, mass=1.5, dims=(12, 14, 1.1),
          cost=14, density_gbit=24),
    _part("gddr6-16gb", "vram", "GDDR6 16 Gb device", "Memory vendor", power=2.2, mass=1.5, dims=(12, 14, 1.1),
          cost=6, density_gbit=16),
    # ---- system memory
    _part("ddr5-5600-sodimm-16", "memory", "DDR5-5600 SO-DIMM 16 GB", "Memory vendor", power=3.5, mass=10,
          dims=(69.6, 30, 3.5), cost=45, size_gb=16, mem_type="DDR5", mts=5600, form="SO-DIMM", bus_bits=64),
    _part("ddr5-5600-sodimm-32", "memory", "DDR5-5600 SO-DIMM 32 GB", "Memory vendor", power=4.0, mass=10,
          dims=(69.6, 30, 3.5), cost=85, size_gb=32, mem_type="DDR5", mts=5600, form="SO-DIMM", bus_bits=64),
    _part("ddr5-6400-sodimm-32", "memory", "DDR5-6400 SO-DIMM 32 GB", "Memory vendor", power=4.2, mass=10,
          dims=(69.6, 30, 3.5), cost=98, size_gb=32, mem_type="DDR5", mts=6400, form="SO-DIMM", bus_bits=64),
    _part("lpddr5x-8533-32", "memory", "LPDDR5X-8533 package 32 GB", "Memory vendor", power=2.0, mass=3,
          dims=(14, 12.4, 1.0), cost=120, size_gb=32, mem_type="LPDDR5X", mts=8533, form="soldered", bus_bits=128),
    _part("lpddr5x-7500-32", "memory", "LPDDR5X-7500 package 32 GB", "Memory vendor", power=2.0, mass=3,
          dims=(14, 12.4, 1.0), cost=110, size_gb=32, mem_type="LPDDR5X", mts=7500, form="soldered", bus_bits=128),
    _part("lpddr5x-7467-32", "memory", "LPDDR5X-7467 package 32 GB", "Memory vendor", power=2.0, mass=3,
          dims=(14, 12.4, 1.0), cost=108, size_gb=32, mem_type="LPDDR5X", mts=7467, form="soldered", bus_bits=128),
    _part("lpddr5x-6400-32", "memory", "LPDDR5X-6400 package 32 GB", "Memory vendor", power=2.0, mass=3,
          dims=(14, 12.4, 1.0), cost=100, size_gb=32, mem_type="LPDDR5X", mts=6400, form="soldered", bus_bits=64),
    _part("lpddr5x-8533-64-unified", "memory", "Unified LPDDR5X 64 GB (on package)", "Apple", power=3.0, mass=4,
          dims=(14, 12.4, 1.0), cost=260, size_gb=64, mem_type="LPDDR5X-unified", mts=8533, form="on-package", bus_bits=512),
    _part("ddr5-6400-rdimm-64", "memory", "DDR5-6400 RDIMM 64 GB", "Memory vendor", power=11, mass=30,
          dims=(133.35, 6, 31), cost=420, size_gb=64, mem_type="DDR5-RDIMM", mts=6400, form="RDIMM", bus_bits=64),
    # ---- storage
    _part("ssd-gen4-1tb", "ssd", "M.2 2280 PCIe 4.0 NVMe SSD 1 TB", "Storage vendor", power=6, mass=8,
          dims=(22, 80, 2.4), cost=75, size_gb=1000, lanes=4, form="M.2 2280"),
    _part("ssd-gen4-2tb", "ssd", "M.2 2280 PCIe 4.0 NVMe SSD 2 TB", "Storage vendor", power=7, mass=8,
          dims=(22, 80, 2.4), cost=130, size_gb=2000, lanes=4, form="M.2 2280"),
    _part("ssd-gen5-2tb", "ssd", "M.2 2280 PCIe 5.0 NVMe SSD 2 TB", "Storage vendor", power=10, mass=9,
          dims=(22, 80, 2.4), cost=190, size_gb=2000, lanes=4, form="M.2 2280"),
    _part("ssd-gen5-4tb", "ssd", "M.2 2280 PCIe 5.0 NVMe SSD 4 TB", "Storage vendor", power=11, mass=9,
          dims=(22, 80, 2.4), cost=360, size_gb=4000, lanes=4, form="M.2 2280"),
    # ---- displays (dims = panel module)
    _part("disp-16-2560-240-ips", "display", '16" 2560×1600 240 Hz IPS', "Panel vendor", power=7, mass=380,
          dims=(345, 225, 3.2), cost=150, diag_in=16),
    _part("disp-16-3200-120-oled", "display", '16" 3200×2000 120 Hz OLED', "Panel vendor", power=6, mass=300,
          dims=(345, 225, 2.4), cost=240, diag_in=16),
    _part("disp-16-3456-120-xdr", "display", '16.2" 3456×2234 120 Hz mini-LED', "Panel vendor", power=9, mass=420,
          dims=(352, 230, 3.6), cost=300, diag_in=16.2),
    _part("disp-18-2560-240-mled", "display", '18" 2560×1600 240 Hz mini-LED', "Panel vendor", power=12, mass=560,
          dims=(392, 250, 3.8), cost=260, diag_in=18),
    _part("disp-18-3840-240-mled", "display", '18" 3840×2400 240 Hz mini-LED', "Panel vendor", power=14, mass=580,
          dims=(392, 250, 3.8), cost=340, diag_in=18),
    _part("disp-14-2880-120-oled", "display", '14.4" 2400×1600 120 Hz touch', "Panel vendor", power=5, mass=260,
          dims=(310, 205, 2.6), cost=170, diag_in=14.4),
    # ---- batteries
    _part("batt-99wh", "battery", "Li-ion battery pack 99.9 Wh", "Cell vendor", mass=420, dims=(300, 85, 7.2),
          cost=95, wh=99.9, cells="4S2P"),
    _part("batt-90wh", "battery", "Li-ion battery pack 90 Wh", "Cell vendor", mass=380, dims=(290, 80, 7.0),
          cost=85, wh=90, cells="4S2P"),
    _part("batt-80wh", "battery", "Li-ion battery pack 80 Wh", "Cell vendor", mass=340, dims=(280, 75, 6.5),
          cost=75, wh=80, cells="4S2P"),
    _part("batt-58wh", "battery", "Li-ion battery pack 58 Wh", "Cell vendor", mass=250, dims=(240, 70, 6.0),
          cost=60, wh=58, cells="4S1P"),
    # ---- power adapters (external)
    _part("adp-140w-usbc", "adapter", "USB-C PD 140 W adapter", "Adapter vendor", mass=280, dims=(70, 70, 28),
          cost=40, rated_w=140, connector="USB-C"),
    _part("adp-180w", "adapter", "180 W DC adapter", "Adapter vendor", mass=420, dims=(140, 70, 25), cost=45,
          rated_w=180, connector="DC barrel"),
    _part("adp-240w", "adapter", "240 W DC adapter", "Adapter vendor", mass=560, dims=(155, 75, 27), cost=55,
          rated_w=240, connector="DC barrel"),
    _part("adp-280w", "adapter", "280 W DC adapter", "Adapter vendor", mass=640, dims=(160, 80, 28), cost=60,
          rated_w=280, connector="DC barrel"),
    _part("adp-330w", "adapter", "330 W DC adapter", "Adapter vendor", mass=780, dims=(170, 85, 30), cost=70,
          rated_w=330, connector="DC barrel"),
    _part("adp-400w", "adapter", "400 W DC adapter", "Adapter vendor", mass=900, dims=(180, 90, 32), cost=85,
          rated_w=400, connector="DC barrel"),
    # ---- cooling (capacity = sustained heat removal at 25 °C ambient; rth = junction-to-ambient)
    _part("cool-vc-3fan", "cooling", "Vapor chamber, 3 fans", "Thermal vendor", mass=520, dims=(260, 60, 9.0),
          cost=85, capacity_w=250, rth=0.15, fans=3, plate_h=4.0, fan_dims=[75, 75, 9]),
    _part("cool-vc-2fan", "cooling", "Vapor chamber, 2 fans", "Thermal vendor", mass=430, dims=(230, 55, 8.0),
          cost=65, capacity_w=210, rth=0.18, fans=2, plate_h=3.5, fan_dims=[75, 75, 8]),
    _part("cool-hp-2fan", "cooling", "Heat pipes (6), 2 fans", "Thermal vendor", mass=380, dims=(220, 50, 7.0),
          cost=45, capacity_w=170, rth=0.24, fans=2, plate_h=3.5, fan_dims=[70, 70, 7]),
    _part("cool-hp-2fan-slim", "cooling", "Heat pipes (4), 2 slim fans", "Thermal vendor", mass=260,
          dims=(200, 45, 4.5), cost=35, capacity_w=120, rth=0.35, fans=2, plate_h=2.0, fan_dims=[60, 60, 4.5]),
    _part("cool-vc-2fan-slim", "cooling", "Slim vapor chamber, 2 fans", "Thermal vendor", mass=360,
          dims=(220, 50, 5.0), cost=75, capacity_w=175, rth=0.20, fans=2, plate_h=2.5, fan_dims=[70, 70, 5.0]),
    _part("cool-vc-xl-3fan", "cooling", "Vapor chamber XL, 3 fans, 14 mm", "Thermal vendor", mass=640,
          dims=(280, 65, 14), cost=110, capacity_w=290, rth=0.13, fans=3, plate_h=5.0, fan_dims=[80, 80, 14]),
    # graphics-card coolers (dims = fin stack)
    _part("gcool-fe-2slot", "gpu-cooler", "Dual-flow-through cooler, 2-slot", "Thermal vendor", mass=1200,
          dims=(290, 120, 30), cost=120, capacity_w=650, rth=0.08, fans=2, fan_dims=[110, 110, 25]),
    _part("gcool-3fan-3slot", "gpu-cooler", "Triple-fan cooler, 3-slot", "Thermal vendor", mass=1300,
          dims=(300, 120, 50), cost=95, capacity_w=450, rth=0.12, fans=3, fan_dims=[88, 88, 15]),
    _part("gcool-blower-2slot", "gpu-cooler", "Blower cooler, 2-slot", "Thermal vendor", mass=900,
          dims=(250, 100, 30), cost=80, capacity_w=620, rth=0.10, fans=1, fan_dims=[70, 70, 30]),
    _part("hs-sp5-2u", "cpu-cooler", "SP5 heatsink, 2U", "Thermal vendor", mass=900, dims=(78, 120, 64),
          cost=60, capacity_w=500, rth=0.10, fans=0, fan_dims=[0, 0, 0]),
    _part("hs-sp5-1u", "cpu-cooler", "SP5 heatsink, 1U", "Thermal vendor", mass=600, dims=(78, 120, 30),
          cost=55, capacity_w=360, rth=0.14, fans=0, fan_dims=[0, 0, 0]),
    # ---- connectors, power stages, misc
    _part("conn-12v2x6", "power-conn", "12V-2x6 power connector (600 W)", "Connector vendor", mass=6,
          dims=(20, 8, 13), cost=2.5, rated_w=600),
    _part("conn-8pin-x2", "power-conn", "2 × 8-pin PCIe power (300 W)", "Connector vendor", mass=8,
          dims=(42, 10, 13), cost=1.8, rated_w=300),
    _part("conn-8pin-x3", "power-conn", "3 × 8-pin PCIe power (450 W)", "Connector vendor", mass=12,
          dims=(63, 10, 13), cost=2.7, rated_w=450),
    _part("vrm-phase", "vrm", "Power stage (smart power stage + inductor)", "Power vendor", mass=3,
          dims=(8, 10, 5), cost=2.2, current_a=70),
    _part("ec-generic", "ec", "Embedded controller", "EC vendor", power=0.3, mass=1, dims=(10, 10, 1.2), cost=3),
    _part("charger-generic", "charger", "Battery charger IC (narrow VDC)", "Power vendor", power=0.5, mass=1,
          dims=(5, 5, 0.9), cost=2.5),
    _part("wifi7-2230", "wireless", "Wi-Fi 7 + Bluetooth M.2 2230 module", "Wireless vendor", power=3, mass=3,
          dims=(22, 30, 2.4), cost=18),
    _part("spk-2w", "speaker", "Speaker module 2 W", "Audio vendor", power=2, mass=18, dims=(28, 20, 6), cost=3),
    _part("antenna-pifa", "antenna", "Wi-Fi antenna (PIFA)", "RF vendor", mass=2, dims=(30, 6, 1), cost=1.2),
    _part("kbd-per-key-rgb", "keyboard", "Keyboard, per-key RGB", "Input vendor", power=2, mass=220,
          dims=(330, 120, 3.5), cost=28),
    _part("kbd-backlit", "keyboard", "Keyboard, white backlight", "Input vendor", power=0.5, mass=180,
          dims=(300, 110, 3.0), cost=16),
    _part("touchpad-glass", "touchpad", "Glass precision touchpad", "Input vendor", power=0.3, mass=60,
          dims=(150, 90, 3.0), cost=14),
    _part("io-usbc-tb5", "io", "I/O board, 2 × Thunderbolt/USB4 + HDMI", "I/O vendor", power=1, mass=20,
          dims=(18, 60, 8), cost=12, ports=["USB-C (TB)", "USB-C (TB)", "HDMI 2.1"]),
    _part("io-usba-rj45", "io", "I/O board, 2 × USB-A + RJ45 + audio", "I/O vendor", power=1, mass=22,
          dims=(18, 60, 11), cost=9, ports=["USB-A", "USB-A", "RJ45 2.5 GbE", "3.5 mm audio"]),
    _part("mainboard-laptop", "pcb", "Mainboard PCB, 12-layer HDI", "PCB vendor", mass=120, dims=(1, 1, 1.0),
          cost=95, layers=12),
    _part("pcb-gpu-14l", "pcb", "Graphics-card PCB, 14-layer", "PCB vendor", mass=250, dims=(1, 1, 1.6), cost=70,
          layers=14),
    _part("pcb-server-16l", "pcb", "Server mainboard PCB, 16-layer", "PCB vendor", mass=1400, dims=(1, 1, 2.4),
          cost=420, layers=16),
    _part("encl-al-unibody", "enclosure", "Aluminium enclosure set (bottom cover, deck, lid)", "Mechanical vendor",
          mass=650, dims=(1, 1, 1), cost=95, material="Al 6063"),
    _part("encl-mg-alloy", "enclosure", "Magnesium alloy enclosure set", "Mechanical vendor", mass=520,
          dims=(1, 1, 1), cost=120, material="Mg AZ91D"),
    _part("screw-m2x3", "fastener", "Screw M2 × 3 mm", "Fastener vendor", mass=0.2, dims=(2, 2, 3), cost=0.03),
    _part("screw-m25x5", "fastener", "Screw M2.5 × 5 mm", "Fastener vendor", mass=0.4, dims=(2.5, 2.5, 5),
          cost=0.04),
    _part("bracket-io-2slot", "bracket", "I/O bracket, 2-slot, 3 × DP + 1 × HDMI", "Mechanical vendor", mass=45,
          dims=(4, 40, 120), cost=3, ports=["DP 2.1", "DP 2.1", "DP 2.1", "HDMI 2.1"]),
    _part("backplate-al", "backplate", "Backplate, aluminium", "Mechanical vendor", mass=180, dims=(1, 1, 2), cost=8),
    _part("cpu-substrate-am5", "substrate", "AM5 package substrate (LGA1718)", "AMD", mass=8, dims=(40, 40, 1.2),
          cost=12),
    _part("cpu-ihs-am5", "ihs", "Integrated heat spreader", "AMD", mass=22, dims=(40, 40, 2.4), cost=4),
    _part("die-ccd-zen5", "die", "Zen 5 CCD (8 cores)", "AMD", power=60, mass=0.2, dims=(10, 7, 0.8), cost=45),
    _part("die-iod-6nm", "die", "I/O die", "AMD", power=25, mass=0.4, dims=(12.5, 10, 0.8), cost=20),
    _part("die-vcache-64mb", "die", "3D V-Cache die (64 MB)", "AMD", power=5, mass=0.1, dims=(10, 7, 0.3), cost=25),
    _part("dimm-slot", "connector", "DIMM slot", "Connector vendor", mass=12, dims=(140, 7, 8), cost=1.5),
    _part("pcie-x16-slot", "connector", "PCIe x16 slot", "Connector vendor", mass=10, dims=(89, 8, 11), cost=1.8),
]

PARTS: dict[str, dict[str, Any]] = {p["id"]: p for p in PARTS_LIST}

# Classes a user may swap in a project, with the compatibility attribute that must match.
SWAPPABLE: dict[str, dict[str, Any]] = {
    "cpu": {"label": "Processor"}, "gpu": {"label": "Graphics"}, "memory": {"label": "Memory module"},
    "ssd": {"label": "Storage"}, "display": {"label": "Display"}, "battery": {"label": "Battery"},
    "adapter": {"label": "Power adapter"}, "cooling": {"label": "Cooling module"},
    "gpu-cooler": {"label": "Graphics cooler"}, "cpu-cooler": {"label": "CPU heatsink"},
    "power-conn": {"label": "Power connector"}, "vram": {"label": "Graphics memory device"},
    "keyboard": {"label": "Keyboard"}, "enclosure": {"label": "Enclosure"},
}


def part(pid: str) -> dict[str, Any]:
    try:
        return PARTS[pid]
    except KeyError:
        raise KeyError(f"Unknown part {pid!r}") from None


def alternatives(pid: str) -> list[str]:
    """Other parts of the same class and form (approved alternatives for the BOM)."""
    p = part(pid)
    form = p["attrs"].get("form")
    out = []
    for q in PARTS_LIST:
        if q["id"] == pid or q["cls"] != p["cls"] or q["attrs"].get("placeholder"):
            continue
        if form and q["attrs"].get("form") != form:
            continue
        out.append(q["id"])
    return out[:4]
