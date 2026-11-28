"""Start Vynoriq Seller: python -m vynoriq_seller [--port 8730] [--no-browser]"""
from __future__ import annotations

import argparse
import sys
import threading
import webbrowser

from . import __version__, store
from .server import serve


def main(argv=None):
    ap = argparse.ArgumentParser(prog='vynoriq-seller', description='Free, open-source Amazon seller dashboard that runs on your own computer.')
    ap.add_argument('--port', type=int, default=8730)
    ap.add_argument('--no-browser', action='store_true', help='do not open the browser')
    ap.add_argument('--version', action='version', version=f'Vynoriq Seller {__version__}')
    a = ap.parse_args(argv)
    try:
        httpd = serve(a.port)
    except OSError:
        print(f'Port {a.port} is busy. Try: python -m vynoriq_seller --port {a.port + 1}', file=sys.stderr)
        return 1
    url = f'http://127.0.0.1:{a.port}/'
    print(f'Vynoriq Seller {__version__} is running at {url}')
    print(f'Your data folder: {store.home()}')
    print('Press Ctrl+C to stop.')
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        httpd.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
