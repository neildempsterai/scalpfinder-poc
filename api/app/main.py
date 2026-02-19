from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import psycopg2
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from psycopg2.extras import RealDictCursor, Json

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

API_ENV = os.getenv("API_ENV", "DEV")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS engine_status (
  engine_id TEXT PRIMARY KEY,
  ts_utc TIMESTAMPTZ NOT NULL,
  provider TEXT NOT NULL,
  connected BOOLEAN NOT NULL,
  any_fresh BOOLEAN NOT NULL,
  last_error TEXT,
  stats JSONB
);

CREATE TABLE IF NOT EXISTS scanner_runs (
  scanner_run_id UUID PRIMARY KEY,
  ts_utc TIMESTAMPTZ NOT NULL,
  provider TEXT NOT NULL,
  config JSONB NOT NULL,
  raw JSONB
);

CREATE TABLE IF NOT EXISTS scanner_results (
  scanner_run_id UUID REFERENCES scanner_runs(scanner_run_id) ON DELETE CASCADE,
  symbol TEXT NOT NULL,
  conid BIGINT,
  rank INTEGER,
  last_price DOUBLE PRECISION,
  volume BIGINT,
  meta JSONB,
  PRIMARY KEY(scanner_run_id, symbol)
);

CREATE TABLE IF NOT EXISTS universe_membership (
  symbol TEXT PRIMARY KEY,
  conid BIGINT,
  active_since_ts TIMESTAMPTZ NOT NULL,
  source_scanner_run_id UUID REFERENCES scanner_runs(scanner_run_id)
);

CREATE TABLE IF NOT EXISTS market_snapshots (
  snapshot_id UUID PRIMARY KEY,
  ts_utc TIMESTAMPTZ NOT NULL,
  source TEXT NOT NULL,
  symbol TEXT NOT NULL,
  timeframe TEXT NOT NULL,
  bid_price DOUBLE PRECISION,
  ask_price DOUBLE PRECISION,
  last_price DOUBLE PRECISION,
  ohlcv JSONB,
  raw JSONB
);
CREATE INDEX IF NOT EXISTS idx_market_snapshots_symbol_tf_ts ON market_snapshots(symbol, timeframe, ts_utc DESC);

CREATE TABLE IF NOT EXISTS signal_events (
  signal_id UUID PRIMARY KEY,
  ts_utc TIMESTAMPTZ NOT NULL,
  symbol TEXT NOT NULL,
  strategy_id TEXT NOT NULL,
  strategy_version TEXT NOT NULL,
  payload JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_signal_events_symbol_ts ON signal_events(symbol, ts_utc DESC);

CREATE TABLE IF NOT EXISTS sim_trades (
  trade_id UUID PRIMARY KEY,
  ts_open TIMESTAMPTZ NOT NULL,
  ts_close TIMESTAMPTZ,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,
  entry_price DOUBLE PRECISION NOT NULL,
  exit_price DOUBLE PRECISION,
  qty DOUBLE PRECISION NOT NULL,
  pnl DOUBLE PRECISION,
  meta JSONB
);
CREATE INDEX IF NOT EXISTS idx_sim_trades_symbol_ts ON sim_trades(symbol, ts_open DESC);
"""


def get_conn():
    return psycopg2.connect(DATABASE_URL)


def ensure_schema() -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
        conn.commit()


def ema(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out: List[float] = []
    e = values[0]
    out.append(e)
    for v in values[1:]:
        e = v * k + e * (1.0 - k)
        out.append(e)
    return out


def vwap(closes: List[float], volumes: List[float], window: int = 50) -> List[float]:
    out: List[float] = []
    for i in range(len(closes)):
        start = max(0, i - window + 1)
        pv = 0.0
        vv = 0.0
        for j in range(start, i + 1):
            vol = float(volumes[j] or 0.0)
            pv += float(closes[j]) * vol
            vv += vol
        out.append((pv / vv) if vv > 0 else float(closes[i]))
    return out


app = FastAPI(title="ScalpFinder API", version="0.6.0-clean")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    ensure_schema()


@app.get("/api/healthz")
def healthz() -> Dict[str, Any]:
    return {"ok": True, "env": API_ENV, "ts_utc": utc_now().isoformat()}


@app.get("/api/readyz")
def readyz() -> Dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM engine_status WHERE engine_id=%s", ("engine-1",))
            row = cur.fetchone()

    if not row:
        return {
            "engine_id": "engine-1",
            "provider": None,
            "connected": False,
            "any_fresh": False,
            "last_error": "engine_not_reporting",
        }

    return row  # type: ignore


@app.get("/api/config")
def config() -> Dict[str, Any]:
    # Read-only config exposure for UI display.
    keys = [
        "FEED_PROVIDER",
        "SCAN_ENABLED",
        "SCAN_PRICE_MIN",
        "SCAN_PRICE_MAX",
        "SCAN_MAX_ROWS",
        "SCAN_REFRESH_SEC",
        "SCAN_CODE",
        "SCAN_LOCATION",
        "MIN_HOLD_BARS",
        "COOLDOWN_BARS",
        "IB_HOST",
        "IB_PORT",
        "IB_CLIENT_ID",
        "IB_CONNECT_TIMEOUT",
        "IB_MARKET_DATA_TYPE",
        "STALE_QUOTE_SEC",
    ]
    return {k: os.getenv(k) for k in keys}


@app.post("/api/admin/purge")
def admin_purge() -> Dict[str, Any]:
    # Dev-only purge. Wipes signals/trades/bars/scanner/universe.
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE scanner_results CASCADE")
            cur.execute("TRUNCATE TABLE scanner_runs CASCADE")
            cur.execute("TRUNCATE TABLE universe_membership CASCADE")
            cur.execute("TRUNCATE TABLE market_snapshots CASCADE")
            cur.execute("TRUNCATE TABLE signal_events CASCADE")
            cur.execute("TRUNCATE TABLE sim_trades CASCADE")
        conn.commit()
    return {"ok": True}


@app.get("/api/terminal")
def terminal(
    symbol: Optional[str] = Query(default=None),
    tf: str = Query(default="1m"),
    limit: int = Query(default=200, ge=50, le=2000),
) -> Dict[str, Any]:
    tf = (tf or "1m").lower()
    if tf not in ("1m", "5m"):
        raise HTTPException(status_code=400, detail="tf must be 1m or 5m")

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # engine status
            cur.execute("SELECT * FROM engine_status WHERE engine_id=%s", ("engine-1",))
            engine = cur.fetchone() or {}

            # candidates/universe
            cur.execute(
                "SELECT symbol, conid, active_since_ts FROM universe_membership ORDER BY symbol ASC LIMIT 500"
            )
            universe = cur.fetchall() or []

            # choose symbol
            if not symbol:
                symbol = universe[0]["symbol"] if universe else ""
            symbol = (symbol or "").upper()

            # bars
            bars: List[Dict[str, Any]] = []
            indicators: Dict[str, List[Dict[str, Any]]] = {"ema9": [], "ema21": [], "vwap": []}

            if symbol:
                # We always store 1m bars. For 5m charts we aggregate 1m bars on the fly.
                base_tf = "1m"
                base_limit = int(limit) if tf == "1m" else int(limit) * 5
                cur.execute(
                    "SELECT ts_utc, ohlcv FROM market_snapshots WHERE symbol=%s AND timeframe=%s AND ohlcv IS NOT NULL ORDER BY ts_utc DESC LIMIT %s",
                    (symbol, base_tf, base_limit),
                )
                rows = cur.fetchall() or []
                rows.reverse()

                raw_bars: List[Dict[str, Any]] = []
                for r in rows:
                    o = r.get("ohlcv") or {}
                    ts: datetime = r["ts_utc"]
                    raw_bars.append(
                        {
                            "time": int(ts.timestamp()),
                            "open": float(o.get("open") or 0.0),
                            "high": float(o.get("high") or 0.0),
                            "low": float(o.get("low") or 0.0),
                            "close": float(o.get("close") or 0.0),
                            "volume": float(o.get("volume") or 0.0),
                        }
                    )

                if tf == "1m":
                    bars = raw_bars[-int(limit) :]
                else:
                    # Aggregate into 5m buckets.
                    bucket_sec = 5 * 60
                    agg: Dict[int, Dict[str, Any]] = {}
                    order: List[int] = []
                    for b in raw_bars:
                        bt = int(b["time"]) - (int(b["time"]) % bucket_sec)
                        if bt not in agg:
                            agg[bt] = {
                                "time": bt,
                                "open": b["open"],
                                "high": b["high"],
                                "low": b["low"],
                                "close": b["close"],
                                "volume": b["volume"],
                            }
                            order.append(bt)
                        else:
                            a = agg[bt]
                            a["high"] = max(float(a["high"]), float(b["high"]))
                            a["low"] = min(float(a["low"]), float(b["low"]))
                            a["close"] = b["close"]
                            a["volume"] = float(a["volume"]) + float(b["volume"])
                    bars = [agg[t] for t in order][-int(limit) :]

                closes: List[float] = [float(b["close"]) for b in bars]
                vols: List[float] = [float(b["volume"]) for b in bars]
                times: List[int] = [int(b["time"]) for b in bars]

                if closes:
                    e9 = ema(closes, 9)
                    e21 = ema(closes, 21)
                    vw = vwap(closes, vols, 50)

                    indicators["ema9"] = [{"time": times[i], "value": float(e9[i])} for i in range(len(times))]
                    indicators["ema21"] = [{"time": times[i], "value": float(e21[i])} for i in range(len(times))]
                    indicators["vwap"] = [{"time": times[i], "value": float(vw[i])} for i in range(len(times))]

            # signals
            sigs: List[Dict[str, Any]] = []
            if symbol:
                cur.execute(
                    "SELECT ts_utc, payload FROM signal_events WHERE symbol=%s ORDER BY ts_utc DESC LIMIT 200",
                    (symbol,),
                )
                sig_rows = cur.fetchall() or []
                for r in sig_rows:
                    p = r.get("payload") or {}
                    p["ts_utc"] = r["ts_utc"].isoformat()
                    sigs.append(p)

            # trades
            trades: List[Dict[str, Any]] = []
            if symbol:
                cur.execute(
                    "SELECT * FROM sim_trades WHERE symbol=%s ORDER BY ts_open DESC LIMIT 200",
                    (symbol,),
                )
                trade_rows = cur.fetchall() or []
                for tr in trade_rows:
                    trades.append(
                        {
                            "trade_id": str(tr["trade_id"]),
                            "symbol": tr["symbol"],
                            "side": tr["side"],
                            "ts_open": tr["ts_open"].isoformat(),
                            "ts_close": tr["ts_close"].isoformat() if tr.get("ts_close") else None,
                            "entry_price": tr["entry_price"],
                            "exit_price": tr.get("exit_price"),
                            "qty": tr["qty"],
                            "pnl": tr.get("pnl"),
                        }
                    )

            # candidate cards with latest price
            candidates: List[Dict[str, Any]] = []
            for u in universe:
                sym = u["symbol"]
                cur.execute(
                    "SELECT last_price, ohlcv, ts_utc FROM market_snapshots WHERE symbol=%s AND timeframe='1m' ORDER BY ts_utc DESC LIMIT 1",
                    (sym,),
                )
                last = cur.fetchone()
                price = None
                if last:
                    ohlcv = last.get("ohlcv") or {}
                    price = float(ohlcv.get("close") or last.get("last_price") or 0.0)

                candidates.append(
                    {
                        "symbol": sym,
                        "price": price,
                        "active_since_ts": u["active_since_ts"].isoformat(),
                    }
                )

    return {
        "as_of_utc": utc_now().isoformat(),
        "symbol": symbol,
        "timeframe": tf,
        "engine": engine,
        "candidates": candidates,
        "chart": {"bars": bars, "indicators": indicators},
        "signals": sigs,
        "trades": trades,
    }
