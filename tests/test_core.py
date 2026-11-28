import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

os.environ['VYNORIQ_SELLER_HOME'] = tempfile.mkdtemp(prefix='vs-test-')

from vynoriq_seller import demo, research, spapi, store  # noqa: E402
from vynoriq_seller.analysis import analyze, iso  # noqa: E402
from vynoriq_seller.server import serve  # noqa: E402
from vynoriq_seller.service import Seller  # noqa: E402

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def order(oid, days_ago, total, status='Shipped', channel='AFN', ship_by=None, qty=1):
    o = {'AmazonOrderId': oid, 'PurchaseDate': iso(NOW - timedelta(days=days_ago, hours=1)), 'OrderStatus': status, 'FulfillmentChannel': channel,
         'OrderTotal': {'Amount': str(total)}, 'NumberOfItemsShipped': qty if status == 'Shipped' else 0, 'NumberOfItemsUnshipped': 0 if status == 'Shipped' else qty}
    if ship_by is not None:
        o['LatestShipDate'] = iso(NOW + timedelta(hours=ship_by))
    return o


class Analysis(unittest.TestCase):
    def snap(self):
        return {
            'orders': [order('A', 0, 20), order('B', 1, 30), order('C', 3, 10, 'Canceled'), order('D', 9, 50),
                       order('E', 0, 15, 'Unshipped', 'MFN', ship_by=-2)],
            'order_items': [{'SellerSKU': 'S1', 'QuantityOrdered': 30, '_purchase': iso(NOW - timedelta(days=2))}],
            'inventory': [{'sellerSku': 'S1', 'productName': 'One', 'inventoryDetails': {'fulfillableQuantity': 10}},
                          {'sellerSku': 'S2', 'productName': 'Old', 'inventoryDetails': {'fulfillableQuantity': 0}}],
            'listings': [{'sku': 'S1', 'summaries': [{'itemName': 'One', 'productType': 'X', 'status': ['BUYABLE']}], 'offers': [{'price': {'amount': '20'}}]},
                         {'sku': 'S3', 'summaries': [{'itemName': 'Broken', 'status': ['DISCOVERABLE']}], 'issues': [{'severity': 'ERROR', 'message': 'No image'}]}],
            'fees': {'S1': {'total': 7.5}},
        }

    def test_kpis_stock_and_profit(self):
        a = analyze(self.snap(), now=NOW, costs={'S1': 4})
        k = a['kpis']
        self.assertEqual(k['today']['orders'], 2)          # A and E (cancelled C is left out)
        self.assertEqual(k['last7']['sales'], 65.0)        # 20 + 30 + 15
        self.assertEqual(k['pending'], 1)
        self.assertEqual(a['late'][0]['order'], 'E')
        self.assertTrue(a['late'][0]['overdue'])
        self.assertEqual([r['sku'] for r in a['low_stock']], ['S1'])  # 10 left at 1 a day = 10 days < 14
        self.assertEqual(a['low_stock'][0]['cover_days'], 10)
        self.assertEqual([r['sku'] for r in a['dormant']], ['S2'])
        self.assertEqual(a['issues'][0]['sku'], 'S3')
        s1 = next(l for l in a['listings'] if l['sku'] == 'S1')
        self.assertEqual((s1['left'], s1['profit'], s1['margin'], s1['profit30']), (12.5, 8.5, 42, 255.0))
        self.assertEqual(len(a['daily']), 30)

    def test_ignored_sku_gives_no_alert(self):
        a = analyze(self.snap(), now=NOW, ignored=['S1', 'S3'])
        self.assertEqual(a['low_stock'], [])
        self.assertEqual(a['issues'], [])


class Research(unittest.TestCase):
    def test_bands_money_and_verdicts(self):
        self.assertEqual(research.demand(500)[1], 'very high')
        self.assertEqual(research.demand(None)[1], 'unknown')
        m = research.money_check(30, 10, cost=6, target_margin=0.3)
        self.assertEqual(m, {'left_after_fees': 20, 'max_cost': 11.0, 'target_margin': 30, 'profit': 14.0, 'margin': 47, 'roi': 233})
        rows = research.rank_items([{'rank': 800, 'price': 30, 'offers': 2, 'fees': {'total': 9}, 'brand': 'Small'},
                                    {'rank': 90000, 'price': 9, 'offers': 30, 'fees': {'total': 5}, 'brand': 'Amazon Basics'}])
        self.assertEqual(rows[0]['verdict'], 'Good opportunity')
        self.assertEqual(rows[1]['verdict'], 'Skip')
        self.assertIn('Alibaba', research.supplier_links('drawer organizer'))


class FakeAmazon:
    """Plays the part of Amazon's servers for the client."""

    def __init__(self):
        self.calls = []
        self.busy = 1

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        if 'auth/o2/token' in url:
            return 200, {}, json.dumps({'access_token': 'tok', 'expires_in': 3600}).encode()
        assert headers['x-amz-access-token'] == 'tok'
        if '/orders/v0/orders' in url and self.busy:
            self.busy -= 1
            return 429, {}, b'{}'
        if '/orders/v0/orders' in url:
            return 200, {}, json.dumps({'payload': {'Orders': [{'AmazonOrderId': '1'}]}}).encode()
        if '/products/fees/v0/feesEstimate' in url:
            req = json.loads(body)
            return 200, {}, json.dumps([{'Status': 'Success', 'FeesEstimateIdentifier': {'IdValue': r['IdValue']},
                                         'FeesEstimate': {'TotalFeesEstimate': {'Amount': 7.25}, 'FeeDetailList': [{'FeeType': 'ReferralFee', 'FinalFee': {'Amount': 3}}]}} for r in req]).encode()
        if '/listings/' in url and method == 'PATCH':
            return 200, {}, json.dumps({'status': 'ACCEPTED', 'submissionId': 'sub1'}).encode()
        return 403, {}, json.dumps({'errors': [{'code': 'Unauthorized', 'message': 'no role'}]}).encode()


class Client(unittest.TestCase):
    def test_retry_fees_errors_and_patch(self):
        fake = FakeAmazon()
        c = spapi.Client('amzn1.application-oa2-client.' + 'a' * 32, 's' * 30, 'Atzr|' + 'x' * 30, 'uk', http=fake, sleep=lambda s: None)
        self.assertEqual(c.currency, 'GBP')
        self.assertEqual(c.orders('2026-01-01T00:00:00Z'), [{'AmazonOrderId': '1'}])  # retried after the 429
        self.assertEqual(c.fees_batch([('SellerSKU', 'S1', 20)])['S1'], {'total': 7.25, 'referral': 3.0, 'fba': 0.0})
        with self.assertRaises(spapi.AmazonError) as e:
            c.fba_inventory()
        self.assertIn('403', str(e.exception))
        self.assertEqual(c.patch('SELLER1', 'S1', 'X', c.price_patch(19.5))['submissionId'], 'sub1')
        self.assertEqual(sum(1 for m, u in fake.calls if 'auth/o2/token' in u), 1)  # token reused

    def test_needs_all_keys(self):
        with self.assertRaises(spapi.AmazonError):
            spapi.Client('', 'x', 'y')


class Store(unittest.TestCase):
    def test_secrets_round_trip_and_are_not_plain_text(self):
        store.save_secrets({'refresh_token': 'Atzr|secret-value'})
        self.assertEqual(store.load_secrets(), {'refresh_token': 'Atzr|secret-value'})
        raw = (store.home() / 'secrets.json').read_text()
        self.assertNotIn('secret-value', raw)


class DemoService(unittest.TestCase):
    def test_demo_store_works_end_to_end(self):
        s = Seller()
        st = s.status()
        self.assertEqual(st['mode'], 'demo')
        self.assertGreater(st['analysis']['kpis']['last30']['orders'], 300)
        self.assertTrue(st['analysis']['low_stock'])
        r = s.research('drawer organizer')
        self.assertEqual(r['summary']['count'], 12)
        self.assertTrue(all(x['asin'].startswith('B0DEMO') for x in r['rows']))
        a = s.request_price('DH-ORG-01', 26.49)
        self.assertEqual(s.approve(a['id'])['result'], 'Demo mode: nothing was sent to Amazon.')
        with self.assertRaises(ValueError):
            s.request_price('DH-ORG-01', 99)  # more than 50% away without "I am sure"
        with self.assertRaises(ValueError):
            s.sync()  # demo mode never calls Amazon
        self.assertEqual(demo.snapshot(NOW)['orders'][0]['AmazonOrderId'], demo.snapshot(NOW)['orders'][0]['AmazonOrderId'])

    def test_settings_validation(self):
        s = Seller()
        with self.assertRaises(ValueError):
            s.save_settings({'client_id': 'not-a-client-id'})
        with self.assertRaises(ValueError):
            s.save_settings({'marketplace': 'zz'})
        st = s.save_settings({'marketplace': 'ae', 'low_stock': '9'})
        self.assertEqual((st['marketplace'], st['low_stock']), ('ae', 9))


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = serve(0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, path, body=None, headers=None):
        r = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                   headers={'Content-Type': 'application/json', **(headers or {})}, method='POST' if body is not None else 'GET')
        try:
            with urllib.request.urlopen(r, timeout=10) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_status_and_csv(self):
        code, data = self.req('/api/status')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data)['mode'], 'demo')
        code, data = self.req('/api/orders.csv')
        self.assertTrue(data.decode('utf-8-sig').startswith('Order,Date,Status'))

    def test_post_needs_header_and_local_host(self):
        self.assertEqual(self.req('/api/research', {'keywords': 'cable clips'})[0], 403)  # no X-Vynoriq header
        code, data = self.req('/api/research', {'keywords': 'cable clips'}, {'X-Vynoriq': '1'})
        self.assertEqual(code, 200)
        self.assertEqual(self.req('/api/status', headers={'Host': 'evil.example'})[0], 403)  # DNS rebinding
        code, data = self.req('/api/price', {'sku': 'NOPE', 'price': 5}, {'X-Vynoriq': '1'})
        self.assertEqual(code, 400)
        self.assertIn('was not found', json.loads(data)['error'])


if __name__ == '__main__':
    unittest.main()
