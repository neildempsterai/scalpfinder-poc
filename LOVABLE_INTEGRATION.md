# Lovable Integration Guide – ScalpFinder API

Use this guide to build a new UI in [Lovable](https://lovable.dev) that connects to your ScalpFinder backend.

## 1. Expose the ScalpFinder API

Your Lovable app must reach the ScalpFinder API over the network.

**Local development**

- Run ScalpFinder: `docker compose up -d`
- API base URL: `http://localhost:8082`

**Production / remote**

- Deploy the ScalpFinder API (e.g. VPS, cloud) and use its public URL.
- Or use a tunnel (ngrok, Cloudflare Tunnel) to expose `localhost:8082` temporarily.

## 2. API Endpoints (no auth)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `{BASE_URL}/api/healthz` | GET | Health check |
| `{BASE_URL}/api/readyz` | GET | Engine status (connected, provider, last_error) |
| `{BASE_URL}/api/config` | GET | Config (FEED_PROVIDER, scan settings, etc.) |
| `{BASE_URL}/api/terminal` | GET | Main data: candidates, chart bars, signals, trades |
| `{BASE_URL}/api/admin/purge` | POST | Purge DB (dev only) |

## 3. Main Data Endpoint: `/api/terminal`

**Query params**

- `symbol` (optional): e.g. `AAPL`
- `tf`: `1m` or `5m`
- `limit`: 50–2000 (default 200)

**Example**

```
GET {BASE_URL}/api/terminal?symbol=AAPL&tf=1m&limit=200
```

**Response shape**

```json
{
  "as_of_utc": "2026-02-19T18:00:00+00:00",
  "symbol": "AAPL",
  "timeframe": "1m",
  "engine": {
    "engine_id": "engine-1",
    "provider": "DEMO",
    "connected": true,
    "any_fresh": true,
    "last_error": null,
    "stats": { ... }
  },
  "candidates": [
    { "symbol": "AAPL", "price": 185.5, "active_since_ts": "..." }
  ],
  "chart": {
    "bars": [
      { "time": 1739000000, "open": 185, "high": 186, "low": 184.5, "close": 185.5, "volume": 1000000 }
    ],
    "indicators": {
      "ema9": [{ "time": 1739000000, "value": 185.2 }],
      "ema21": [...],
      "vwap": [...]
    }
  },
  "signals": [
    { "ts_utc": "...", "symbol": "AAPL", "action": "ENTER", "side": "LONG", "entry": 185, ... }
  ],
  "trades": [
    { "trade_id": "...", "symbol": "AAPL", "side": "LONG", "ts_open": "...", "entry_price": 185, "pnl": 2.5, ... }
  ]
}
```

## 4. Prompt for Lovable

Use this in Lovable’s chat:

```
Build a trading terminal UI that fetches data from an external API.

Base URL: http://localhost:8082  (or your deployed API URL)

Endpoints to integrate:
1. GET /api/terminal?symbol={symbol}&tf={tf}&limit=200
   - Returns: engine status, candidates (symbol list), chart (bars + indicators), signals, trades
   - tf = "1m" or "5m"

2. GET /api/readyz - engine connection status

3. GET /api/config - display config (optional)

Data types:
- Chart bars: { time (unix), open, high, low, close, volume }
- Indicators: ema9, ema21, vwap as { time, value }[]
- Candidates: { symbol, price, active_since_ts }
- Signals: { symbol, action, side, entry, stop, target }
- Trades: { symbol, side, entry_price, exit_price, pnl }

The API has no authentication. Use fetch() with the base URL.
```

## 5. CORS

The ScalpFinder API has CORS enabled (`allow_origins=["*"]`), so Lovable apps can call it from any origin.

## 6. Environment Variable in Lovable

In Lovable, add an env var:

- `VITE_API_BASE_URL` or `NEXT_PUBLIC_API_BASE_URL` = `http://localhost:8082`

Use it for all API calls so you can switch between local and deployed API easily.
