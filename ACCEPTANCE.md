# Acceptance checklist (v0.6.0-clean)

## Build + Deploy
- [ ] Clean build succeeds: `docker compose build --no-cache`
- [ ] Stack starts: `docker compose up -d`
- [ ] UI reachable at http://localhost:8080
- [ ] `/api/healthz` returns ok
- [ ] `/api/readyz` shows engine heartbeat + provider

## Watchlist ownership
- [ ] Watchlist is UI-owned only (localStorage)
- [ ] Bot cannot modify watchlist (no API endpoint, no DB writes)

## Scanner (bot universe)
- [ ] Scanner produces candidates list (separate from watchlist)
- [ ] Candidates respect price filter (15–40) in DEMO mode
- [ ] In IBKR mode, scanner errors are visible in `/api/readyz` (not silent)

## Data correctness
- [ ] On startup, chart seeds with historical bars (DEMO or IBKR)
- [ ] Reference price resolver: last -> mid -> close
- [ ] No placeholder seed prices after first real snapshot

## Strategy anti-churn
- [ ] No ENTRY->EXIT within the same bar unless invalidation/emergency
- [ ] Min hold bars enforced via state machine

## Chart
- [ ] Candles render (green/red)
- [ ] Volume histogram renders
- [ ] EMA + VWAP overlay toggles work
- [ ] 5m view works (aggregated from 1m bars)
- [ ] Chart stays inside container (no overflow)
