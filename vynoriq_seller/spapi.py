"""Amazon Selling Partner API (SP-API) client: Amazon's official, free API for sellers.

No scraping and no Seller Central login automation (that can get an account suspended).
Auth: a Login with Amazon (LWA) refresh token from the seller's own private developer app gives a
1-hour access token, sent as ``x-amz-access-token`` (SP-API no longer needs AWS request signing).

``http(method, url, headers, body)`` can be swapped in tests; it must return ``(status, headers, bytes)``.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

LWA_URL = 'https://api.amazon.com/auth/o2/token'
REGIONS = {'na': 'https://sellingpartnerapi-na.amazon.com', 'eu': 'https://sellingpartnerapi-eu.amazon.com',
           'fe': 'https://sellingpartnerapi-fe.amazon.com'}
# code: (marketplace id, region, currency, language tag, name)
MARKETPLACES = {
    'us': ('ATVPDKIKX0DER', 'na', 'USD', 'en_US', 'Amazon.com (United States)'),
    'ca': ('A2EUQ1WTGCTBG2', 'na', 'CAD', 'en_CA', 'Amazon.ca (Canada)'),
    'mx': ('A1AM78C64UM0Y8', 'na', 'MXN', 'es_MX', 'Amazon.com.mx (Mexico)'),
    'uk': ('A1F83G8C2ARO7P', 'eu', 'GBP', 'en_GB', 'Amazon.co.uk (United Kingdom)'),
    'de': ('A1PA6795UKMFR9', 'eu', 'EUR', 'de_DE', 'Amazon.de (Germany)'),
    'fr': ('A13V1IB3VIYZZH', 'eu', 'EUR', 'fr_FR', 'Amazon.fr (France)'),
    'it': ('APJ6JRA9NG5V4', 'eu', 'EUR', 'it_IT', 'Amazon.it (Italy)'),
    'es': ('A1RKKUPIHCS9HS', 'eu', 'EUR', 'es_ES', 'Amazon.es (Spain)'),
    'nl': ('A1805IZSGTT6HS', 'eu', 'EUR', 'nl_NL', 'Amazon.nl (Netherlands)'),
    'tr': ('A33AVAJ2PDY3EV', 'eu', 'TRY', 'tr_TR', 'Amazon.com.tr (Turkey)'),
    'ae': ('A2VIGQ35RCS4UG', 'eu', 'AED', 'en_AE', 'Amazon.ae (UAE)'),
    'sa': ('A17E79C6D8DWNP', 'eu', 'SAR', 'en_AE', 'Amazon.sa (Saudi Arabia)'),
    'eg': ('ARBP9OOSHTCHU', 'eu', 'EGP', 'en_AE', 'Amazon.eg (Egypt)'),
    'in': ('A21TJRUUN4KGV', 'eu', 'INR', 'en_IN', 'Amazon.in (India)'),
    'jp': ('A1VC38T7YXB528', 'fe', 'JPY', 'ja_JP', 'Amazon.co.jp (Japan)'),
    'au': ('A39IBJ37TRP1C6', 'fe', 'AUD', 'en_AU', 'Amazon.com.au (Australia)'),
    'sg': ('A19VAU5U5O7RUS', 'fe', 'SGD', 'en_SG', 'Amazon.sg (Singapore)'),
}


class AmazonError(ValueError):
    """A problem talking to Amazon, with a message the seller can act on."""


def _urllib(method, url, headers, body):
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, dict(r.headers), r.read(20_000_000)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read(2_000_000)


def _errmsg(data):
    try:
        j = json.loads(data or b'{}')
    except ValueError:
        return (data or b'')[:200].decode('utf-8', 'replace')
    errs = j.get('errors') or []
    if errs:
        return '; '.join(f"{e.get('code', '')}: {e.get('message', '')}" for e in errs[:3])
    return str(j.get('error_description') or j.get('error') or j)[:300]


class Client:
    def __init__(self, client_id, client_secret, refresh_token, marketplace='us', http=None, sleep=time.sleep):
        if marketplace not in MARKETPLACES:
            raise AmazonError(f'Unknown marketplace: {marketplace}')
        if not (client_id and client_secret and refresh_token):
            raise AmazonError('The Amazon connection is incomplete: Client ID, Client Secret and Refresh Token are all needed.')
        self.cid, self.secret, self.refresh = client_id, client_secret, refresh_token
        self.mp = marketplace
        self.mp_id, region, self.currency, self.lang, self.mp_name = MARKETPLACES[marketplace]
        self.base = REGIONS[region]
        self.http, self.sleep = http or _urllib, sleep
        self._token, self._exp = None, 0.0

    # ---------------------------------------------------------------- auth + requests
    def token(self):
        if self._token and time.time() < self._exp - 60:
            return self._token
        body = urllib.parse.urlencode({'grant_type': 'refresh_token', 'refresh_token': self.refresh,
                                       'client_id': self.cid, 'client_secret': self.secret}).encode()
        st, _h, data = self.http('POST', LWA_URL, {'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'}, body)
        if st != 200:
            raise AmazonError('Amazon sign-in (LWA) failed: ' + _errmsg(data) + '. Check the Client ID, Client Secret and Refresh Token.')
        j = json.loads(data)
        self._token, self._exp = j['access_token'], time.time() + int(j.get('expires_in') or 3600)
        return self._token

    def call(self, method, path, params=None, body=None, tries=5):
        url = self.base + path + ('?' + urllib.parse.urlencode(params, doseq=True) if params else '')
        payload = json.dumps(body).encode() if body is not None else None
        wait = 2.0
        for n in range(tries):
            headers = {'x-amz-access-token': self.token(), 'Accept': 'application/json',
                       'User-Agent': f'VynoriqSeller/{__version__} (Language=Python)'}
            if payload is not None:
                headers['Content-Type'] = 'application/json'
            st, _h, data = self.http(method, url, headers, payload)
            if st == 429 or st >= 500:  # rate limit or Amazon busy: wait and retry
                if n == tries - 1:
                    break
                self.sleep(wait)
                wait = min(wait * 2, 60)
                continue
            if st == 403:
                raise AmazonError('Amazon refused access (403): ' + _errmsg(data)
                                  + '. Check the app roles (Orders, Inventory, Listings, Pricing) and authorise the app again.')
            if st >= 400:
                raise AmazonError(f'Amazon error {st}: ' + _errmsg(data))
            return json.loads(data or b'{}')
        raise AmazonError('Amazon is busy right now (rate limit). Try the sync again in a few minutes.')

    # ---------------------------------------------------------------- read
    def orders(self, created_after_iso, max_pages=10):
        out, token = [], None
        for _ in range(max_pages):
            params = {'MarketplaceIds': self.mp_id, 'MaxResultsPerPage': 100}
            if token:
                params = {'MarketplaceIds': self.mp_id, 'NextToken': token}
            else:
                params['CreatedAfter'] = created_after_iso
            j = self.call('GET', '/orders/v0/orders', params)
            p = j.get('payload') or {}
            out += p.get('Orders') or []
            token = p.get('NextToken')
            if not token:
                break
        return out

    def order_items(self, order_id):
        j = self.call('GET', f'/orders/v0/orders/{urllib.parse.quote(order_id)}/orderItems')
        return (j.get('payload') or {}).get('OrderItems') or []

    def fba_inventory(self, max_pages=20):
        out, token = [], None
        for _ in range(max_pages):
            params = {'details': 'true', 'granularityType': 'Marketplace', 'granularityId': self.mp_id, 'marketplaceIds': self.mp_id}
            if token:
                params['nextToken'] = token
            j = self.call('GET', '/fba/inventory/v1/summaries', params)
            out += (j.get('payload') or {}).get('inventorySummaries') or []
            token = (j.get('pagination') or {}).get('nextToken')
            if not token:
                break
        return out

    def listings(self, seller_id, max_pages=25):
        out, token = [], None
        for _ in range(max_pages):
            params = {'marketplaceIds': self.mp_id, 'includedData': 'summaries,offers,fulfillmentAvailability,issues', 'pageSize': 20}
            if token:
                params['pageToken'] = token
            j = self.call('GET', f'/listings/2021-08-01/items/{urllib.parse.quote(seller_id)}', params)
            out += j.get('items') or []
            token = (j.get('pagination') or {}).get('nextToken')
            if not token:
                break
        return out

    # ---------------------------------------------------------------- research (read only)
    def catalog_search(self, keywords, page_size=20):
        """Products for the words: asin, name, brand, best-seller rank, main image."""
        j = self.call('GET', '/catalog/2022-04-01/items', {'marketplaceIds': self.mp_id, 'keywords': str(keywords)[:200],
                                                           'includedData': 'summaries,salesRanks,images', 'pageSize': max(1, min(20, int(page_size)))})
        out = []
        for it in j.get('items') or []:
            s = next((x for x in it.get('summaries') or [] if x.get('marketplaceId') == self.mp_id), (it.get('summaries') or [{}])[0])
            ranks = next((x for x in it.get('salesRanks') or [] if x.get('marketplaceId') == self.mp_id), {})
            cls = [(r.get('rank'), r.get('title')) for r in ranks.get('classificationRanks') or [] if r.get('rank')]
            grp = [(r.get('rank'), r.get('title')) for r in ranks.get('displayGroupRanks') or [] if r.get('rank')]
            best = min(cls or grp or [(None, '')], key=lambda r: r[0] or 10 ** 9)
            imgs = next((x for x in it.get('images') or [] if x.get('marketplaceId') == self.mp_id), (it.get('images') or [{}])[0])
            main = next((i.get('link') for i in imgs.get('images') or [] if i.get('variant') == 'MAIN'), None)
            out.append({'asin': it.get('asin'), 'name': s.get('itemName') or '', 'brand': s.get('brand') or s.get('brandName') or '',
                        'rank': best[0], 'rank_in': best[1] or '', 'image': main})
        return out

    def offers_batch(self, asins):
        """Lowest price, Buy Box price and number of sellers per ASIN (one batch call per 20)."""
        out = {}
        asins = [a for a in dict.fromkeys(asins) if a]
        for i in range(0, len(asins), 20):
            reqs = [{'uri': f'/products/pricing/v0/items/{a}/offers', 'method': 'GET', 'MarketplaceId': self.mp_id, 'ItemCondition': 'New'}
                    for a in asins[i:i + 20]]
            j = self.call('POST', '/batches/products/pricing/v0/itemOffers', body={'requests': reqs})
            for r in j.get('responses') or []:
                p = ((r.get('body') or {}).get('payload') or {})
                a = p.get('ASIN') or ((r.get('request') or {}).get('uri') or '').split('/items/')[-1].split('/')[0]
                summ = p.get('Summary') or {}

                def amt(rows):
                    vals = [float(((x.get('LandedPrice') or x.get('ListingPrice') or {}).get('Amount')) or 0) for x in rows or []]
                    vals = [v for v in vals if v > 0]
                    return min(vals) if vals else None
                out[a] = {'offers': summ.get('TotalOfferCount'), 'lowest': amt(summ.get('LowestPrices')), 'buybox': amt(summ.get('BuyBoxPrices')),
                          'fba_offers': sum(int(x.get('OfferCount') or 0) for x in summ.get('NumberOfOffers') or [] if x.get('fulfillmentChannel') == 'Amazon')}
        return out

    def fees_batch(self, rows, fba=True):
        """Amazon's own fee estimate for selling at a price. rows: [(id_type 'ASIN'|'SellerSKU', id, price)]."""
        out = {}
        rows = [r for r in rows if r[1] and r[2]]
        for i in range(0, len(rows), 20):
            body = [{'FeesEstimateRequest': {'MarketplaceId': self.mp_id, 'IsAmazonFulfilled': bool(fba), 'Identifier': f'{t}:{ident}',
                                             'PriceToEstimateFees': {'ListingPrice': {'CurrencyCode': self.currency, 'Amount': round(float(price), 2)}}},
                     'IdType': t, 'IdValue': ident} for t, ident, price in rows[i:i + 20]]
            j = self.call('POST', '/products/fees/v0/feesEstimate', body=body)
            for res in (j if isinstance(j, list) else j.get('payload') or []):
                ident = (res.get('FeesEstimateIdentifier') or {}).get('IdValue')
                est = res.get('FeesEstimate') or {}
                if res.get('Status') not in (None, 'Success') or not est:
                    out[ident] = {'error': ((res.get('Error') or {}).get('Message') or 'no fee estimate')[:160]}
                    continue
                parts = {d.get('FeeType'): float(((d.get('FinalFee') or d.get('FeeAmount') or {}).get('Amount')) or 0) for d in est.get('FeeDetailList') or []}
                out[ident] = {'total': round(float(((est.get('TotalFeesEstimate') or {}).get('Amount')) or 0), 2),
                              'referral': round(parts.get('ReferralFee', 0), 2),
                              'fba': round(parts.get('FBAFees', 0) + parts.get('FBAPerUnitFulfillmentFee', 0), 2)}
        return out

    # ---------------------------------------------------------------- write (only after the seller approves)
    def patch(self, seller_id, sku, product_type, patches):
        body = {'productType': product_type, 'patches': patches}
        j = self.call('PATCH', f'/listings/2021-08-01/items/{urllib.parse.quote(seller_id)}/{urllib.parse.quote(sku, safe="")}',
                      {'marketplaceIds': self.mp_id}, body)
        if j.get('status') not in ('ACCEPTED', 'VALID'):
            raise AmazonError('Amazon did not accept the change: ' + '; '.join(i.get('message', '') for i in (j.get('issues') or [])[:3]))
        return j

    def price_patch(self, price):
        return [{'op': 'replace', 'path': '/attributes/purchasable_offer',
                 'value': [{'marketplace_id': self.mp_id, 'currency': self.currency,
                            'our_price': [{'schedule': [{'value_with_tax': round(float(price), 2)}]}]}]}]

    def listing_text_patch(self, title=None, bullets=None, description=None, keywords=None):
        def v(s):
            return {'value': s, 'language_tag': self.lang, 'marketplace_id': self.mp_id}
        p = []
        if title:
            p.append({'op': 'replace', 'path': '/attributes/item_name', 'value': [v(title)]})
        if bullets:
            p.append({'op': 'replace', 'path': '/attributes/bullet_point', 'value': [v(b) for b in bullets[:5]]})
        if description:
            p.append({'op': 'replace', 'path': '/attributes/product_description', 'value': [v(description)]})
        if keywords:
            p.append({'op': 'replace', 'path': '/attributes/generic_keyword', 'value': [v(keywords)]})
        return p
