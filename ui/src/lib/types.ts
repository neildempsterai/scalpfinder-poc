export type EngineStatus = {
  engine_id?: string
  ts_utc?: string
  provider?: string
  connected?: boolean
  any_fresh?: boolean
  last_error?: string | null
  stats?: Record<string, any>
}

export type Candidate = {
  symbol: string
  price: number | null
  active_since_ts: string
}

export type Bar = {
  time: number
  open: number
  high: number
  low: number
  close: number
  volume: number
}

export type LinePoint = { time: number; value: number }

export type Indicators = {
  ema9: LinePoint[]
  ema21: LinePoint[]
  vwap: LinePoint[]
}

export type Signal = {
  ts_utc?: string
  symbol?: string
  action?: 'ENTER' | 'EXIT'
  side?: 'LONG' | 'SHORT'
  entry?: number
  stop?: number
  target?: number
  exit?: number
  reason?: string
  rationale?: string[]
  strategy_id?: string
  strategy_version?: string
}

export type Trade = {
  trade_id: string
  symbol: string
  side: 'LONG' | 'SHORT'
  ts_open: string
  ts_close: string | null
  entry_price: number
  exit_price: number | null
  qty: number
  pnl: number | null
}

export type TerminalResponse = {
  as_of_utc: string
  symbol: string
  timeframe: '1m' | '5m'
  engine: EngineStatus
  candidates: Candidate[]
  chart: {
    bars: Bar[]
    indicators: Indicators
  }
  signals: Signal[]
  trades: Trade[]
}
