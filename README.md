# Vynoriq Seller

> 🌐 **More free tools and Windows software at [vynoriq.com](https://vynoriq.com)**: [Free tools](https://vynoriq.com/tools/) · [Toolbox](https://vynoriq.com/tools/all/) · [Software](https://vynoriq.com/software/)

## In short

- **What it does:** An Amazon seller dashboard that runs on your own computer: sales, stock, profit per product, product research and price changes you approve, through the official SP-API.
- **Why use it:** See your real profit and stock in one place without a paid seller tool. Your keys and data stay on your machine.
- **Price:** Free. More free tools and software at [vynoriq.com](https://vynoriq.com).


**A free, open-source dashboard for Amazon sellers that runs on your own computer.**
Sales, stock, profit per product, product research and safe price changes, using Amazon's official Selling Partner API.
A free alternative to paid seller tools such as Helium 10 and Jungle Scout for the everyday jobs: knowing what sold, what is running out, what you really earn, and what to sell next.

![Dashboard](docs/dashboard.jpg)

- **No subscription, no account, no cloud.** It runs on `127.0.0.1` on your machine. Your Amazon keys never leave it.
- **Official API only.** It never logs in to Seller Central and never scrapes Amazon, so it cannot get your account flagged for bots.
- **Read freely, write only after you approve.** A price change waits in *Approvals* until you press Approve.
- **Try it in one minute.** It opens with a made-up demo store, so you can see every screen before connecting anything.

## What it does

| Screen | What you get |
| --- | --- |
| **Dashboard** | Sales today, last 7 and 30 days with the trend, profit after fees and your cost, orders to ship, a 30-day sales chart, best sellers, and one list of what needs you now: late shipments, low stock (with days of stock left) and listing problems. |
| **Products & profit** | Every listing with price, Amazon's own fee estimate, your cost per piece, profit per piece, margin, units sold and stock. Request a price change with the new profit shown before you send it. |
| **Product research** | Search an idea and get real products from Amazon's catalog with best-seller rank, number of sellers, Buy Box price and Amazon's fee estimate. Each product gets a 0-100 score, the most you can pay per piece to keep your target margin, and a clear verdict. Links to suppliers. |
| **Orders** | The latest orders, with a CSV download for Excel. |
| **Approvals** | Everything that would change your store waits here. Approve or reject; a history is kept. |
| **Settings** | Connect Amazon, choose the marketplace (17 supported, including US, UK, EU, UAE, Saudi Arabia, India, Japan and Australia), and set your alerts and target margin. |

![Product research](docs/research.jpg)

### Honest numbers
Amazon does not share how many units another seller sells, so Vynoriq Seller never invents sales figures. Demand is shown as a band from the best-seller rank (very high, good, fair, low). Fees come from Amazon's own fee estimate. Your profit uses the cost you type in.

## Start

You need **Python 3.10 or newer** (from [python.org](https://www.python.org/downloads/)). Nothing else is installed.

```bash
git clone https://github.com/vynoriq/vynoriq-seller.git
cd vynoriq-seller
python -m vynoriq_seller
```

Your browser opens at `http://127.0.0.1:8730`. On Windows you can also double-click `START_WINDOWS.bat`.

Or install it as a command: `pip install .` then run `vynoriq-seller`.

Options: `--port 8731` to use another port, `--no-browser` to not open the browser.

## Connect your Amazon store (about 10 minutes)

Vynoriq Seller uses your **own private SP-API app**, so only your store is reachable and you stay in control.

1. In **Seller Central**, open *Apps and Services > Develop Apps*. The first time, fill in the Developer Profile as a private developer for your own store.
2. **Add a new app client**: name it "Vynoriq Seller", API type *SP API*. Roles: Inventory and Order Tracking, Product Listing, Pricing, Amazon Fulfillment. No restricted roles are needed.
3. Open *LWA credentials > View* and copy the **Client ID** and **Client Secret**.
4. Press **Authorize** on the same app and copy the **Refresh Token**.
5. *Settings > Account Info > Merchant Token* is your **Seller ID**.
6. In Vynoriq Seller open **Settings**, paste the keys, choose your marketplace, press **Save**, then **Test connection**, switch to **My Amazon store** and press **Sync**.

## Your data and keys

Everything is kept in one folder on your computer:

| System | Folder |
| --- | --- |
| Windows | `%APPDATA%\VynoriqSeller` |
| macOS | `~/Library/Application Support/VynoriqSeller` |
| Linux | `~/.config/vynoriq-seller` |

Set `VYNORIQ_SELLER_HOME` to use another folder. On Windows the keys are encrypted with **DPAPI**, so only your Windows user can read them. On macOS and Linux the key file is readable by your user only.

The local server only answers requests addressed to `localhost`, and every change request must carry a header that other websites cannot send. A web page you visit cannot use it to read your store or change your prices.

## Development

```bash
python -m unittest discover -s tests -v   # tests (no network needed: Amazon is faked)
cd web-src && npm install && npm run build # rebuild the web app into vynoriq_seller/web
npm run dev                                 # live-reload UI, with python -m vynoriq_seller running
```

The Python side uses only the standard library. The web app is plain TypeScript built with Vite and has no runtime dependencies.

```
vynoriq_seller/
  spapi.py      Amazon SP-API client (orders, stock, listings, catalog, offers, fees, price changes)
  analysis.py   sales, stock cover, late shipments, listing problems, profit per piece
  research.py   demand bands, money left after fees, score and verdict
  service.py    settings, sync, research and the approval list
  store.py      data folder and protected keys
  demo.py       the made-up demo store
  server.py     local web server and JSON API
web-src/        the web app (TypeScript + Vite)
tests/          unit tests
```

## Roadmap

- Listing writer that follows Amazon's style rules, using a local AI model (Ollama), sent through Approvals
- Product image studio: white-background main image and infographic set from your own photos
- FBA shipment planning and restock suggestions
- Daily summary by email or WhatsApp
- Urdu and Arabic interface

## Licence

MIT. Made by [Vynoriq](https://vynoriq.com). Not affiliated with or endorsed by Amazon. "Amazon", "Seller Central" and "Fulfillment by Amazon" are trademarks of Amazon.com, Inc. or its affiliates. Helium 10 and Jungle Scout are trademarks of their owners and are mentioned only for comparison.

## More from Vynoriq

🌐 **Visit [vynoriq.com](https://vynoriq.com)** for more free tools and software, all free to start and with no sign-up:

- **[Free browser tools](https://vynoriq.com/tools/)**: PDF, images, video, Urdu, construction calculators. Everything runs in your browser and nothing is uploaded.
- **[Toolbox](https://vynoriq.com/tools/all/)**: hundreds of small tools in one place.
- **[Windows software](https://vynoriq.com/software/)**: Planner Pro, Commercial, DocControl, ShowMe, Dub, Enhance and more.
