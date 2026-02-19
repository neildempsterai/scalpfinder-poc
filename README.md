ScalpFinder POC v0.6.0-clean (Cursor starter)

This is a clean, Docker-first starter repo designed to be opened in Cursor and iterated on.

What works out of the box
- DEMO mode: moving candles + volume + signals + trades (shadow only)
- In DEMO mode, "1m" bars are time-compressed (a new bar every ~10 seconds) so you can see movement immediately.
- 5m chart view is aggregated from stored 1m bars.
- Watchlist is user-owned (browser localStorage). The bot never writes to it.
- Bot universe comes from scanner (DEMO scanner by default), separate from watchlist.
- No broker order placement. No auto-execution.

Quick start
1) Unzip this folder
2) Open the folder in Cursor
3) Copy env
   - `cp .env.example .env`
4) Build + run
   - `docker compose --env-file .\.env -f compose.yaml build --no-cache`
   - `docker compose --env-file .\.env -f compose.yaml up -d`
5) Open
   - UI: http://localhost:8080
   - API: http://localhost:8082/api/healthz
   - Engine: http://localhost:8082/api/readyz

Switch to IBKR feed
- Set `FEED_PROVIDER=IBKR` in `.env`
- Ensure TWS paper is running on port 7497 with API enabled
- Recreate engine:
  - `docker compose --env-file .\.env -f compose.yaml up -d --force-recreate engine`

Reset
- Wipe DB: `docker compose --env-file .\.env -f compose.yaml down -v`

Repo layout
- ui/ (React + lightweight-charts)
- api/ (FastAPI read-only API)
- engine/ (scanner + market data + strategy + shadow performance)
- data/ (optional event log JSONL)

