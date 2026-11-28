"""A made-up store so anyone can try Vynoriq Seller without Amazon keys. Everything here is fictional."""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone

from .analysis import iso

BRAND = 'Demo Home Co.'
# sku, name, price, cost, fee, fba stock (None = merchant fulfilled), daily demand, product type
PRODUCTS = [
    ('DH-ORG-01', 'Drawer Organizer Set, 8 Trays, Clear', 24.99, 6.10, 8.42, 140, 4.2, 'STORAGE_BOX'),
    ('DH-SPC-02', 'Spice Jar Labels, 270 Waterproof Stickers', 12.99, 1.80, 5.10, 22, 3.1, 'LABEL'),
    ('DH-OIL-03', 'Olive Oil Sprayer Bottle, 200 ml Glass', 15.99, 3.40, 6.05, 9, 2.6, 'BOTTLE'),
    ('DH-HNG-04', 'Velvet Hangers, 50 Pack, Non-Slip', 32.99, 9.90, 11.30, 64, 1.9, 'CLOTHES_HANGER'),
    ('DH-CAB-05', 'Adhesive Cable Clips, 16 Pack', 9.99, 1.20, 4.60, 310, 3.8, 'CABLE_ORGANIZER'),
    ('DH-SHW-06', 'Shower Caddy, Rustproof, No Drilling', 27.99, 7.80, 9.45, 4, 1.4, 'SHOWER_CADDY'),
    ('DH-BAG-07', 'Reusable Food Storage Bags, 10 Pack', 18.99, 4.10, 7.20, 88, 2.2, 'FOOD_STORAGE_BAG'),
    ('DH-CUB-08', 'Packing Cubes, 6 Set, Lightweight', 29.99, 8.50, 10.10, 47, 1.6, 'LUGGAGE_ORGANIZER'),
    ('DH-STP-09', 'Door Stopper, Heavy Duty Rubber, 2 Pack', 11.99, 2.10, 5.35, None, 1.1, 'DOOR_STOP'),
    ('DH-FRG-10', 'Fridge Organizer Bins, 6 Pack', 26.99, 7.20, 9.10, 0, 0.0, 'STORAGE_BOX'),
    ('DH-TRV-11', 'Toothbrush Travel Case, 2 Pack', 8.99, 1.05, 4.25, 120, 0.9, 'TOOTHBRUSH_CASE'),
    ('DH-LUN-12', 'Kids Bento Lunch Box, 4 Compartments', 21.99, 5.60, 8.05, 33, 1.3, 'LUNCH_BOX'),
]


def snapshot(now=None, seed=7):
    now = now or datetime.now(timezone.utc)
    rnd = random.Random(seed)
    orders, items, n = [], [], 1
    for day in range(60, -1, -1):
        growth = 0.75 + (60 - day) / 60 * 0.45  # the store grows over the 60 days
        weekend = 1.18 if (now - timedelta(days=day)).weekday() >= 4 else 1.0
        for sku, name, price, _c, _f, _st, rate, _pt in PRODUCTS:
            k = rate * growth * weekend
            count = int(k) + (1 if rnd.random() < k - int(k) else 0)
            for _ in range(count):
                hour = rnd.randint(0, 23) if day else rnd.randint(0, max(0, now.hour))
                ts = (now - timedelta(days=day)).replace(hour=hour, minute=rnd.randint(0, 59), second=0, microsecond=0)
                if ts > now:
                    ts = now - timedelta(minutes=rnd.randint(5, 50))
                qty = 2 if rnd.random() < 0.12 else 1
                oid = f'111-{n:07d}-{rnd.randint(1000000, 9999999)}'
                n += 1
                mfn = sku == 'DH-STP-09'
                status = 'Shipped'
                if day == 0:
                    status = 'Unshipped' if mfn else 'Pending'
                elif rnd.random() < 0.02:
                    status = 'Canceled'
                o = {'AmazonOrderId': oid, 'PurchaseDate': iso(ts), 'OrderStatus': status, 'FulfillmentChannel': 'MFN' if mfn else 'AFN',
                     'OrderTotal': {'CurrencyCode': 'USD', 'Amount': f'{price * qty:.2f}'},
                     'NumberOfItemsShipped': 0 if status in ('Unshipped', 'Pending') else qty,
                     'NumberOfItemsUnshipped': qty if status in ('Unshipped', 'Pending') else 0}
                if mfn and status == 'Unshipped':
                    o['LatestShipDate'] = iso(now + timedelta(hours=rnd.choice([-3, 6, 30])))
                orders.append(o)
                if status != 'Canceled':
                    items.append({'SellerSKU': sku, 'QuantityOrdered': qty, '_purchase': o['PurchaseDate']})
    inventory, listings, fees = [], [], {}
    for i, (sku, name, price, _c, fee, stock, _r, ptype) in enumerate(PRODUCTS):
        asin = 'B0DEMO' + hashlib.md5(sku.encode()).hexdigest()[:4].upper()
        if stock is not None:
            inventory.append({'sellerSku': sku, 'asin': asin, 'productName': name, 'totalQuantity': stock,
                              'inventoryDetails': {'fulfillableQuantity': stock}})
        status = ['DISCOVERABLE', 'BUYABLE'] if sku != 'DH-SHW-06' else ['DISCOVERABLE']
        issues = [] if sku != 'DH-SHW-06' else [{'severity': 'ERROR', 'message': 'Main image is missing a white background.'}]
        listings.append({'sku': sku, 'summaries': [{'asin': asin, 'itemName': f'{BRAND} {name}', 'productType': ptype, 'status': status}],
                         'offers': [{'offerType': 'B2C', 'price': {'amount': f'{price:.2f}', 'currency': 'USD'}}],
                         'fulfillmentAvailability': [{'fulfillmentChannelCode': 'DEFAULT', 'quantity': 25}] if stock is None else [],
                         'issues': issues})
        fees[sku] = {'total': fee, 'referral': round(price * 0.15, 2), 'fba': round(fee - price * 0.15, 2)}
    return {'orders': orders, 'order_items': items, 'inventory': inventory, 'listings': listings, 'fees': fees,
            'synced': now.timestamp(), 'marketplace': 'us', 'demo': True}


def costs():
    return {sku: cost for sku, _n, _p, cost, *_ in PRODUCTS}


def research(keywords, n=12):
    """Made-up search results so the research screen can be tried without keys."""
    seed = int(hashlib.sha1(keywords.lower().encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    brands = ['Homely', 'Nestora', 'Kivo', 'Amazon Basics', 'Brightly', 'Urbanest', 'Tidyfy', 'Lumora', 'Packwise', 'Zento']
    words = keywords.strip().title() or 'Product'
    out = []
    for i in range(n):
        price = round(rnd.uniform(9, 45), 2)
        rank = int(10 ** rnd.uniform(2.3, 5.2))
        brand = rnd.choice(brands)
        out.append({'asin': f'B0DEMO{seed % 9000 + i:04d}', 'name': f'{brand} {words} {rnd.choice(["Set", "Pack of 2", "Large", "Premium", "Pro", "Kit"])}',
                    'brand': brand, 'rank': rank, 'rank_in': 'Home & Kitchen', 'image': None,
                    'price': price, 'offers': rnd.choice([1, 2, 3, 5, 8, 12, 20]),
                    'fees': {'total': round(price * 0.15 + rnd.uniform(3.2, 6.5), 2)}})
    return out
