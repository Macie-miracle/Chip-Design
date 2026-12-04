# Engineering Library

The **Library** tab is a reusable engineering asset library for laptops, CPUs, GPUs, AI accelerators, server
boards and rack platforms. It follows one workflow:

**Browse → Inspect → Copy to Project → Customize → Validate → Release**

![Catalog](screenshots/lib-catalog.png)

## What is in the catalog

- Hierarchy: **Brand → Category → Family → Model → SKU → Revision**. Catalog version `2026.12.0`:
  29 products and 36 SKUs from Lenovo, HP, Dell, Apple, ASUS, Acer, MSI, Microsoft, Samsung, Razer, NVIDIA and AMD,
  plus an internal two-socket server board concept.
- Each product keeps separate fields for the **commercial model name**, the **manufacturer model code**, the
  **orderable SKU** and the **internal project SKU**.
- Statuses: Released, Announced, Roadmap, Discontinued, Internal Concept.
  Evidence levels: Manufacturer-verified, Measured, Estimated, Concept.
- **Honesty rules.** Specifications are marked *Estimated* and "not yet verified" until someone checks them
  against manufacturer data. Manufacturer model codes and orderable SKUs are left blank ("Not verified") rather
  than guessed. All engineering assets for commercial products (3D, drawings, schematics, BOM) are
  **Reference Concepts** generated from public specifications. They are not the manufacturer's design data and
  are not for manufacture.
- 21 products have full engineering assets: 14 laptops, 5 graphics cards, 1 desktop CPU package and the
  server board. The others (Ryzen AI Max+, Grace, H100, B200, MI300X, MI355X, GB200 NVL72, AMD Helios) are catalog
  records, and the Library marks which assets still need reference data.

## Inspect

Search covers brand, model, SKU, CPU, GPU, architecture, part number and asset (for example "5090 thermal").
Filters cover brand, category, year, region, flagship, status and asset availability, with table and card views.

Product tabs: **Overview, 3D Assembly, 2D Drawings, Schematics, Calculations, BOM, SKU Variants, History.**

![Product page](screenshots/lib-product.png)

- **One geometry source.** Every assembly is built from true-scale parametric parts (mm). The same geometry feeds
  the 3D viewer (rotate, zoom, explode, section, isolate, measure), the 2D drawing set (six orthographic views,
  section A-A, exploded and detail views, dimensions with tolerances, balloons, mount-hole table) and the clash,
  envelope, keep-out and mounting checks.
- **Cross-highlighting.** Selecting a BOM line highlights the same part in the 3D view, the drawings and the
  schematic, and shows its designators.
- **Schematics.** Multi-sheet block-level schematics with net labels, cross-sheet references, ERC (unconnected
  pins, single-connection nets, undriven power rails, duplicate designators, connector pin checks) and interface
  checks (memory type, PCIe lanes).
- **Calculations.** Power budget, battery and airline limit, thermal margin, mechanical mass and centre of gravity,
  memory bandwidth and BOM cost. Every input shows where it came from (a linked part, a configuration value or a
  manual entry). Results are Pass, Pass with warnings, Fail or Needs Review.

![BOM cross-highlight](screenshots/lib-bom.png)

## Copy to Project

Copy from the product page, from a SKU, or from a single asset. There are three scopes:

| Scope | Copies |
|---|---|
| Full product template | Product revision, SKU configuration, every linked asset and the BOM |
| Selected assembly | A subsystem (cooling, chassis, main board, display, …) plus the subsystems it depends on |
| Selected assets | Particular drawing views, schematic sheets, calculation notes or BOM sections |

Before anything is created, a preview lists the selected items, the dependencies that come along and any
missing references. The project records its source (product, SKU, product revision, SKU revision, package
hash and catalog version), and the Library source is never changed by project edits.

![Copy preview](screenshots/lib-copy.png)

## Customize and validate

- **Configure.** Swap the CPU, GPU, memory, storage, display, battery, adapter, cooling, keyboard, enclosure and
  more, using approved alternatives. Change the base model, which every SKU inherits, or override a single SKU.
- **2D layout.** Drag components and mounting holes on the main board. Keep-outs, mount conflicts and clashes are
  checked live, and the move flows through to the 3D view and the drawings.
- **Variant matrix.** Add and remove SKUs, compare them side by side, and set identity (brand, family, model,
  internal SKU prefix, revision). SKU codes must be unique across the project and the Library. Mark a flagship
  when publishing.
- **Impact flags.** Each change compares per-asset content hashes against the project baseline. For example,
  a GPU swap flags the BOM, the power, thermal and cost calculations, the fit and layout checks, the affected
  schematic sheets and the drawings. Calculations refresh at once. A flag can be cleared only when the checks
  behind it pass. Clearing a drawings flag regenerates the drawing set and raises its revision.

![2D layout editor](screenshots/lib-layout.png)

## Release

The approval workflow is **Draft → In review → Approved → Released**. Each action records the person's name.
Release is blocked while flags are open, errors remain or drawings are stale. A release creates `Rnn.zip`
containing, for every SKU:

- the drawing set (SVG and DXF)
- the schematic sheets (SVG) and a netlist
- the BOM (CSV)
- calculation notes (Markdown and JSON)
- the assembly (glTF 2.0)
- a configuration summary

All of these carry the same revision ID. A manifest records the source lineage and package hashes.
A release can also be published back to the Library as a **new product family**, a **new SKU** under an existing
product, or a **new revision** of an existing SKU.

![Review and release](screenshots/lib-review.png)

## Exports

| Format | Where | Notes |
|---|---|---|
| SVG drawing sheet | Product and project | Title block, revision, Reference Concept stamp |
| DXF (R12 ASCII) | Product and project | Geometry on layer 0, text on layer TEXT |
| PDF | Browser print of the SVG sheet | Native PDF export is planned |
| glTF 2.0 | Product and project | Embedded buffer, one node per part, true-scale metres |
| CSV BOM | Product and project | Item, designators, cost, evidence, alternatives, revision |
| STEP | — | Planned (needs an OpenCascade-based exporter) |

## Data and API

- The seed catalog is code (`service/workbench/hw/catalog_seed.py`). Administrator additions, bulk imports and
  published releases go to `<data>/library/catalog_user.json`. Hardware projects live in `<data>/hwprojects/`.
- REST API under `/api/hw` (catalog, packages, SVG/DXF/glTF/CSV files, copy preview, projects, config, variants,
  flags, workflow, releases). See `service/workbench/hw/routes.py`.
- Bulk import accepts CSV (`brand, category, family, model, generation, release_year, status, flagship, sku_id,
  sku_name, region, specs`) or a JSON list of products.

## Tests

- `service/tests/test_hw.py` (12 tests): catalog coverage, clash-free seed SKUs, BOM-to-schematic-to-geometry
  links, assembly copy dependencies, source left intact, component-change flags, mount move and regeneration,
  SKU uniqueness, Draft→Release with matching revision IDs in every file, publishing modes, bulk import and
  export formats.
- `ui/e2e/library-ui.mjs` (21 browser checks): the same workflow driven through the UI.

## Known limits

- Geometry is box-level and the schematics are block-level reference concepts. Neither is a board layout or a
  vendor schematic.
- Thermal and power figures are first-order engineering estimates (steady-state resistance network), not CFD or
  electrical simulation.
- Any name typed into the approval field is recorded. There are no user accounts or roles yet.
