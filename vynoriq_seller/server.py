"""Local web server: the JSON API plus the built web app. Listens on 127.0.0.1 only.

Safety: requests must come to localhost (blocks DNS-rebinding), and every POST must carry the X-Vynoriq header,
which a web page on another site cannot add without a preflight we never allow (blocks cross-site requests).
"""
from __future__ import annotations

import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, spapi
from .service import Seller

WEB = Path(__file__).with_name('web')
ALLOWED_HOSTS = {'127.0.0.1', 'localhost', '[::1]'}
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('image/svg+xml', '.svg')
mimetypes.add_type('font/woff2', '.woff2')


def make_handler(seller: Seller):
    class Handler(BaseHTTPRequestHandler):
        server_version = f'VynoriqSeller/{__version__}'

        def log_message(self, fmt, *args):  # quiet console
            pass

        # ------------------------------------------------------------ helpers
        def _host_ok(self) -> bool:
            host = (self.headers.get('Host') or '').rsplit(':', 1)[0] if not (self.headers.get('Host') or '').startswith('[') else (self.headers.get('Host') or '').split(']')[0] + ']'
            return host in ALLOWED_HOSTS

        def _send(self, code, body: bytes, ctype='application/json; charset=utf-8', extra=None):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            # Hashed build assets can be cached for long; everything else (index.html, API) is always fresh.
            long_cache = self.path.startswith('/assets/')
            self.send_header('Cache-Control', 'public, max-age=31536000, immutable' if long_cache else 'no-cache')
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, data):
            self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'))

        def _body(self) -> dict:
            n = int(self.headers.get('Content-Length') or 0)
            if n > 1_000_000:
                raise ValueError('Request is too large.')
            raw = self.rfile.read(n) if n else b'{}'
            try:
                d = json.loads(raw or b'{}')
            except ValueError:
                raise ValueError('Bad request.') from None
            if not isinstance(d, dict):
                raise ValueError('Bad request.')
            return d

        # ------------------------------------------------------------ GET
        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b'Forbidden', 'text/plain')
            path = self.path.split('?', 1)[0]
            try:
                if path == '/api/status':
                    return self._json(200, seller.status())
                m = re.fullmatch(r'/api/job/([a-f0-9]{10})', path)
                if m:
                    return self._json(200, seller.job(m.group(1)))
                if path == '/api/orders.csv':
                    return self._send(200, seller.orders_csv().encode('utf-8'), 'text/csv; charset=utf-8',
                                      {'Content-Disposition': 'attachment; filename="orders.csv"'})
                if path.startswith('/api/'):
                    return self._json(404, {'error': 'Not found.'})
            except (ValueError, spapi.AmazonError) as e:
                return self._json(400, {'error': str(e)})
            return self._static(path)

        def _static(self, path):
            rel = path.lstrip('/') or 'index.html'
            f = (WEB / rel).resolve()
            if not str(f).startswith(str(WEB.resolve())) or not f.is_file():
                f = WEB / 'index.html'  # single-page app
            if not f.is_file():
                return self._send(500, b'The web app is not built. Run: npm run build (in web-src).', 'text/plain')
            ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
            if ctype.startswith('text/') or ctype in ('application/javascript', 'image/svg+xml'):
                ctype += '; charset=utf-8'
            self._send(200, f.read_bytes(), ctype)

        # ------------------------------------------------------------ POST
        def do_POST(self):
            if not self._host_ok() or self.headers.get('X-Vynoriq') != '1':
                return self._send(403, b'Forbidden', 'text/plain')
            path = self.path.split('?', 1)[0]
            try:
                b = self._body()
                routes = {
                    '/api/settings': lambda: seller.save_settings(b),
                    '/api/test': seller.test,
                    '/api/sync': seller.sync,
                    '/api/disconnect': seller.disconnect,
                    '/api/research': lambda: seller.research(b.get('keywords'), b.get('cost'), b.get('ship_in') or 0),
                    '/api/cost': lambda: seller.set_cost(str(b.get('sku') or ''), b.get('cost')),
                    '/api/ignore': lambda: seller.toggle_ignore(str(b.get('sku') or '')),
                    '/api/price': lambda: seller.request_price(str(b.get('sku') or ''), b.get('price'), b.get('force') is True),
                    '/api/approve': lambda: seller.approve(str(b.get('id') or '')),
                    '/api/reject': lambda: seller.reject(str(b.get('id') or '')),
                }
                fn = routes.get(path)
                if not fn:
                    return self._json(404, {'error': 'Not found.'})
                return self._json(200, fn())
            except (ValueError, spapi.AmazonError) as e:
                return self._json(400, {'error': str(e)})
            except OSError as e:
                return self._json(500, {'error': f'Could not save on this computer: {e}'})

    return Handler


def serve(port=8730, seller: Seller | None = None):
    httpd = ThreadingHTTPServer(('127.0.0.1', port), make_handler(seller or Seller()))
    return httpd
