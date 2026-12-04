# Asia Index Board

Today's movement for STI, Hang Seng, SET, Jakarta Composite, Nikkei 225, KOSPI and KLCI.

- `index.html` is the page. It refreshes every minute.
- `netlify/functions/indices.mjs` fetches the data from Yahoo Finance (about 15 minutes delayed) and serves it at `/api/indices`.

Hosted free on Netlify. Every change pushed to `main` redeploys automatically.

## Trading Ops Dashboard (`/ops/`)

- `ops/index.html` is the dashboard: clock, market sessions, holidays, SGX corporate actions, STI previous close, and SGX ETF/watchlist announcements.
- `netlify/functions/feed.mjs` serves `/api/feed`: SGX corporate actions (api.sgx.com) and STI closes (Yahoo), cached 10 minutes.
- `netlify/functions/ann.mjs` serves `/api/ann`: announcements stored in Netlify Blobs. They're uploaded by the script in `pc-refresh/`, which runs on a work PC because SGX only shows its announcements page to a normal browser. Uploads need the key in `pc-refresh/config.json`, which is not in this repo.
