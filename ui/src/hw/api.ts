// Client for the engineering Library and hardware projects (/api/hw).
import { ApiError } from "../api";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Any = any;

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = typeof data === "object" && data ? (data as { detail?: unknown }).detail : data;
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), res.status);
  }
  return data as T;
}

export type Summary = {
  id: string; brand: string; category: string; family: string; model: string; generation: string; release_year: number;
  flagship: boolean; status: string; regions: string[]; template: string | null; model_code: string; last_verified: string | null;
  origin: string; sku_count: number; skus: { id: string; name: string; region: string; revision: string }[];
  cpus: string[]; gpus: string[]; assets: Record<string, boolean>; asset_count: number; search: string; headline: string;
};
export type CatalogResp = {
  version: string; brands: { name: string; kind: string }[]; categories: { id: string; label: string }[];
  statuses: string[]; evidence: string[]; asset_labels: Record<string, string>;
  templates: Record<string, { label: string; assets: string[]; subsystems: string[] }>;
  subsystem_labels: Record<string, string>; products: Summary[];
};
export type Part = { id: string; cls: string; name: string; manufacturer: string; mpn: string; power_w: number; mass_g: number;
  dims: number[]; cost_usd: number; evidence: string; attrs: Record<string, Any> };
export type Pkg = Any;

const P = "/api/hw";
const q = (o: Record<string, string | undefined | null>) => {
  const s = Object.entries(o).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v as string)}`).join("&");
  return s ? `?${s}` : "";
};

export const hw = {
  catalog: () => req<CatalogResp>("GET", `${P}/catalog`),
  parts: () => req<{ parts: Part[]; swappable: Record<string, { label: string }> }>("GET", `${P}/parts`),
  product: (pid: string) => req<{ product: Any; summary: Summary }>("GET", `${P}/catalog/${pid}`),
  productPkg: (pid: string, sku?: string, rev?: string) => req<Pkg>("GET", `${P}/catalog/${pid}/package${q({ sku, rev })}`),
  addBrand: (name: string, kind: string) => req<Any>("POST", `${P}/catalog/brands`, { name, kind }),
  addProduct: (rec: Any) => req<Any>("POST", `${P}/catalog/products`, rec),
  bulkImport: (payload: string, format: string) => req<{ added: string[]; errors: string[] }>("POST", `${P}/catalog/import`, { payload, format }),
  preview: (body: Any) => req<Any>("POST", `${P}/copy/preview`, body),
  projects: () => req<Any[]>("GET", `${P}/projects`),
  createProject: (body: Any) => req<Any>("POST", `${P}/projects`, body),
  project: (hid: string) => req<Any>("GET", `${P}/projects/${hid}`),
  projectPkg: (hid: string, variant?: string) => req<Pkg>("GET", `${P}/projects/${hid}/package${q({ variant })}`),
  config: (hid: string, body: Any) => req<Any>("PATCH", `${P}/projects/${hid}/config`, body),
  identity: (hid: string, body: Any) => req<Any>("PUT", `${P}/projects/${hid}/identity`, body),
  addVariant: (hid: string, body: Any) => req<Any>("POST", `${P}/projects/${hid}/variants`, body),
  delVariant: (hid: string, vid: string) => req<Any>("DELETE", `${P}/projects/${hid}/variants/${vid}`),
  schematic: (hid: string, body: Any) => req<Any>("POST", `${P}/projects/${hid}/schematic`, body),
  calc: (hid: string, body: Any) => req<Any>("POST", `${P}/projects/${hid}/calc`, body),
  resolve: (hid: string, fid: string, note = "") => req<Any>("POST", `${P}/projects/${hid}/flags/${fid}/resolve`, { note }),
  regenerate: (hid: string, variant?: string) => req<Any>("POST", `${P}/projects/${hid}/drawings/regenerate`, { variant }),
  compare: (hid: string) => req<Any[]>("GET", `${P}/projects/${hid}/compare`),
  workflow: (hid: string, body: Any) => req<Any>("POST", `${P}/projects/${hid}/workflow`, body),
  exportUrl: (hid: string, variant?: string) => `${P}/projects/${hid}/export${q({ variant })}`,
  releaseUrl: (hid: string, n: number) => `${P}/projects/${hid}/releases/${n}`,
  svgUrl: (base: string, kind: string, key: string, extra: string) => `${base}/svg/${kind}/${key}${extra}`,
  fileUrl: (base: string, kind: string, extra: string) => `${base}/file/${kind}${extra}`,
  text: (url: string) => req<string>("GET", url),
};

export const fmt = (v: unknown, digits = 2) =>
  v === null || v === undefined ? "—" : typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(digits)) : String(v);

export const statusClass = (s: string) =>
  s === "Pass" ? "ok" : s === "Fail" ? "error" : s === "Needs Review" || s === "Pass with warnings" ? "warning" : "";
