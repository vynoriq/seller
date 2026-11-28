export interface Kpi { orders: number; sales: number; units?: number }
export interface Listing {
  sku: string; name: string; asin: string; product_type: string; price: number | null; status: string[]; image: string | null;
  fees: number | null; cost: number | null; left?: number; profit?: number; margin?: number; profit30?: number; units30: number; qty: number | null;
}
export interface StockRow { sku: string; name: string; asin: string; qty: number; channel: string; sold30: number; cover_days: number | null; ignored: boolean }
export interface Analysis {
  kpis: { today: Kpi; yesterday: Kpi; last7: Kpi; prev7: Kpi; last30: Kpi; prev30: Kpi; pending: number; canceled30: number;
    trend7: number | null; trend30: number | null; avg_order: number | null; profit30: number | null };
  late: { order: string; due: string; overdue: boolean }[];
  low_stock: StockRow[]; dormant: StockRow[]; issues: { sku: string; name: string; status: string; problem: string }[];
  top: { sku: string; units: number; name: string }[]; daily: Record<string, number>; listings: Listing[]; stock_count: number;
}
export interface Approval { id: string; type: string; sku: string; title: string; status: string; created: number; result?: string; warnings: string[]; demo?: boolean;
  before: Record<string, unknown>; after: Record<string, unknown> }
export interface Status {
  mode: 'demo' | 'live'; connected: boolean; marketplace: string; marketplace_name: string; currency: string; seller_id_set: boolean; client_id_hint: string;
  last_sync: number | null; last_error: string; low_stock: number; cover_days: number; target_margin: number; analysis: Analysis | null;
  orders: { id: string; date: string; status: string; channel: string; ship_by: string | null; total: number; items: number }[];
  approvals: Approval[]; done: Approval[]; marketplaces: { code: string; name: string; currency: string }[]; setup: string[];
  seeds: { id: string; name: string; words: string[] }[];
}
export interface ResearchRow {
  asin: string; name: string; brand: string; rank: number | null; rank_in: string; image: string | null; price: number | null; offers: number | null;
  fees: { total?: number }; money: { left_after_fees?: number; max_cost?: number; profit?: number; margin?: number; roi?: number };
  score: number; verdict: string; why: string;
}
export interface Research { keywords: string; currency: string; demo: boolean; rows: ResearchRow[]; suppliers: Record<string, string>;
  summary: { count: number; good: number; median_price: number | null; avg_offers: number | null } }
export interface Job { id: string; status: 'running' | 'done' | 'failed'; message: string; progress: number }

async function req<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method, headers: method === 'POST' ? { 'Content-Type': 'application/json', 'X-Vynoriq': '1' } : {},
    body: method === 'POST' ? JSON.stringify(body ?? {}) : undefined,
  });
  let data: unknown = null;
  try { data = await r.json(); } catch { /* not json */ }
  if (!r.ok) throw new Error((data as { error?: string } | null)?.error || `Request failed (${r.status}).`);
  return data as T;
}
export const get = <T>(p: string) => req<T>('GET', p);
export const post = <T>(p: string, b?: unknown) => req<T>('POST', p, b);
