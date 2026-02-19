from __future__ import annotations

import json
import math
import os
import random
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import psycopg2
from psycopg2.extras import Json

# Optional IBKR dependency
try:
    from ib_insync import IB, Stock, ScannerSubscription  # type: ignore
except Exception:  # pragma: no cover
    IB = None  # type: ignore
    Stock = None  # type: ignore
    ScannerSubscription = None  # type: ignore


DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

ENGINE_ID = "engine-1"

FEED_PROVIDER = os.getenv("FEED_PROVIDER", "DEMO").strip().upper()  # DEMO | IBKR

IB_HOST = os.getenv("IB_HOST", "host.docker.internal").strip()
IB_PORT = int(os.getenv("IB_PORT", "7497"))
IB_CLIENT_ID = int(os.getenv("IB_CLIENT_ID", "71"))
IB_MARKET_DATA_TYPE = int(os.getenv("IB_MARKET_DATA_TYPE", "3"))
IB_CONNECT_TIMEOUT = int(os.getenv("IB_CONNECT_TIMEOUT", "15"))

STALE_QUOTE_SEC = int(os.getenv("STALE_QUOTE_SEC", "120"))

# Fallback symbols when IBKR scanner returns empty (e.g. market closed)
IB_FALLBACK_SYMBOLS = [s.strip() for s in os.getenv("IB_FALLBACK_SYMBOLS", "SPY,QQQ,AAPL").split(",") if s.strip()]

SCAN_ENABLED = os.getenv("SCAN_ENABLED", "1").strip() in ("1", "true", "TRUE", "yes", "YES")
SCAN_PRICE_MIN = float(os.getenv("SCAN_PRICE_MIN", "15"))
SCAN_PRICE_MAX = float(os.getenv("SCAN_PRICE_MAX", "40"))
SCAN_MAX_ROWS = int(os.getenv("SCAN_MAX_ROWS", "25"))
SCAN_REFRESH_SEC = int(os.getenv("SCAN_REFRESH_SEC", "60"))
SCAN_CODE = os.getenv("SCAN_CODE", "MOST_ACTIVE").strip().upper()
SCAN_LOCATION = os.getenv("SCAN_LOCATION", "STK.US.MAJOR").strip().upper()

STRATEGY_ID = os.getenv("STRATEGY_ID", "scalp_finder")
STRATEGY_VERSION = os.getenv("STRATEGY_VERSION", "0.6.0-clean")

MIN_HOLD_BARS = int(os.getenv("MIN_HOLD_BARS", "1"))
COOLDOWN_BARS = int(os.getenv("COOLDOWN_BARS", "1"))

LOG_PATH = os.getenv("LOG_PATH", "").strip()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def log_event(event_type: str, payload: Dict[str, Any]) -> None:
    if not LOG_PATH:
        return
    rec = {"ts_utc": iso(utc_now()), "type": event_type, **payload}
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        return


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


def write_engine_status(
    *,
    provider: str,
    connected: bool,
    any_fresh: bool,
    last_error: Optional[str],
    stats: Dict[str, Any],
) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO engine_status(engine_id, ts_utc, provider, connected, any_fresh, last_error, stats)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT(engine_id) DO UPDATE SET
                  ts_utc=EXCLUDED.ts_utc,
                  provider=EXCLUDED.provider,
                  connected=EXCLUDED.connected,
                  any_fresh=EXCLUDED.any_fresh,
                  last_error=EXCLUDED.last_error,
                  stats=EXCLUDED.stats
                """,
                (
                    ENGINE_ID,
                    utc_now(),
                    provider,
                    connected,
                    any_fresh,
                    last_error,
                    Json(stats),
                ),
            )
        conn.commit()


@dataclass
class Bar:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class SymbolState:
    symbol: str
    conid: Optional[int]
    price: float
    bars: List[Bar]
    in_position: bool = False
    side: Optional[str] = None  # LONG | SHORT
    entry_price: Optional[float] = None
    entry_ts: Optional[datetime] = None
    stop_price: Optional[float] = None
    target_price: Optional[float] = None
    min_hold_left: int = 0
    cooldown_left: int = 0


def _ema(values: List[float], period: int) -> List[float]:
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


def _vwap(closes: List[float], vols: List[float], window: int = 50) -> List[float]:
    out: List[float] = []
    for i in range(len(closes)):
        start = max(0, i - window + 1)
        pv = 0.0
        vv = 0.0
        for j in range(start, i + 1):
            vol = float(vols[j] or 0.0)
            pv += float(closes[j]) * vol
            vv += vol
        out.append((pv / vv) if vv > 0 else float(closes[i]))
    return out


def _deterministic_noise(sym: str, t: float) -> float:
    # Deterministic pseudo-random noise based on symbol + time bucket.
    base = sum(ord(c) for c in sym) % 97
    return math.sin(t / 17.0 + base) * 0.0015 + math.sin(t / 53.0 + base * 0.37) * 0.0009


def demo_scanner_candidates(run_index: int) -> List[Tuple[str, float, int]]:
    # Deterministic rotating list of synthetic candidates in the 15-40 range.
    base_symbols = [
        "ASTS",
        "RKLB",
        "SOFI",
        "PLTR",
        "HOOD",
        "RIVN",
        "LCID",
        "PATH",
        "AFRM",
        "SNAP",
        "U",
        "DKNG",
        "NET",
        "FUBO",
        "IONQ",
        "HIMS",
        "ETSY",
        "TWLO",
        "ROKU",
        "SHOP",
        "NIO",
        "AMD",
        "NVDA",
        "AAPL",
        "TSLA",
        "MSFT",
        "META",
        "AMZN",
        "GOOGL",
        "INTC",
    ]
    # Rotate
    n = len(base_symbols)
    start = (run_index * 5) % n
    rotated = base_symbols[start:] + base_symbols[:start]

    out: List[Tuple[str, float, int]] = []
    for i, sym in enumerate(rotated):
        # synthetic price in range
        seed = (sum(ord(c) for c in sym) % 1000) / 1000.0
        price = SCAN_PRICE_MIN + (SCAN_PRICE_MAX - SCAN_PRICE_MIN) * (0.15 + 0.7 * seed)
        vol = int(1_000_000 * (0.2 + (seed % 0.8)))
        if SCAN_PRICE_MIN <= price <= SCAN_PRICE_MAX:
            out.append((sym, float(round(price, 2)), vol))
        if len(out) >= SCAN_MAX_ROWS:
            break
    return out


def db_insert_scanner_run(provider: str, cfg: Dict[str, Any], results: List[Dict[str, Any]]) -> uuid.UUID:
    run_id = uuid.uuid4()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO scanner_runs(scanner_run_id, ts_utc, provider, config, raw) VALUES (%s,%s,%s,%s,%s)",
                (str(run_id), utc_now(), provider, Json(cfg), Json({"results": results})),
            )
            for r in results:
                cur.execute(
                    """
                    INSERT INTO scanner_results(scanner_run_id, symbol, conid, rank, last_price, volume, meta)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(scanner_run_id, symbol) DO NOTHING
                    """,
                    (
                        str(run_id),
                        r.get("symbol"),
                        r.get("conid"),
                        r.get("rank"),
                        r.get("last_price"),
                        r.get("volume"),
                        Json(r.get("meta") or {}),
                    ),
                )
        conn.commit()

    return run_id


def db_set_universe(run_id: uuid.UUID, symbols: List[Tuple[str, Optional[int]]]) -> None:
    now = utc_now()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE universe_membership")
            for sym, conid in symbols:
                cur.execute(
                    "INSERT INTO universe_membership(symbol, conid, active_since_ts, source_scanner_run_id) VALUES (%s,%s,%s,%s)",
                    (sym, conid, now, str(run_id)),
                )
        conn.commit()


def db_write_bar(symbol: str, timeframe: str, bar: Bar, source: str) -> None:
    snap_id = uuid.uuid4()
    ohlcv = {
        "open": float(bar.open),
        "high": float(bar.high),
        "low": float(bar.low),
        "close": float(bar.close),
        "volume": float(bar.volume),
    }
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO market_snapshots(snapshot_id, ts_utc, source, symbol, timeframe, last_price, ohlcv, raw)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    str(snap_id),
                    bar.ts,
                    source,
                    symbol,
                    timeframe,
                    float(bar.close),
                    Json(ohlcv),
                    Json({}),
                ),
            )
        conn.commit()


def db_emit_signal(symbol: str, payload: Dict[str, Any]) -> None:
    signal_id = uuid.uuid4()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO signal_events(signal_id, ts_utc, symbol, strategy_id, strategy_version, payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    str(signal_id),
                    utc_now(),
                    symbol,
                    STRATEGY_ID,
                    STRATEGY_VERSION,
                    Json(payload),
                ),
            )
        conn.commit()


def db_open_trade(symbol: str, side: str, entry_price: float) -> uuid.UUID:
    trade_id = uuid.uuid4()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sim_trades(trade_id, ts_open, symbol, side, entry_price, qty, meta) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (str(trade_id), utc_now(), symbol, side, float(entry_price), 1.0, Json({})),
            )
        conn.commit()
    return trade_id


def db_close_trade(trade_id: uuid.UUID, exit_price: float) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT symbol, side, entry_price, qty FROM sim_trades WHERE trade_id=%s", (str(trade_id),))
            row = cur.fetchone()
            if not row:
                return
            symbol, side, entry_price, qty = row
            pnl = (float(exit_price) - float(entry_price)) * float(qty)
            if side == "SHORT":
                pnl = -pnl

            cur.execute(
                """
                UPDATE sim_trades
                SET ts_close=%s, exit_price=%s, pnl=%s
                WHERE trade_id=%s
                """,
                (utc_now(), float(exit_price), float(pnl), str(trade_id)),
            )
        conn.commit()


class DemoEngine:
    def __init__(self) -> None:
        self.states: Dict[str, SymbolState] = {}
        self.last_scanner_ts = 0.0
        self.run_index = 0
        self.last_bar_ts: Optional[datetime] = None

        # Demo speed: treat 10 seconds as "1m" for fast visual feedback.
        self.bar_interval_sec = 10

    def step(self) -> None:
        now = time.time()

        # scanner refresh (run immediately on first step, then every SCAN_REFRESH_SEC)
        if SCAN_ENABLED and (self.last_scanner_ts == 0.0 or (now - self.last_scanner_ts) >= SCAN_REFRESH_SEC):
            self.run_index += 1
            self.last_scanner_ts = now

            cand = demo_scanner_candidates(self.run_index)
            results: List[Dict[str, Any]] = []
            universe: List[Tuple[str, Optional[int]]] = []

            for rank, (sym, price, vol) in enumerate(cand, start=1):
                results.append(
                    {
                        "symbol": sym,
                        "conid": None,
                        "rank": rank,
                        "last_price": price,
                        "volume": vol,
                        "meta": {"source": "demo"},
                    }
                )
                universe.append((sym, None))
                if sym not in self.states:
                    # seed price and initial bars
                    st = SymbolState(symbol=sym, conid=None, price=price, bars=[])
                    self.states[sym] = st
                    self._seed_bars(st)

            cfg = {
                "price_min": SCAN_PRICE_MIN,
                "price_max": SCAN_PRICE_MAX,
                "max_rows": SCAN_MAX_ROWS,
                "refresh_sec": SCAN_REFRESH_SEC,
                "code": SCAN_CODE,
                "location": SCAN_LOCATION,
            }
            run_id = db_insert_scanner_run("DEMO", cfg, results)
            db_set_universe(run_id, universe)
            log_event("scanner_run", {"provider": "DEMO", "count": len(results)})

        # update each symbol
        for sym, st in list(self.states.items()):
            self._tick_symbol(st)

    def _seed_bars(self, st: SymbolState) -> None:
        # seed 200 "1m" bars (compressed time)
        base_ts = utc_now()
        base_price = st.price
        rng = random.Random(sum(ord(c) for c in st.symbol) + 1337)
        for i in range(200):
            # synthetic older bars
            t = base_ts.timestamp() - (200 - i) * self.bar_interval_sec
            ts = datetime.fromtimestamp(t, tz=timezone.utc)
            drift = _deterministic_noise(st.symbol, t) + (rng.random() - 0.5) * 0.001
            base_price = max(1.0, base_price * (1.0 + drift))
            o = base_price * (1.0 + (rng.random() - 0.5) * 0.001)
            c = base_price
            hi = max(o, c) * (1.0 + rng.random() * 0.002)
            lo = min(o, c) * (1.0 - rng.random() * 0.002)
            vol = 1000.0 + rng.random() * 5000.0
            bar = Bar(ts=ts, open=o, high=hi, low=lo, close=c, volume=vol)
            st.bars.append(bar)
            db_write_bar(st.symbol, "1m", bar, source="DEMO")
            self.last_bar_ts = bar.ts

    def _tick_symbol(self, st: SymbolState) -> None:
        # Update synthetic price and produce a new bar every bar_interval_sec.
        t = time.time()
        noise = _deterministic_noise(st.symbol, t)
        st.price = max(1.0, st.price * (1.0 + noise))

        # bar close schedule
        if not st.bars:
            return
        last_bar = st.bars[-1]
        if (utc_now() - last_bar.ts).total_seconds() >= self.bar_interval_sec:
            # create next bar
            ts = utc_now()
            o = last_bar.close
            c = st.price
            hi = max(o, c) * (1.0 + abs(noise) * 3.0)
            lo = min(o, c) * (1.0 - abs(noise) * 3.0)
            vol = max(100.0, last_bar.volume * (0.8 + abs(noise) * 80.0))
            bar = Bar(ts=ts, open=o, high=hi, low=lo, close=c, volume=vol)
            st.bars.append(bar)
            st.bars = st.bars[-400:]
            db_write_bar(st.symbol, "1m", bar, source="DEMO")
            self.last_bar_ts = bar.ts

            # Strategy evaluation on bar close
            self._evaluate_strategy(st)

    def _evaluate_strategy(self, st: SymbolState) -> None:
        closes = [b.close for b in st.bars]
        vols = [b.volume for b in st.bars]
        if len(closes) < 30:
            return

        ema9 = _ema(closes, 9)
        ema21 = _ema(closes, 21)
        vw = _vwap(closes, vols, 50)

        i = len(closes) - 1
        prev = i - 1
        price = closes[i]

        trend_up = ema9[i] > ema21[i]
        trend_down = ema9[i] < ema21[i]

        # Relative volume
        avg_vol = sum(vols[max(0, i - 20) : i + 1]) / float(min(21, i + 1))
        relvol = vols[i] / avg_vol if avg_vol > 0 else 1.0

        # Simple cross rules
        cross_up_vwap = closes[prev] <= vw[prev] and closes[i] > vw[i]
        cross_dn_vwap = closes[prev] >= vw[prev] and closes[i] < vw[i]

        # Cooldown handling
        if not st.in_position and st.cooldown_left > 0:
            st.cooldown_left -= 1

        # Entry conditions
        if not st.in_position and st.cooldown_left == 0:
            if trend_up and cross_up_vwap and relvol >= 1.2:
                st.in_position = True
                st.side = "LONG"
                st.entry_price = price
                st.entry_ts = utc_now()
                st.min_hold_left = max(0, MIN_HOLD_BARS)
                st.stop_price = price * 0.995
                st.target_price = price * 1.007
                trade_id = db_open_trade(st.symbol, st.side, price)
                st._trade_id = trade_id  # type: ignore

                db_emit_signal(
                    st.symbol,
                    {
                        "symbol": st.symbol,
                        "action": "ENTER",
                        "side": "LONG",
                        "entry": price,
                        "stop": st.stop_price,
                        "target": st.target_price,
                        "ttl_sec": 600,
                        "rationale": ["TREND_UP", "VWAP_CROSS_UP", "RELVOL_OK"],
                        "strategy_id": STRATEGY_ID,
                        "strategy_version": STRATEGY_VERSION,
                    },
                )
                return

            if trend_down and cross_dn_vwap and relvol >= 1.2:
                st.in_position = True
                st.side = "SHORT"
                st.entry_price = price
                st.entry_ts = utc_now()
                st.min_hold_left = max(0, MIN_HOLD_BARS)
                st.stop_price = price * 1.005
                st.target_price = price * 0.993
                trade_id = db_open_trade(st.symbol, st.side, price)
                st._trade_id = trade_id  # type: ignore

                db_emit_signal(
                    st.symbol,
                    {
                        "symbol": st.symbol,
                        "action": "ENTER",
                        "side": "SHORT",
                        "entry": price,
                        "stop": st.stop_price,
                        "target": st.target_price,
                        "ttl_sec": 600,
                        "rationale": ["TREND_DOWN", "VWAP_CROSS_DOWN", "RELVOL_OK"],
                        "strategy_id": STRATEGY_ID,
                        "strategy_version": STRATEGY_VERSION,
                    },
                )
                return

        # In-position management
        if st.in_position:
            # Decrement min-hold at each bar close
            if st.min_hold_left > 0:
                st.min_hold_left -= 1

            # Emergency exit if stop breached (allowed even during min-hold)
            bar = st.bars[-1]
            if st.side == "LONG" and st.stop_price and bar.low <= st.stop_price:
                self._exit(st, exit_price=st.stop_price, reason="STOP")
                return
            if st.side == "SHORT" and st.stop_price and bar.high >= st.stop_price:
                self._exit(st, exit_price=st.stop_price, reason="STOP")
                return

            # Normal exit only if min-hold satisfied
            if st.min_hold_left <= 0:
                if st.side == "LONG" and st.target_price and bar.high >= st.target_price:
                    self._exit(st, exit_price=st.target_price, reason="TARGET")
                    return
                if st.side == "SHORT" and st.target_price and bar.low <= st.target_price:
                    self._exit(st, exit_price=st.target_price, reason="TARGET")
                    return

                # simple invalidation
                if st.side == "LONG" and bar.close < vw[i]:
                    self._exit(st, exit_price=bar.close, reason="VWAP_LOSS")
                    return
                if st.side == "SHORT" and bar.close > vw[i]:
                    self._exit(st, exit_price=bar.close, reason="VWAP_LOSS")
                    return

    def _exit(self, st: SymbolState, exit_price: float, reason: str) -> None:
        trade_id = getattr(st, "_trade_id", None)
        if trade_id:
            db_close_trade(trade_id, exit_price)

        db_emit_signal(
            st.symbol,
            {
                "symbol": st.symbol,
                "action": "EXIT",
                "side": st.side,
                "exit": exit_price,
                "reason": reason,
                "strategy_id": STRATEGY_ID,
                "strategy_version": STRATEGY_VERSION,
            },
        )

        st.in_position = False
        st.side = None
        st.entry_price = None
        st.entry_ts = None
        st.stop_price = None
        st.target_price = None
        st.min_hold_left = 0
        st.cooldown_left = max(0, COOLDOWN_BARS)
        if hasattr(st, "_trade_id"):
            delattr(st, "_trade_id")


class IbkrEngine:
    def __init__(self) -> None:
        self.last_scanner_ts = 0.0
        self.last_bar_ts: Optional[datetime] = None
        self._connected = False
        self._last_error: Optional[str] = None
        self.ib: Optional[Any] = None
        self.universe: List[Tuple[str, Optional[int]]] = []

        # hard cap to avoid pacing melt while prototyping
        self.max_symbols = min(SCAN_MAX_ROWS, int(os.getenv("IB_MAX_SYMBOLS", "10")))

    def step(self) -> None:
        # Basic: connect + scanner + seed latest bars.
        if IB is None:
            self._connected = False
            self._last_error = "ib_insync_not_installed"
            return

        try:
            if not self.ib or not getattr(self.ib, "isConnected", lambda: False)():
                self.ib = IB()
                self.ib.connect(
                    IB_HOST, IB_PORT, clientId=IB_CLIENT_ID, readonly=True, timeout=IB_CONNECT_TIMEOUT
                )
                self.ib.reqMarketDataType(IB_MARKET_DATA_TYPE)

            self._connected = True
            self._last_error = None

            now = time.time()
            if SCAN_ENABLED and (now - self.last_scanner_ts) >= SCAN_REFRESH_SEC:
                self.last_scanner_ts = now
                self._run_scanner()

            # If still no universe (scanner not run yet or returned empty), use fallback
            if not self.universe and IB_FALLBACK_SYMBOLS:
                fallback = [(s, None) for s in IB_FALLBACK_SYMBOLS]
                run_id = db_insert_scanner_run(
                    "IBKR",
                    {"fallback": True, "symbols": IB_FALLBACK_SYMBOLS},
                    [{"symbol": s, "conid": None, "rank": i, "last_price": None, "volume": None, "meta": {"source": "fallback"}} for i, (s, _) in enumerate(fallback, 1)],
                )
                db_set_universe(run_id, fallback)
                self.universe = fallback

            # Seed or refresh bars for universe (poll)
            for sym, conid in self.universe[: self.max_symbols]:
                self._seed_latest_bar(sym)

        except Exception as e:
            self._connected = False
            err = str(e)
            self._last_error = f"{err} | TWS {IB_HOST}:{IB_PORT} - ensure running, API enabled"
            # best-effort disconnect
            try:
                if self.ib:
                    self.ib.disconnect()
            except Exception:
                pass
            self.ib = None

    def _run_scanner(self) -> None:
        assert self.ib is not None
        sub = ScannerSubscription()
        sub.instrument = "STK"
        sub.locationCode = SCAN_LOCATION
        sub.scanCode = SCAN_CODE
        sub.abovePrice = SCAN_PRICE_MIN
        sub.belowPrice = SCAN_PRICE_MAX
        sub.aboveVolume = 100000  # min volume filter

        cfg = {
            "price_min": SCAN_PRICE_MIN,
            "price_max": SCAN_PRICE_MAX,
            "max_rows": self.max_symbols,
            "refresh_sec": SCAN_REFRESH_SEC,
            "code": SCAN_CODE,
            "location": SCAN_LOCATION,
        }

        # NOTE: IBKR scanner filters vary; this is a best-effort minimal implementation.
        scan = self.ib.reqScannerSubscription(sub, [], [])

        results: List[Dict[str, Any]] = []
        universe: List[Tuple[str, Optional[int]]] = []

        for rank, item in enumerate(scan[: self.max_symbols], start=1):
            sym = str(item.contractDetails.contract.symbol).upper()
            conid = int(item.contractDetails.contract.conId)

            # Price is not always included; we store it if present.
            last_price = None
            try:
                last_price = float(getattr(item, "last", None) or 0.0) or None
            except Exception:
                last_price = None

            # Apply price filter only when we have price.
            if last_price is not None:
                if not (SCAN_PRICE_MIN <= last_price <= SCAN_PRICE_MAX):
                    continue

            results.append(
                {
                    "symbol": sym,
                    "conid": conid,
                    "rank": rank,
                    "last_price": last_price,
                    "volume": None,
                    "meta": {"source": "ibkr_scanner"},
                }
            )
            universe.append((sym, conid))

        if universe:
            run_id = db_insert_scanner_run("IBKR", cfg, results)
            db_set_universe(run_id, universe)
            self.universe = universe
            log_event("scanner_run", {"provider": "IBKR", "count": len(results)})
        else:
            # Scanner returned empty (e.g. market closed) - use fallback symbols
            fallback = [(s, None) for s in IB_FALLBACK_SYMBOLS]
            if fallback:
                run_id = db_insert_scanner_run("IBKR", {**cfg, "fallback": True}, [{"symbol": s, "conid": None, "rank": i, "last_price": None, "volume": None, "meta": {"source": "fallback"}} for i, (s, _) in enumerate(fallback, 1)])
                db_set_universe(run_id, fallback)
                self.universe = fallback

    def _seed_latest_bar(self, symbol: str) -> None:
        assert self.ib is not None
        contract = Stock(symbol, "SMART", "USD")
        self.ib.qualifyContracts(contract)

        bars = self.ib.reqHistoricalData(
            contract,
            endDateTime="",
            durationStr="1800 S",
            barSizeSetting="1 min",
            whatToShow="TRADES",
            useRTH=0,
            formatDate=1,
        )
        if not bars:
            return
        b = bars[-1]
        ts = b.date
        if not isinstance(ts, datetime):
            # ib_insync sometimes provides string; skip
            return
        ts = ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)

        bar = Bar(ts=ts, open=float(b.open), high=float(b.high), low=float(b.low), close=float(b.close), volume=float(b.volume))
        db_write_bar(symbol, "1m", bar, source="IBKR")
        self.last_bar_ts = ts

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error


def main() -> None:
    ensure_schema()

    provider = FEED_PROVIDER
    engine: Any
    if provider == "IBKR":
        engine = IbkrEngine()
    else:
        provider = "DEMO"
        engine = DemoEngine()

    last_status_ts = 0.0

    while True:
        try:
            engine.step()
            time.sleep(0.1)  # avoid tight loop

            now = time.time()
            if (now - last_status_ts) >= 2.0:
                last_status_ts = now

                connected = True
                last_error: Optional[str] = None
                last_bar_ts: Optional[datetime] = getattr(engine, "last_bar_ts", None)

                if provider == "IBKR":
                    connected = bool(getattr(engine, "connected", False))
                    last_error = getattr(engine, "last_error", None)

                any_fresh = False
                if last_bar_ts:
                    age = (utc_now() - last_bar_ts).total_seconds()
                    any_fresh = age <= float(STALE_QUOTE_SEC)

                stats = {
                    "strategy_id": STRATEGY_ID,
                    "strategy_version": STRATEGY_VERSION,
                    "last_bar_ts": last_bar_ts.isoformat() if last_bar_ts else None,
                    "scan_enabled": SCAN_ENABLED,
                    "scan_refresh_sec": SCAN_REFRESH_SEC,
                    "scan_price_min": SCAN_PRICE_MIN,
                    "scan_price_max": SCAN_PRICE_MAX,
                    "scan_max_rows": SCAN_MAX_ROWS,
                    "min_hold_bars": MIN_HOLD_BARS,
                    "cooldown_bars": COOLDOWN_BARS,
                }

                write_engine_status(
                    provider=provider,
                    connected=connected,
                    any_fresh=any_fresh,
                    last_error=last_error,
                    stats=stats,
                )

        except Exception as e:
            # Fail closed: report error but keep process alive.
            write_engine_status(
                provider=provider,
                connected=False,
                any_fresh=False,
                last_error=str(e),
                stats={},
            )
            time.sleep(2.0)

        time.sleep(0.25)


if __name__ == "__main__":
    main()
