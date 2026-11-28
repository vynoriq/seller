"""Product research with honest numbers from Amazon's own API (catalog, offers, fees).

No scraping and no invented sales figures. Demand is shown as a band from the best-seller rank, money is Amazon's
own fee estimate, and "the most you can pay for the product" is simple maths from the price you would sell at.
"""
from __future__ import annotations

import re
import urllib.parse

# Ideas for first products: small, light and easy to ship with FBA.
SEEDS = {
    'travel': ['travel organizer pouch', 'toothbrush travel case', 'packing cubes', 'silicone travel bottles', 'cable organizer bag'],
    'kitchen': ['silicone kitchen utensils', 'fridge organizer', 'spice jar labels', 'oil sprayer bottle', 'reusable food storage bags'],
    'phone': ['phone stand desk', 'cable protector', 'car phone holder', 'phone lanyard', 'screen cleaning kit'],
    'home': ['drawer organizer', 'adhesive cable clips', 'door stopper', 'shower caddy', 'velvet hangers'],
    'kids': ['kids water bottle', 'reusable sticker book', 'kids bento lunch box', 'kids cutlery set', 'kids drawing board'],
    'car': ['car trash bin', 'car seat gap filler', 'car windshield sunshade', 'back seat car organizer', 'tyre pressure gauge'],
}
SEED_NAMES = {'travel': 'Travel', 'kitchen': 'Kitchen', 'phone': 'Phone accessories', 'home': 'Home organising', 'kids': 'Kids', 'car': 'Car accessories'}
BIG_BRANDS = r'\b(amazon|basics|apple|samsung|philips|nike|adidas|xiaomi|anker|sony|lg|bosch)\b'


def demand(rank):
    """Best-seller rank (lower sells more) as an honest band. This is not a sales number."""
    if not rank:
        return 0, 'unknown'
    if rank <= 1000:
        return 4, 'very high'
    if rank <= 10000:
        return 3, 'good'
    if rank <= 50000:
        return 2, 'fair'
    return 1, 'low'


def money_check(price, fees_total, cost=None, ship_in=0.0, target_margin=0.30):
    """Money left after Amazon's fees, the most you can pay per piece to keep the target margin, and profit if the cost is known."""
    if not price:
        return {}
    left = round(price - (fees_total or 0) - (ship_in or 0), 2)
    max_cost = round(left - price * target_margin, 2)
    r = {'left_after_fees': left, 'max_cost': max_cost if max_cost > 0 else 0.0, 'target_margin': round(target_margin * 100)}
    if cost not in (None, ''):
        cost = float(cost)
        r['profit'] = round(left - cost, 2)
        r['margin'] = round((left - cost) / price * 100) if price else None
        r['roi'] = round((left - cost) / cost * 100) if cost else None
    return r


def score(item):
    """0-100. Demand matters most, then money left after fees, then how crowded it is. Big brands lower the score."""
    d, _ = demand(item.get('rank'))
    s = d * 15  # up to 60
    left = (item.get('money') or {}).get('left_after_fees')
    price = item.get('price') or 0
    if price and left is not None:
        s += max(0, min(25, round(left / price * 40)))  # more left after fees is better (max 25)
    offers = item.get('offers')
    if offers is not None:
        s += 15 if offers <= 3 else 10 if offers <= 8 else 5 if offers <= 15 else 0
    if price and price < 15:
        s -= 10  # very cheap items leave too little after FBA fees
    if re.search(BIG_BRANDS, (item.get('brand') or '').lower()):
        s -= 15  # hard to compete with big brands
    return max(0, min(100, s))


def verdict(item):
    sc = item.get('score', 0)
    m = item.get('money') or {}
    if sc >= 65 and m.get('max_cost', 0) > 0:
        return 'Good opportunity'
    if sc >= 45:
        return 'Worth a look'
    return 'Skip'


def why(item, currency=''):
    bits = []
    _, band = demand(item.get('rank'))
    bits.append(f'demand {band}' + (f' (rank {item["rank"]:,} in {item.get("rank_in") or "its category"})' if item.get('rank') else ''))
    if item.get('offers') is not None:
        bits.append(f'{item["offers"]} seller{"s" if item["offers"] != 1 else ""}')
    m = item.get('money') or {}
    cur = f'{currency} ' if currency else ''
    if 'left_after_fees' in m:
        bits.append(f'{cur}{m["left_after_fees"]:,.2f} left after fees')
    if m.get('max_cost'):
        bits.append(f'pay at most {cur}{m["max_cost"]:,.2f} per piece for {m.get("target_margin", 30)}% margin')
    return ' · '.join(bits)


def supplier_links(words):
    q = urllib.parse.quote_plus(words)
    return {'Alibaba': f'https://www.alibaba.com/trade/search?SearchText={q}',
            '1688': f'https://s.1688.com/selloffer/offer_search.htm?keywords={q}',
            'Google': f'https://www.google.com/search?q={q}+wholesale+supplier'}


def rank_items(items, cost=None, ship_in=0.0, target_margin=0.30, currency=''):
    """Fill money, score, verdict and reason for research rows (rows already carry price + fees)."""
    for it in items:
        it['money'] = money_check(it.get('price'), (it.get('fees') or {}).get('total'), cost, ship_in, target_margin)
        it['score'] = score(it)
        it['verdict'] = verdict(it)
        it['why'] = why(it, currency)
    items.sort(key=lambda r: -r['score'])
    return items
