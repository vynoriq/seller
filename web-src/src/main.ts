import './style.css';
import { get, post, type Analysis, type Job, type Listing, type Research, type Status } from './api';
import { ago, btn, h, icon, money, num, on, s, toast } from './ui';

type View = 'dashboard' | 'products' | 'research' | 'orders' | 'approvals' | 'settings';
const NAV: { id: View; label: string; icon: string }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: 'dash' }, { id: 'products', label: 'Products & profit', icon: 'box' },
  { id: 'research', label: 'Product research', icon: 'search' }, { id: 'orders', label: 'Orders', icon: 'cart' },
  { id: 'approvals', label: 'Approvals', icon: 'check' }, { id: 'settings', label: 'Settings', icon: 'gear' },
];

let st: Status | null = null;
let view: View = (location.hash.slice(1) as View) || 'dashboard';
let research: Research | null = null;
let syncing: Job | null = null;
const root = document.getElementById('app')!;
const cur = () => st?.currency ?? 'USD';
const m = (v: number | null | undefined, dp = 2) => money(v, cur(), dp);

async function load() {
  try { st = await get<Status>('/api/status'); render(); }
  catch (e) { root.replaceChildren(h('div', { class: 'fatal' }, h('b', {}, 'Vynoriq Seller is not reachable.'), h('span', {}, (e as Error).message))); }
}
function go(v: View) { view = v; location.hash = v; render(); window.scrollTo({ top: 0 }); document.body.classList.remove('nav-open'); }
on(window, 'hashchange', () => { document.body.classList.remove('nav-open'); const v = location.hash.slice(1) as View; if (v && v !== view && NAV.some((n) => n.id === v)) { view = v; render(); } });

/* ---------------------------------------------------------------- shell */
function shell(content: HTMLElement): HTMLElement {
  const waiting = st?.approvals.length ?? 0;
  const side = h('aside', { class: 'side' },
    h('a', { class: 'brand', href: '#dashboard' }, h('img', { src: '/logo.svg', width: 34, height: 34, alt: '' }), h('span', {}, h('b', {}, 'Vynoriq Seller'), h('small', {}, 'Free and open source'))),
    h('nav', { class: 'nav', 'aria-label': 'Main' }, ...NAV.map((n) => on(h('a', { href: `#${n.id}`, class: view === n.id ? 'on' : '', 'aria-current': view === n.id ? 'page' : false },
      icon(n.icon, 19), h('span', {}, n.label), n.id === 'approvals' && waiting ? h('em', { class: 'badge' }, String(waiting)) : null), 'click', (e) => { e.preventDefault(); go(n.id); }))),
    h('div', { class: 'side-foot' },
      h('span', { class: 'privacy' }, icon('lock', 15), 'Runs on your computer. Keys never leave it.'),
      h('a', { href: 'https://github.com/vynoriq/vynoriq-seller', target: '_blank', rel: 'noopener' }, 'Source code on GitHub')));
  const top = h('header', { class: 'top' },
    btn(icon('menu', 20), () => document.body.classList.toggle('nav-open'), 'icon ghost menu-btn', { 'aria-label': 'Menu' }),
    h('h1', {}, NAV.find((n) => n.id === view)!.label),
    h('span', { class: 'grow' }),
    st?.mode === 'demo'
      ? on(h('button', { class: 'pill demo', type: 'button' }, icon('star', 14), 'Demo store: made-up data'), 'click', () => go('settings'))
      : h('span', { class: 'pill live' }, h('i', {}), st?.marketplace_name ?? ''),
    st?.mode === 'live' ? h('span', { class: 'muted small hide-s' }, `Synced ${ago(st.last_sync)}`) : null,
    st?.mode === 'live' ? btn([icon('sync', 17), syncing ? `${syncing.progress}%` : 'Sync'], () => void sync(), 'primary sm', { disabled: !!syncing }) : null);
  return h('div', { class: 'shell' }, side, h('div', { class: 'scrim', 'aria-hidden': 'true' }), h('main', { class: 'main' }, top, syncing ? h('div', { class: 'syncbar' }, h('span', { style: `width:${syncing.progress}%` }), h('small', {}, syncing.message)) : null, content));
}

function render() {
  if (!st) return;
  const a = st.analysis;
  const views: Record<View, () => HTMLElement> = { dashboard: () => dashboard(a), products: () => products(a), research: researchView, orders, approvals, settings };
  root.replaceChildren(shell(views[view]()));
  root.querySelector('.scrim')?.addEventListener('click', () => document.body.classList.remove('nav-open'));
}

async function sync() {
  try {
    syncing = await post<Job>('/api/sync'); render();
    while (syncing && syncing.status === 'running') {
      await new Promise((r) => setTimeout(r, 1200));
      syncing = await get<Job>(`/api/job/${syncing.id}`); render();
    }
    if (syncing?.status === 'failed') toast(syncing.message, 'bad'); else toast('Sync finished.');
  } catch (e) { toast((e as Error).message, 'bad'); }
  syncing = null; await load();
}

/* ---------------------------------------------------------------- dashboard */
function delta(v: number | null | undefined, label: string) {
  if (v === null || v === undefined) return h('span', { class: 'delta' }, label);
  return h('span', { class: `delta ${v >= 0 ? 'up' : 'down'}` }, icon(v >= 0 ? 'up' : 'down', 14), `${Math.abs(v)}% ${label}`);
}
function kpi(label: string, value: string, sub: HTMLElement | string, accent = '') {
  return h('div', { class: `card kpi ${accent}` }, h('span', { class: 'k-label' }, label), h('b', { class: 'k-val' }, value), typeof sub === 'string' ? h('span', { class: 'delta' }, sub) : sub);
}

function chart(daily: Record<string, number>): SVGElement {
  const keys = Object.keys(daily).sort(), vals = keys.map((k) => daily[k]!);
  const W = 720, H = 220, P = { l: 52, r: 12, t: 14, b: 26 };
  const max = Math.max(1, ...vals) * 1.12;
  const x = (i: number) => P.l + (i * (W - P.l - P.r)) / Math.max(1, vals.length - 1);
  const y = (v: number) => P.t + (1 - v / max) * (H - P.t - P.b);
  const line = vals.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(' ');
  const g = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img', 'aria-label': 'Sales per day, last 30 days' },
    s('defs', {}, s('linearGradient', { id: 'cg', x1: 0, y1: 0, x2: 0, y2: 1 }, s('stop', { offset: 0, 'stop-color': 'var(--accent)', 'stop-opacity': '.32' }), s('stop', { offset: 1, 'stop-color': 'var(--accent)', 'stop-opacity': '0' }))));
  for (let i = 0; i <= 4; i++) {
    const v = (max / 4) * i, yy = y(v);
    g.append(s('line', { x1: P.l, x2: W - P.r, y1: yy, y2: yy, class: 'grid' }), s('text', { x: P.l - 8, y: yy + 4, 'text-anchor': 'end', class: 'axis' }, money(v, cur(), 0)));
  }
  keys.forEach((k, i) => { if ((i % 7 === 0 && i < keys.length - 4) || i === keys.length - 1) g.append(s('text', { x: x(i), y: H - 6, 'text-anchor': i === keys.length - 1 ? 'end' : i === 0 ? 'start' : 'middle', class: 'axis' }, new Date(`${k}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }))); });
  g.append(s('path', { d: `${line} L${x(vals.length - 1)} ${H - P.b} L${x(0)} ${H - P.b} Z`, fill: 'url(#cg)' }), s('path', { d: line, class: 'line' }));
  vals.forEach((v, i) => { const c = s('circle', { cx: x(i), cy: y(v), r: 3.2, class: 'dot' }); c.append(s('title', {}, `${k(i)}: ${money(v, cur())}`)); g.append(c); });
  function k(i: number) { return new Date(`${keys[i]}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' }); }
  return g;
}

function dashboard(a: Analysis | null): HTMLElement {
  if (!a) return empty('No data yet', 'Press Sync to bring in your store from Amazon.', 'sync');
  const k = a.kpis;
  const need = a.late.length + a.low_stock.length + a.issues.length;
  return h('div', { class: 'page' },
    st?.mode === 'demo' ? h('div', { class: 'notice' }, icon('star', 18), h('span', {}, h('b', {}, 'You are looking at a demo store. '), 'All numbers are made up so you can try every screen. Connect your own Amazon account in Settings when you are ready.'), btn('Connect Amazon', () => go('settings'), 'sm')) : null,
    h('section', { class: 'kpis' },
      kpi('Sales today', m(k.today.sales), `${k.today.orders} orders · yesterday ${m(k.yesterday.sales, 0)}`),
      kpi('Last 7 days', m(k.last7.sales, 0), delta(k.trend7, 'vs previous 7 days')),
      kpi('Last 30 days', m(k.last30.sales, 0), delta(k.trend30, 'vs previous 30 days')),
      kpi('Profit, 30 days', k.profit30 !== null ? m(k.profit30, 0) : '–', k.profit30 !== null ? 'after Amazon fees and your cost' : 'add product costs to see profit', 'good'),
      kpi('Orders to ship', num(k.pending), `${k.last30.units ?? 0} units sold in 30 days`),
      kpi('Average order', m(k.avg_order), `${k.canceled30} cancelled in 30 days`)),
    h('section', { class: 'grid2' },
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, 'Sales, last 30 days'), h('span', { class: 'muted small' }, m(k.last30.sales, 0))), chart(a.daily)),
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, 'Needs your attention'), need ? h('span', { class: 'pill warn' }, String(need)) : h('span', { class: 'pill ok' }, 'All good')),
        h('ul', { class: 'todo' },
          ...a.late.map((l) => h('li', { class: l.overdue ? 'bad' : 'warn' }, icon('truck', 17), h('span', {}, h('b', {}, l.overdue ? 'Late shipment' : 'Ship within 24 h'), `Order ${l.order}, ship by ${new Date(l.due).toLocaleString()}`))),
          ...a.low_stock.slice(0, 5).map((r) => h('li', { class: r.qty <= 0 ? 'bad' : 'warn' }, icon('box', 17), h('span', {}, h('b', {}, r.qty <= 0 ? 'Out of stock' : 'Low stock'), `${r.name || r.sku}: ${r.qty} left${r.cover_days !== null ? `, about ${r.cover_days} days of sales` : ''}`))),
          ...a.issues.slice(0, 4).map((i) => h('li', { class: 'bad' }, icon('alert', 17), h('span', {}, h('b', {}, `Listing problem · ${i.sku}`), i.problem))),
          need ? null : h('li', { class: 'ok' }, icon('check', 17), h('span', {}, h('b', {}, 'Nothing urgent'), 'No late orders, low stock or listing problems.'))))),
    h('section', { class: 'grid2' },
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, 'Best sellers, 30 days')), bars(a.top)),
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, 'Stock cover'), btn('All products', () => go('products'), 'sm ghost')), stockList(a))));
}

function bars(top: Analysis['top']) {
  const max = Math.max(1, ...top.map((t) => t.units));
  return h('ul', { class: 'bars' }, ...top.slice(0, 8).map((t) => h('li', {}, h('span', { class: 'b-name', title: t.name }, t.name || t.sku), h('span', { class: 'b-track' }, h('span', { style: `width:${(t.units / max) * 100}%` })), h('b', {}, `${t.units}`))));
}
function stockList(a: Analysis) {
  const rows = a.listings.filter((l) => l.qty !== null).sort((x, y) => cover(x) - cover(y)).slice(0, 8);
  function cover(l: Listing) { return l.units30 ? (l.qty ?? 0) / (l.units30 / 30) : 9999; }
  return h('table', { class: 'tbl compact' }, h('thead', {}, h('tr', {}, h('th', {}, 'Product'), h('th', { class: 'r' }, 'In stock'), h('th', { class: 'r' }, 'Days left'))),
    h('tbody', {}, ...rows.map((l) => { const d = l.units30 ? Math.round(cover(l)) : null; return h('tr', {}, h('td', { class: 'ell', title: l.name }, l.name), h('td', { class: 'r' }, num(l.qty)), h('td', { class: 'r' }, h('span', { class: `pill ${d === null ? '' : d < 7 ? 'bad' : d < 14 ? 'warn' : 'ok'}` }, d === null ? 'no sales' : `${d} days`))); })));
}

/* ---------------------------------------------------------------- products */
let prodQuery = '';
function products(a: Analysis | null): HTMLElement {
  if (!a) return empty('No products yet', 'Sync first. Add your Seller ID in Settings so listings can be read.', 'box');
  const q = prodQuery.toLowerCase();
  const rows = a.listings.filter((l) => !q || `${l.sku} ${l.name} ${l.asin}`.toLowerCase().includes(q));
  const search = h('input', { class: 'in', type: 'search', placeholder: 'Search SKU, name or ASIN', value: prodQuery, 'aria-label': 'Search products' });
  on(search, 'input', () => { prodQuery = search.value; const t = document.querySelector('.prod-tbl tbody'); if (t) t.replaceWith(body()); });
  const body = () => h('tbody', {}, ...a.listings.filter((l) => !prodQuery || `${l.sku} ${l.name} ${l.asin}`.toLowerCase().includes(prodQuery.toLowerCase())).map(row));
  function row(l: Listing) {
    const cost = h('input', { class: 'in cell', type: 'number', min: 0, step: '0.01', value: l.cost ?? '', placeholder: 'cost', 'aria-label': `Cost of ${l.sku}` });
    on(cost, 'change', async () => { try { await post('/api/cost', { sku: l.sku, cost: cost.value }); await load(); toast(`Cost saved for ${l.sku}.`); } catch (e) { toast((e as Error).message, 'bad'); } });
    const buyable = l.status.includes('BUYABLE');
    return h('tr', {},
      h('td', {}, h('div', { class: 'prod' }, h('span', { class: 'thumb' }, l.image ? h('img', { src: l.image, alt: '', loading: 'lazy' }) : icon('box', 18)),
        h('span', {}, h('b', { class: 'ell2', title: l.name }, l.name), h('small', { class: 'muted' }, `${l.sku} · ${l.asin ?? ''}`, buyable ? '' : ' · ', buyable ? null : h('em', { class: 'pill bad' }, 'not buyable'))))),
      h('td', { class: 'r' }, m(l.price)), h('td', { class: 'r muted' }, m(l.fees)), h('td', { class: 'r' }, cost),
      h('td', { class: 'r' }, l.profit !== undefined ? h('b', { class: l.profit < 0 ? 'neg' : 'pos' }, m(l.profit)) : h('span', { class: 'muted' }, '–')),
      h('td', { class: 'r' }, l.margin !== undefined ? h('span', { class: `pill ${l.margin < 10 ? 'bad' : l.margin < 25 ? 'warn' : 'ok'}` }, `${l.margin}%`) : '–'),
      h('td', { class: 'r' }, num(l.units30)), h('td', { class: 'r' }, num(l.qty)),
      h('td', { class: 'r' }, btn([icon('tag', 15), 'Price'], () => priceDialog(l), 'sm ghost')));
  }
  const withCost = a.listings.filter((l) => l.cost !== null).length;
  return h('div', { class: 'page' },
    h('div', { class: 'card' },
      h('div', { class: 'card-h wrap' }, h('h2', {}, `${a.listings.length} products`),
        h('span', { class: 'muted small' }, withCost < a.listings.length ? `Add your cost per piece to see profit (${withCost} of ${a.listings.length} done).` : 'Profit is after Amazon fees and your cost per piece.'),
        h('span', { class: 'grow' }), search),
      rows.length || !q ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl prod-tbl' },
        h('thead', {}, h('tr', {}, ...['Product', 'Price', 'Amazon fees', 'Your cost', 'Profit / piece', 'Margin', 'Sold 30 d', 'Stock', ''].map((x, i) => h('th', { class: i ? 'r' : '' }, x)))),
        body())) : h('p', { class: 'muted' }, 'No product matches.')));
}

function priceDialog(l: Listing) {
  const price = h('input', { class: 'in', type: 'number', min: 0.01, step: '0.01', value: l.price ?? '', id: 'pd-price' });
  const sure = h('input', { type: 'checkbox' });
  const out = h('p', { class: 'muted small' });
  const calc = () => {
    const p = Number(price.value);
    out.textContent = l.fees !== null && l.cost !== null && p ? `At ${m(p)}: about ${m(p - (l.fees ?? 0) - (l.cost ?? 0))} profit per piece (fees are estimated at today's price).` : '';
  };
  on(price, 'input', calc); calc();
  const dlg = h('dialog', { class: 'dlg' },
    h('h2', {}, `Change price · ${l.sku}`), h('p', { class: 'muted' }, l.name),
    h('label', { class: 'fld', for: 'pd-price' }, h('span', {}, `New price (${cur()})`), price), out,
    h('label', { class: 'check' }, sure, 'I am sure (allow a change of more than 50%)'),
    h('p', { class: 'muted small' }, 'This goes to Approvals first. Nothing is sent to Amazon until you approve it.'),
    h('div', { class: 'dlg-a' }, btn('Cancel', () => dlg.close(), 'ghost'), btn('Add to approvals', async () => {
      try { await post('/api/price', { sku: l.sku, price: price.value, force: sure.checked }); dlg.close(); toast('Added to Approvals.'); await load(); }
      catch (e) { toast((e as Error).message, 'bad'); }
    }, 'primary')));
  on(dlg, 'close', () => dlg.remove());
  document.body.append(dlg); dlg.showModal(); price.focus();
}

/* ---------------------------------------------------------------- research */
let rsWords = '', rsCost = '', rsShip = '', rsBusy = false;
async function runResearch(words: string) {
  rsWords = words; rsBusy = true; render();
  try { research = await post<Research>('/api/research', { keywords: words, cost: rsCost || null, ship_in: rsShip || 0 }); }
  catch (e) { toast((e as Error).message, 'bad'); }
  rsBusy = false; render();
}
function researchView(): HTMLElement {
  const words = h('input', { class: 'in big', type: 'search', placeholder: 'What do you want to sell? e.g. drawer organizer', value: rsWords, 'aria-label': 'Product idea' });
  const cost = h('input', { class: 'in', type: 'number', min: 0, step: '0.01', placeholder: 'optional', value: rsCost, 'aria-label': 'Your cost per piece' });
  const ship = h('input', { class: 'in', type: 'number', min: 0, step: '0.01', placeholder: '0', value: rsShip, 'aria-label': 'Shipping to Amazon per piece' });
  on(cost, 'input', () => { rsCost = cost.value; }); on(ship, 'input', () => { rsShip = ship.value; });
  const form = h('form', { class: 'card rs-form' },
    h('div', { class: 'rs-row' }, words, btn([icon('search', 18), rsBusy ? 'Searching…' : 'Research'], () => void runResearch(words.value), 'primary', { disabled: rsBusy })),
    h('div', { class: 'rs-row small' }, h('label', { class: 'fld inline' }, h('span', {}, `Your cost per piece (${cur()})`), cost), h('label', { class: 'fld inline' }, h('span', {}, 'Shipping to Amazon per piece'), ship),
      h('span', { class: 'muted small' }, `Target margin ${st?.target_margin ?? 30}% (change in Settings)`)),
    h('div', { class: 'seeds' }, h('span', { class: 'muted small' }, 'Ideas:'), ...(st?.seeds ?? []).flatMap((sd) => sd.words.slice(0, 2)).map((w) => btn(w, () => void runResearch(w), 'chip'))));
  on(form, 'submit', (e) => { e.preventDefault(); void runResearch(words.value); });
  const r = research;
  const body = !r ? h('div', { class: 'card' }, h('div', { class: 'explain' },
    ...[['search', 'Real numbers only', 'Demand is a band from Amazon\'s best-seller rank, fees come from Amazon\'s own estimate. No invented sales figures.'],
      ['tag', 'Know your buying price', 'See the most you can pay per piece and still keep your target margin.'],
      ['star', 'A clear verdict', 'Each product gets a score: demand, money left after fees, how crowded it is, and big brands.']]
      .map(([i, t, d]) => h('div', {}, h('span', { class: 'ex-ico' }, icon(i!, 22)), h('b', {}, t!), h('span', { class: 'muted' }, d!)))))
    : h('div', { class: 'card' },
      h('div', { class: 'card-h wrap' }, h('h2', {}, `“${r.keywords}”`), r.demo ? h('span', { class: 'pill demo' }, 'demo results') : null, h('span', { class: 'grow' }),
        h('span', { class: 'muted small' }, `${r.summary.count} products · ${r.summary.good} good · median ${m(r.summary.median_price)} · ${r.summary.avg_offers ?? '–'} sellers on average`)),
      h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' },
        h('thead', {}, h('tr', {}, ...['Product', 'Score', 'Price', 'Sellers', 'Left after fees', 'Pay at most', 'Verdict'].map((x, i) => h('th', { class: i ? 'r' : '' }, x)))),
        h('tbody', {}, ...r.rows.map((x) => h('tr', {},
          h('td', {}, h('div', { class: 'prod' }, h('span', { class: 'thumb' }, x.image ? h('img', { src: x.image, alt: '', loading: 'lazy' }) : icon('box', 18)),
            h('span', {}, h('b', { class: 'ell2', title: x.name }, x.name), h('small', { class: 'muted' }, x.why)))),
          h('td', { class: 'r' }, h('span', { class: 'score', style: `--v:${x.score}` }, String(x.score))),
          h('td', { class: 'r' }, m(x.price)), h('td', { class: 'r' }, num(x.offers)), h('td', { class: 'r' }, m(x.money.left_after_fees)),
          h('td', { class: 'r' }, h('b', {}, m(x.money.max_cost))),
          h('td', { class: 'r' }, h('span', { class: `pill ${x.verdict === 'Good opportunity' ? 'ok' : x.verdict === 'Worth a look' ? 'warn' : ''}` }, x.verdict))))))),
      h('div', { class: 'suppliers' }, h('span', { class: 'muted small' }, 'Find suppliers:'), ...Object.entries(r.suppliers).map(([k, u]) => h('a', { class: 'chip', href: u, target: '_blank', rel: 'noopener' }, k, icon('external', 13)))));
  return h('div', { class: 'page' }, form, body);
}

/* ---------------------------------------------------------------- orders */
function orders(): HTMLElement {
  const list = st?.orders ?? [];
  return h('div', { class: 'page' }, h('div', { class: 'card' },
    h('div', { class: 'card-h' }, h('h2', {}, 'Latest orders'), h('span', { class: 'grow' }), h('a', { class: 'btn sm ghost', href: '/api/orders.csv', download: 'orders.csv' }, icon('download', 16), 'Download for Excel')),
    list.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' },
      h('thead', {}, h('tr', {}, ...['Order', 'Date', 'Status', 'Fulfilment', 'Items', 'Total'].map((x, i) => h('th', { class: i > 3 ? 'r' : '' }, x)))),
      h('tbody', {}, ...list.map((o) => h('tr', {}, h('td', { class: 'mono' }, o.id), h('td', {}, new Date(o.date).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })),
        h('td', {}, h('span', { class: `pill ${o.status === 'Shipped' ? 'ok' : o.status === 'Canceled' ? '' : 'warn'}` }, o.status)),
        h('td', {}, o.channel === 'AFN' ? 'Amazon (FBA)' : 'You (merchant)'), h('td', { class: 'r' }, String(o.items)), h('td', { class: 'r' }, m(o.total)))))))
      : h('p', { class: 'muted' }, 'No orders yet.')));
}

/* ---------------------------------------------------------------- approvals */
function approvals(): HTMLElement {
  const wait = st?.approvals ?? [], done = st?.done ?? [];
  const act = async (path: string, id: string) => { try { const r = await post<{ result?: string }>(path, { id }); toast(r.result || 'Done.'); await load(); } catch (e) { toast((e as Error).message, 'bad'); } };
  return h('div', { class: 'page' },
    h('div', { class: 'notice soft' }, icon('lock', 18), h('span', {}, 'Vynoriq Seller only reads your store by itself. Any change to Amazon waits here until you approve it.')),
    h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, `Waiting (${wait.length})`)),
      wait.length ? h('ul', { class: 'appr' }, ...wait.map((a) => h('li', {},
        h('span', { class: 'a-ico' }, icon('tag', 18)),
        h('div', { class: 'a-body' }, h('b', {}, a.title), h('small', { class: 'muted' }, new Date(a.created * 1000).toLocaleString()), ...a.warnings.map((w) => h('small', { class: 'warn-t' }, w))),
        h('div', { class: 'a-act' }, btn('Reject', () => void act('/api/reject', a.id), 'ghost sm'), btn([icon('check', 16), a.demo ? 'Approve (demo)' : 'Approve and send'], () => void act('/api/approve', a.id), 'primary sm')))))
        : empty('Nothing waiting', 'Price changes you request on the Products page appear here for approval.', 'check')),
    done.length ? h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h2', {}, 'History')),
      h('ul', { class: 'appr done' }, ...done.map((a) => h('li', {}, h('span', { class: `a-ico ${a.status}` }, icon(a.status === 'sent' ? 'check' : a.status === 'failed' ? 'alert' : 'close', 17)),
        h('div', { class: 'a-body' }, h('b', {}, a.title), h('small', { class: 'muted' }, a.result ?? a.status)))))) : null);
}

/* ---------------------------------------------------------------- settings */
function settings(): HTMLElement {
  const S = st!;
  const f = (name: string, label: string, attrs: Record<string, string> = {}, hint = '') =>
    h('label', { class: 'fld' }, h('span', {}, label), h('input', { class: 'in', name, autocomplete: 'off', spellcheck: 'false', ...attrs }), hint ? h('small', { class: 'muted' }, hint) : null);
  const mp = h('select', { class: 'in', name: 'marketplace' }, ...S.marketplaces.map((x) => h('option', { value: x.code, selected: x.code === S.marketplace }, `${x.name} · ${x.currency}`)));
  const form = h('form', { class: 'card' }, h('h2', {}, 'Amazon connection'),
    h('p', { class: 'muted' }, S.connected ? `Connected (Client ID ${S.client_id_hint}). Leave a key box empty to keep it; type - to remove it.` : 'Paste the keys from your own private SP-API app. They are stored only on this computer' + (navigator.platform.startsWith('Win') ? ', locked with Windows DPAPI.' : '.')),
    h('label', { class: 'fld' }, h('span', {}, 'Marketplace'), mp),
    f('client_id', 'Client ID', { placeholder: 'amzn1.application-oa2-client.…' }),
    f('client_secret', 'Client Secret', { type: 'password', placeholder: S.connected ? 'saved' : '' }),
    f('refresh_token', 'Refresh Token', { type: 'password', placeholder: S.connected ? 'saved' : 'Atzr|…' }),
    f('seller_id', 'Seller ID (Merchant Token)', { placeholder: S.seller_id_set ? 'saved' : 'e.g. A1B2C3D4E5F6G7' }, 'Needed to read your listings and to change prices.'),
    h('div', { class: 'row' }, btn('Save', () => void saveForm(form), 'primary'),
      S.connected ? btn('Test connection', async () => { try { const r = await post<{ message: string }>('/api/test'); toast(r.message); } catch (e) { toast((e as Error).message, 'bad'); } }) : null,
      S.connected ? btn('Disconnect', async () => { if (confirm('Remove the Amazon keys from this computer?')) { st = await post<Status>('/api/disconnect'); render(); toast('Keys removed.'); } }, 'ghost danger') : null));
  const modeSeg = h('div', { class: 'seg' }, ...(['demo', 'live'] as const).map((md) => on(h('button', { type: 'button', 'aria-pressed': String(S.mode === md) }, md === 'demo' ? 'Demo store' : 'My Amazon store'), 'click', async () => {
    try { st = await post<Status>('/api/settings', { mode: md }); render(); toast(md === 'live' ? (S.connected ? 'Showing your store. Press Sync.' : 'Add your keys below first.') : 'Showing the demo store.'); } catch (e) { toast((e as Error).message, 'bad'); }
  })));
  const prefs = h('form', { class: 'card' }, h('h2', {}, 'Alerts and targets'),
    h('div', { class: 'grid3' }, f('low_stock', 'Low stock at (pieces)', { type: 'number', min: '0', value: String(S.low_stock) }),
      f('cover_days', 'Warn when stock lasts under (days)', { type: 'number', min: '1', value: String(S.cover_days) }),
      f('target_margin', 'Target margin (%)', { type: 'number', min: '0', max: '90', value: String(S.target_margin) })),
    btn('Save', () => void saveForm(prefs), 'primary'));
  return h('div', { class: 'page narrow' },
    h('div', { class: 'card' }, h('h2', {}, 'What to show'), modeSeg, h('p', { class: 'muted small' }, 'The demo store is made up so you can try everything. Switch to your store after connecting.')),
    form,
    h('details', { class: 'card steps', open: !S.connected }, h('summary', {}, h('h2', {}, 'How to get your keys (about 10 minutes)')),
      h('ol', {}, ...S.setup.map((x) => h('li', {}, x))),
      h('p', { class: 'muted small' }, 'This uses Amazon\'s official Selling Partner API. Vynoriq Seller never logs in to Seller Central and never scrapes Amazon.')),
    prefs,
    S.last_error ? h('div', { class: 'notice bad' }, icon('alert', 18), h('span', {}, S.last_error)) : null);
}
async function saveForm(form: HTMLFormElement) {
  const body: Record<string, string> = {};
  new FormData(form).forEach((v, k) => { if (String(v).trim() !== '') body[k] = String(v); });
  try { st = await post<Status>('/api/settings', body); render(); toast('Saved.'); } catch (e) { toast((e as Error).message, 'bad'); }
}

function empty(title: string, text: string, ic: string) {
  return h('div', { class: 'empty' }, h('span', { class: 'ex-ico' }, icon(ic, 26)), h('b', {}, title), h('span', { class: 'muted' }, text));
}

void load();
