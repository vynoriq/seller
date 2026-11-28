"""Plain numbers from a synced snapshot: sales, orders, stock cover, late shipments, listing problems and profit per piece."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def parse_ts(ts):
    try:
        return datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None


def iso(dt):
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def order_total(o):
    try:
        return float(((o or {}).get('OrderTotal') or {}).get('Amount') or 0)
    except (TypeError, ValueError):
        return 0.0


def units(o):
    return int(o.get('NumberOfItemsShipped') or 0) + int(o.get('NumberOfItemsUnshipped') or 0)


def analyze(snap, now=None, low_stock=5, cover_days=14, ignored=(), costs=None):
    now = now or datetime.now(timezone.utc)
    orders = [o for o in snap.get('orders') or [] if parse_ts(o.get('PurchaseDate'))]
    live = [o for o in orders if o.get('OrderStatus') != 'Canceled']

    def window(days, start=0):
        a, b = now - timedelta(days=days + start), now - timedelta(days=start)
        rows = [o for o in live if a <= parse_ts(o['PurchaseDate']) < b]
        return {'orders': len(rows), 'sales': round(sum(order_total(o) for o in rows), 2), 'units': sum(units(o) for o in rows)}

    today0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    t = [o for o in live if parse_ts(o['PurchaseDate']) >= today0]
    y = [o for o in live if today0 - timedelta(days=1) <= parse_ts(o['PurchaseDate']) < today0]
    kpis = {'today': {'orders': len(t), 'sales': round(sum(order_total(o) for o in t), 2)},
            'yesterday': {'orders': len(y), 'sales': round(sum(order_total(o) for o in y), 2)},
            'last7': window(7), 'prev7': window(7, 7), 'last30': window(30), 'prev30': window(30, 30),
            'pending': sum(1 for o in orders if o.get('OrderStatus') in ('Pending', 'Unshipped', 'PartiallyShipped')),
            'canceled30': sum(1 for o in orders if o.get('OrderStatus') == 'Canceled' and parse_ts(o['PurchaseDate']) >= now - timedelta(days=30))}

    def trend(a, b):
        return round((a - b) / b * 100) if b else None
    kpis['trend7'] = trend(kpis['last7']['sales'], kpis['prev7']['sales'])
    kpis['trend30'] = trend(kpis['last30']['sales'], kpis['prev30']['sales'])
    l30 = kpis['last30']
    kpis['avg_order'] = round(l30['sales'] / l30['orders'], 2) if l30['orders'] else None

    late = []
    for o in orders:
        if o.get('FulfillmentChannel') == 'MFN' and o.get('OrderStatus') in ('Unshipped', 'PartiallyShipped'):
            due = parse_ts(o.get('LatestShipDate'))
            if due and due - now <= timedelta(hours=24):
                late.append({'order': o.get('AmazonOrderId'), 'due': o.get('LatestShipDate'), 'overdue': due < now})

    def sold_since(days):
        out = {}
        for it in snap.get('order_items') or []:
            d = parse_ts(it.get('_purchase'))
            if d and d >= now - timedelta(days=days):
                out[it.get('SellerSKU')] = out.get(it.get('SellerSKU'), 0) + int(it.get('QuantityOrdered') or 0)
        return out
    sold, sold60 = sold_since(30), sold_since(60)

    stock = {}
    for inv in snap.get('inventory') or []:
        sku = inv.get('sellerSku')
        q = (inv.get('inventoryDetails') or {}).get('fulfillableQuantity')
        stock[sku] = {'sku': sku, 'name': inv.get('productName') or '', 'asin': inv.get('asin'),
                      'qty': int(q if q is not None else inv.get('totalQuantity') or 0), 'channel': 'FBA'}
    issues, listings = [], []
    for it in snap.get('listings') or []:
        sku = it.get('sku')
        s = (it.get('summaries') or [{}])[0]
        offer = next((o for o in it.get('offers') or [] if (o.get('offerType') or 'B2C') == 'B2C'), None) or {}
        price = (offer.get('price') or {}).get('amount')
        fa = next((f for f in it.get('fulfillmentAvailability') or [] if f.get('fulfillmentChannelCode') == 'DEFAULT'), None)
        if fa is not None and sku not in stock:
            stock[sku] = {'sku': sku, 'name': s.get('itemName') or '', 'asin': s.get('asin'), 'qty': int(fa.get('quantity') or 0), 'channel': 'Merchant'}
        status = s.get('status') or []
        errs = [i for i in it.get('issues') or [] if i.get('severity') == 'ERROR']
        if errs or (status and 'BUYABLE' not in status):
            issues.append({'sku': sku, 'name': s.get('itemName') or '', 'status': ', '.join(status) or '-',
                           'problem': '; '.join(i.get('message', '') for i in errs[:2]) or 'Listing is not buyable'})
        listings.append({'sku': sku, 'name': s.get('itemName') or '', 'asin': s.get('asin'), 'product_type': s.get('productType'),
                         'price': float(price) if price not in (None, '') else None, 'status': status,
                         'image': (s.get('mainImage') or {}).get('link')})

    low, dormant = [], []
    ignored = set(ignored or ())
    for sku, r in stock.items():
        v = sold.get(sku, 0) / 30.0
        cover = round(r['qty'] / v) if v > 0 else None
        r.update(sold30=sold.get(sku, 0), cover_days=cover, ignored=sku in ignored)
        if sku in ignored:
            continue
        if r['qty'] <= 0 and not sold60.get(sku):  # closed products: no stock and no sale in 60 days, no alert
            dormant.append(r)
            continue
        if r['qty'] <= low_stock or (cover is not None and cover < cover_days):
            low.append(r)
    low.sort(key=lambda r: (r['cover_days'] if r['cover_days'] is not None else 9999, r['qty']))

    names = {l['sku']: l['name'] for l in listings}
    top = sorted(({'sku': k, 'units': v, 'name': (stock.get(k) or {}).get('name') or names.get(k, '')} for k, v in sold.items() if k),
                 key=lambda r: -r['units'])[:10]

    daily = {}
    for i in range(30):  # every day, including days with no sales
        daily[(today0 - timedelta(days=29 - i)).strftime('%Y-%m-%d')] = 0.0
    for o in live:
        k = parse_ts(o['PurchaseDate']).strftime('%Y-%m-%d')
        if k in daily:
            daily[k] = round(daily[k] + order_total(o), 2)

    fees, costs = snap.get('fees') or {}, costs or {}
    for l in listings:  # Amazon fees + the seller's own cost = profit per piece
        f = fees.get(l['sku']) or {}
        l['fees'] = f.get('total')
        l['cost'] = costs.get(l['sku'])
        l['units30'] = sold.get(l['sku'], 0)
        l['qty'] = (stock.get(l['sku']) or {}).get('qty')
        if l.get('price') and l['fees'] is not None:
            l['left'] = round(l['price'] - l['fees'], 2)
            if l['cost'] is not None:
                l['profit'] = round(l['left'] - l['cost'], 2)
                l['margin'] = round(l['profit'] / l['price'] * 100)
                l['profit30'] = round(l['profit'] * l['units30'], 2)
    profit30 = [l['profit30'] for l in listings if l.get('profit30') is not None]
    kpis['profit30'] = round(sum(profit30), 2) if profit30 else None
    issues = [i for i in issues if i['sku'] not in ignored]
    return {'kpis': kpis, 'late': late, 'low_stock': low[:30], 'dormant': dormant[:60], 'issues': issues[:40], 'top': top,
            'daily': daily, 'listings': listings, 'stock_count': len(stock)}
