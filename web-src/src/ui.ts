/* Small DOM helpers. Text is always added as text nodes (no innerHTML). */
export type Kid = Node | string | number | null | undefined | false;

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Record<string, string | number | boolean | undefined | null> = {}, ...kids: (Kid | Kid[])[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? '' : String(v));
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) el.append(typeof c === 'number' ? String(c) : c);
  return el;
}

export function on<T extends EventTarget>(el: T, ev: string, fn: (e: Event) => void): T {
  el.addEventListener(ev, fn);
  return el;
}

const NS = 'http://www.w3.org/2000/svg';
export function s(tag: string, attrs: Record<string, string | number> = {}, ...kids: (SVGElement | string)[]): SVGElement {
  const el = document.createElementNS(NS, tag) as SVGElement;
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  for (const c of kids) el.append(c);
  return el;
}

const ICONS: Record<string, string> = {
  dash: 'M4 13h6V4H4z|M14 20h6v-9h-6z|M4 20h6v-3H4z|M14 7h6V4h-6z',
  box: 'M3.5 7.5L12 3l8.5 4.5v9L12 21l-8.5-4.5z|M3.5 7.5L12 12l8.5-4.5|M12 12v9',
  search: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z|M20 20l-4.8-4.8',
  cart: 'M3 4h2.5l2.2 11h10.6l2-8H6.6|M9 20h.01|M17 20h.01',
  check: 'M5 12.5l4.5 4.5L19 7.5', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z|M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  sync: 'M20 11a8 8 0 0 0-14.3-4.9L4 8|M4 4v4h4|M4 13a8 8 0 0 0 14.3 4.9L20 16|M20 20v-4h-4',
  alert: 'M12 4l9 16H3z|M12 10v4|M12 17h.01', up: 'M7 14l5-5 5 5', down: 'M7 10l5 5 5-5',
  truck: 'M3 6h11v10H3z|M14 10h4l3 3v3h-7|M7 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z|M17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  tag: 'M3 12V4h8l9 9-8 8z|M7.5 8.5h.01', download: 'M12 4v12|M7 11l5 5 5-5|M4 20h16', close: 'M6 6l12 12|M18 6L6 18',
  external: 'M14 4h6v6|M20 4l-9 9|M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5', menu: 'M4 7h16|M4 12h16|M4 17h16',
  lock: 'M6 11h12v9H6z|M8.5 11V8a3.5 3.5 0 0 1 7 0v3', star: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z',
};
export function icon(name: string, size = 18): SVGElement {
  const g = s('svg', { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', class: 'ico' });
  for (const d of (ICONS[name] ?? '').split('|')) if (d) g.append(s('path', { d }));
  return g;
}

export function btn(label: Kid | Kid[], fn: () => void, cls = '', attrs: Record<string, string | boolean | undefined> = {}): HTMLButtonElement {
  return on(h('button', { type: 'button', class: `btn ${cls}`, ...attrs }, ...(Array.isArray(label) ? label : [label])), 'click', fn) as HTMLButtonElement;
}

const box = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' });
document.body.append(box);
export function toast(msg: string, kind: 'ok' | 'bad' = 'ok') {
  const t = h('div', { class: `toast ${kind}` }, icon(kind === 'ok' ? 'check' : 'alert', 17), h('span', {}, msg));
  box.append(t);
  setTimeout(() => t.classList.add('out'), 4200);
  setTimeout(() => t.remove(), 4700);
}

export function money(v: number | null | undefined, cur: string, dp = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  try { return new Intl.NumberFormat(undefined, { style: 'currency', currency: cur, maximumFractionDigits: dp, minimumFractionDigits: dp }).format(v); }
  catch { return `${cur} ${v.toFixed(dp)}`; }
}
export const num = (v: number | null | undefined) => (v === null || v === undefined ? '–' : new Intl.NumberFormat().format(v));
export function ago(ts: number | null | undefined): string {
  if (!ts) return 'never';
  const m = Math.round((Date.now() / 1000 - ts) / 60);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  const hr = Math.round(m / 60);
  return hr < 48 ? `${hr} h ago` : `${Math.round(hr / 24)} days ago`;
}
