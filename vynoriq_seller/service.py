"""What the app does: settings, sync, research and the approval list.

Golden rule: read freely, write only after the seller approves. Price changes go to an approval list and nothing is
sent to Amazon until "Approve" is pressed. In demo mode nothing is ever sent anywhere.
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from . import demo, research, spapi, store
from .analysis import analyze, iso, order_total, parse_ts, units

SETUP_STEPS = [
    'In Seller Central open Apps and Services > Develop Apps. The first time, fill in the Developer Profile (private developer, for your own store).',
    'Add a new app client: name "Vynoriq Seller", API type SP API. Roles: Inventory and Order Tracking, Product Listing, Pricing, Amazon Fulfillment. No restricted roles are needed.',
    'Next to the app, open LWA credentials > View and copy the Client ID and Client Secret.',
    'Press Authorize on the same app and copy the Refresh Token. This is permission for your own store only.',
    'Seller Central > Settings > Account Info > Merchant Token is your Seller ID.',
    'Paste all of it in Settings here, choose your marketplace, press Save, then Test connection.',
]
DEFAULTS = {'mode': 'demo', 'marketplace': 'us', 'seller_id': '', 'client_id': '', 'low_stock': 5, 'cover_days': 14,
            'target_margin': 30, 'last_sync': 0, 'last_error': '', 'ignored': [], 'costs': {}}


class Seller:
    def __init__(self, client_factory=None):
        self.client_factory = client_factory or spapi.Client
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    # ---------------------------------------------------------------- settings
    def settings(self) -> dict:
        return {**DEFAULTS, **store.load('settings.json', {})}

    def _save(self, s):
        store.save('settings.json', s)

    def connected(self) -> bool:
        s, sec = self.settings(), store.load_secrets()
        return bool(s.get('client_id') and sec.get('client_secret') and sec.get('refresh_token'))

    def demo(self) -> bool:
        return self.settings().get('mode') != 'live'

    def client(self):
        s, sec = self.settings(), store.load_secrets()
        if not (s.get('client_id') and sec.get('client_secret') and sec.get('refresh_token')):
            raise spapi.AmazonError('Amazon is not connected yet. Open Settings and add your keys (the steps are on that page).')
        return self.client_factory(s['client_id'], sec['client_secret'], sec['refresh_token'], s.get('marketplace') or 'us')

    def save_settings(self, body: dict) -> dict:
        s, sec = self.settings(), store.load_secrets()
        mp = str(body.get('marketplace') or s.get('marketplace') or 'us').lower()
        if mp not in spapi.MARKETPLACES:
            raise ValueError('Unknown marketplace.')
        s['marketplace'] = mp
        for k, rx in (('client_id', r'amzn1\.application-oa2-client\.[a-z0-9]{20,64}'), ('seller_id', r'[A-Z0-9]{8,20}')):
            v = str(body.get(k) or '').strip()
            if v == '-':
                s[k] = ''
            elif v:
                if not re.fullmatch(rx, v):
                    raise ValueError(f'The {k.replace("_", " ").title()} does not look right. Copy and paste it again.')
                s[k] = v
        for k, rx in (('client_secret', r'[A-Za-z0-9.\-_]{20,200}'), ('refresh_token', r'Atzr\|[A-Za-z0-9\-_|]{20,1200}')):
            v = str(body.get(k) or '').strip()
            if v == '-':
                sec.pop(k, None)
            elif v:
                if not re.fullmatch(rx, v):
                    raise ValueError(f'The {k.replace("_", " ").title()} does not look right. Copy and paste it again.')
                sec[k] = v
        for k, lo, hi in (('low_stock', 0, 1000), ('cover_days', 1, 180), ('target_margin', 0, 90)):
            if body.get(k) not in (None, ''):
                s[k] = max(lo, min(hi, int(float(body[k]))))
        if body.get('mode') in ('demo', 'live'):
            s['mode'] = body['mode']
        self._save(s)
        store.save_secrets(sec)
        return self.status()

    def disconnect(self) -> dict:
        store.save_secrets({})
        s = self.settings()
        s.update(client_id='', mode='demo')
        self._save(s)
        return self.status()

    # ---------------------------------------------------------------- data
    def snapshot(self) -> dict:
        if self.demo():
            return demo.snapshot()
        return store.load('snapshot.json', {})

    def costs(self) -> dict:
        s = self.settings()
        return {**(demo.costs() if self.demo() else {}), **(s.get('costs') or {})}

    def analysis(self):
        snap = self.snapshot()
        if not snap:
            return None
        s = self.settings()
        return analyze(snap, low_stock=int(s['low_stock']), cover_days=int(s['cover_days']), ignored=s.get('ignored') or (), costs=self.costs())

    def status(self) -> dict:
        s = self.settings()
        snap = self.snapshot()
        mp = spapi.MARKETPLACES.get('us' if self.demo() else s.get('marketplace') or 'us')
        recent = sorted(snap.get('orders') or [], key=lambda o: o.get('PurchaseDate') or '', reverse=True)[:50]
        approvals = store.load('approvals.json', [])
        return {
            'mode': 'demo' if self.demo() else 'live', 'connected': self.connected(), 'marketplace': s.get('marketplace'),
            'marketplace_name': mp[4], 'currency': mp[2], 'seller_id_set': bool(s.get('seller_id')),
            'client_id_hint': ('…' + s['client_id'][-6:]) if s.get('client_id') else '', 'last_sync': snap.get('synced') or s.get('last_sync'),
            'last_error': s.get('last_error') or '', 'low_stock': s['low_stock'], 'cover_days': s['cover_days'], 'target_margin': s['target_margin'],
            'analysis': self.analysis(),
            'orders': [{'id': o.get('AmazonOrderId'), 'date': o.get('PurchaseDate'), 'status': o.get('OrderStatus'), 'channel': o.get('FulfillmentChannel'),
                        'ship_by': o.get('LatestShipDate'), 'total': order_total(o), 'items': units(o)} for o in recent],
            'approvals': [x for x in approvals if x.get('status') == 'waiting'], 'done': [x for x in approvals if x.get('status') != 'waiting'][:20],
            'marketplaces': [{'code': k, 'name': v[4], 'currency': v[2]} for k, v in spapi.MARKETPLACES.items()],
            'setup': SETUP_STEPS, 'seeds': [{'id': k, 'name': research.SEED_NAMES[k], 'words': v} for k, v in research.SEEDS.items()],
            'jobs': list(self.jobs.values())[-5:],
        }

    def set_cost(self, sku: str, cost) -> dict:
        s = self.settings()
        costs = dict(s.get('costs') or {})
        if cost in (None, ''):
            costs.pop(sku, None)
        else:
            c = round(float(str(cost).replace(',', '')), 2)
            if c < 0:
                raise ValueError('Cost cannot be below zero.')
            costs[sku] = c
        s['costs'] = costs
        self._save(s)
        return {'ok': True}

    def toggle_ignore(self, sku: str) -> dict:
        s = self.settings()
        ig = set(s.get('ignored') or [])
        ig.symmetric_difference_update({sku})
        s['ignored'] = sorted(ig)
        self._save(s)
        return {'ignored': s['ignored']}

    # ---------------------------------------------------------------- jobs
    def _job(self, kind, fn) -> dict:
        jid = uuid.uuid4().hex[:10]
        job = {'id': jid, 'kind': kind, 'status': 'running', 'message': 'Starting…', 'progress': 0, 'started': time.time()}
        self.jobs[jid] = job

        def progress(msg, pct=None):
            job['message'] = msg
            if pct is not None:
                job['progress'] = pct

        def run():
            try:
                job['result'] = fn(progress)
                job.update(status='done', progress=100, message='Done')
            except (spapi.AmazonError, ValueError, OSError) as e:
                job.update(status='failed', message=str(e)[:400])
        threading.Thread(target=run, daemon=True).start()
        return job

    def job(self, jid):
        j = self.jobs.get(jid)
        if not j:
            raise ValueError('Unknown job.')
        return j

    def test(self) -> dict:
        c = self.client()
        c.token()
        return {'ok': True, 'message': f'Connected to {c.mp_name}. Press Sync to bring in your store.'}

    def sync(self) -> dict:
        if self.demo():
            raise ValueError('Demo mode shows a made-up store. Connect your Amazon account in Settings to sync real data.')
        return self._job('sync', self._sync)

    def _sync(self, progress):
        s = self.settings()
        c = self.client()
        s['last_error'] = ''
        progress('Fetching orders from the last 60 days…', 10)
        orders = c.orders(iso(datetime.now(timezone.utc) - timedelta(days=60)))
        items = []
        recent = sorted([o for o in orders if o.get('OrderStatus') != 'Canceled'], key=lambda o: o.get('PurchaseDate') or '', reverse=True)[:60]
        for i, o in enumerate(recent):
            progress(f'Order items {i + 1} of {len(recent)}…', 20 + int(30 * i / max(1, len(recent))))
            try:
                for it in c.order_items(o['AmazonOrderId']):
                    it['_purchase'] = o.get('PurchaseDate')
                    items.append(it)
            except spapi.AmazonError:
                break
        progress('FBA stock…', 55)
        try:
            inv = c.fba_inventory()
        except spapi.AmazonError as e:
            inv = []
            s['last_error'] = 'FBA stock could not be read (fine if you do not use FBA): ' + str(e)[:160]
        listings = []
        if s.get('seller_id'):
            progress('Listings, prices and problems…', 70)
            listings = c.listings(s['seller_id'])
        priced = []
        for it in listings:
            off = next((o for o in it.get('offers') or [] if (o.get('offerType') or 'B2C') == 'B2C'), None) or {}
            amt = (off.get('price') or {}).get('amount')
            if amt not in (None, '') and it.get('sku'):
                priced.append(('SellerSKU', it['sku'], float(amt)))
        fees = {}
        if priced:
            progress('Amazon fees for each product…', 85)
            try:
                fees = c.fees_batch(priced[:100])
            except spapi.AmazonError as e:
                s['last_error'] = 'Fees could not be read (everything else is fine): ' + str(e)[:160]
        snap = {'orders': orders, 'order_items': items, 'inventory': inv, 'listings': listings, 'fees': fees, 'synced': time.time(), 'marketplace': c.mp}
        store.save('snapshot.json', snap)
        s['last_sync'] = time.time()
        self._save(s)
        a = analyze(snap, low_stock=int(s['low_stock']), cover_days=int(s['cover_days']), ignored=s.get('ignored') or (), costs=self.costs())
        return {'orders': len(orders), 'low_stock': len(a['low_stock']), 'issues': len(a['issues'])}

    # ---------------------------------------------------------------- research
    def research(self, keywords: str, cost=None, ship_in=0.0) -> dict:
        words = re.sub(r'\s+', ' ', str(keywords or '')).strip()[:120]
        if len(words) < 2:
            raise ValueError('Type what you want to research, for example "drawer organizer".')
        s = self.settings()
        margin = int(s.get('target_margin') or 30) / 100
        cur = spapi.MARKETPLACES['us' if self.demo() else s['marketplace']][2]
        if self.demo():
            rows = demo.research(words)
        else:
            c = self.client()
            rows = c.catalog_search(words, 20)
            offers = c.offers_batch([r['asin'] for r in rows])
            for r in rows:
                o = offers.get(r['asin']) or {}
                r.update(offers=o.get('offers'), price=o.get('buybox') or o.get('lowest'), fba_offers=o.get('fba_offers'))
            fees = c.fees_batch([('ASIN', r['asin'], r['price']) for r in rows if r.get('price')])
            for r in rows:
                r['fees'] = fees.get(r['asin']) or {}
        rows = research.rank_items(rows, cost if cost not in (None, '') else None, float(ship_in or 0), margin, cur)
        prices = [r['price'] for r in rows if r.get('price')]
        return {'keywords': words, 'currency': cur, 'demo': self.demo(), 'rows': rows, 'suppliers': research.supplier_links(words),
                'summary': {'count': len(rows), 'good': sum(1 for r in rows if r['verdict'] == 'Good opportunity'),
                            'median_price': sorted(prices)[len(prices) // 2] if prices else None,
                            'avg_offers': round(sum(r['offers'] or 0 for r in rows) / len(rows), 1) if rows else None}}

    # ---------------------------------------------------------------- approvals
    def _listing(self, sku):
        a = self.analysis() or {'listings': []}
        row = next((l for l in a['listings'] if l['sku'] == sku), None) or next((l for l in a['listings'] if l['sku'].casefold() == sku.casefold()), None)
        if not row:
            raise ValueError(f'SKU "{sku}" was not found. Sync first, and make sure the Seller ID is set.')
        return row

    def _add_approval(self, item):
        item.update(id=uuid.uuid4().hex[:12], status='waiting', created=time.time(), demo=self.demo())
        q = store.load('approvals.json', [])
        q.insert(0, item)
        store.save('approvals.json', q[:300])
        return item

    def request_price(self, sku: str, price, force=False) -> dict:
        try:
            price = round(float(str(price).replace(',', '')), 2)
        except (TypeError, ValueError):
            raise ValueError('Write the price as a number, for example 24.99.') from None
        if price <= 0:
            raise ValueError('The price must be above zero.')
        row = self._listing(sku)
        cur = row.get('price')
        if cur and not force and not (cur * 0.5 <= price <= cur * 1.5):
            raise ValueError(f'The new price {price} is more than 50% away from {cur}. Tick "I am sure" if that is right.')
        if not row.get('product_type'):
            raise ValueError('The product type for this SKU is unknown. Sync again first.')
        warn = []
        if row.get('cost') is not None and row.get('fees') is not None:
            new_profit = round(price - row['fees'] - row['cost'], 2)
            if new_profit < 0:
                warn.append(f'At this price you lose {abs(new_profit):.2f} per piece after fees and cost.')
        return self._add_approval({'type': 'price', 'sku': row['sku'], 'title': f'Price for {row["sku"]}: {cur if cur else "?"} → {price}',
                                   'product_type': row['product_type'], 'before': {'price': cur}, 'after': {'price': price}, 'warnings': warn})

    def approve(self, ident: str) -> dict:
        q = store.load('approvals.json', [])
        item = next((x for x in q if x['id'] == ident and x.get('status') == 'waiting'), None)
        if not item:
            raise ValueError('This approval is unknown or was already handled.')
        if item.get('demo') or self.demo():
            item.update(status='sent', sent=time.time(), result='Demo mode: nothing was sent to Amazon.')
        else:
            s = self.settings()
            if not s.get('seller_id'):
                raise ValueError('Add your Seller ID (Merchant Token) in Settings first.')
            c = self.client()
            try:
                patches = c.price_patch(item['after']['price']) if item['type'] == 'price' else c.listing_text_patch(**item['after'])
                res = c.patch(s['seller_id'], item['sku'], item['product_type'], patches)
                item.update(status='sent', sent=time.time(), submission=res.get('submissionId'), result='Amazon accepted the change (it can take up to 15 minutes to show).')
            except (spapi.AmazonError, ValueError) as e:
                item.update(status='failed', result=str(e)[:300])
        store.save('approvals.json', q)
        return item

    def reject(self, ident: str) -> dict:
        q = store.load('approvals.json', [])
        for x in q:
            if x['id'] == ident and x.get('status') == 'waiting':
                x.update(status='rejected', result='You turned this down. Nothing was sent to Amazon.')
        store.save('approvals.json', q)
        return {'rejected': ident}

    # ---------------------------------------------------------------- export
    def orders_csv(self) -> str:
        snap = self.snapshot()
        rows = [['Order', 'Date', 'Status', 'Channel', 'Items', 'Total']]
        for o in sorted(snap.get('orders') or [], key=lambda o: o.get('PurchaseDate') or '', reverse=True):
            d = parse_ts(o.get('PurchaseDate'))
            rows.append([o.get('AmazonOrderId'), d.strftime('%Y-%m-%d %H:%M') if d else '', o.get('OrderStatus'), o.get('FulfillmentChannel'), units(o), f'{order_total(o):.2f}'])

        def cell(v):
            v = str(v if v is not None else '')
            return f'"{v.replace(chr(34), chr(34) * 2)}"' if any(c in v for c in ',"\n\r') else v
        return '﻿' + '\r\n'.join(','.join(cell(c) for c in r) for r in rows) + '\r\n'
