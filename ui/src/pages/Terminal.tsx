import { useEffect, useMemo, useState } from 'react'

import ChartPanel, { ChartType } from '../components/ChartPanel'
import QuickFirePanel from '../components/QuickFirePanel'
import ScannerPanel from '../components/ScannerPanel'
import SignalsPanel from '../components/SignalsPanel'
import TradesTable from '../components/TradesTable'
import WatchlistPanel from '../components/WatchlistPanel'

import { fetchTerminal, purgeAll } from '../lib/api'
import type { TerminalResponse } from '../lib/types'
import { addToWatchlist, loadWatchlist, removeFromWatchlist, saveWatchlist } from '../lib/watchlist'

function badgeClass(ok: boolean | undefined) {
  if (ok === undefined) return 'badge'
  return ok ? 'badge ok' : 'badge bad'
}

export default function Terminal() {
  const [leftTab, setLeftTab] = useState<'WATCHLIST' | 'SCANNER'>('SCANNER')

  const [watchlist, setWatchlist] = useState<string[]>(() => loadWatchlist())
  const [selected, setSelected] = useState<string>('')

  const [tf, setTf] = useState<'1m' | '5m'>('1m')
  const [chartType, setChartType] = useState<ChartType>('CANDLE')
  const [showVolume, setShowVolume] = useState(true)
  const [volumeHeight, setVolumeHeight] = useState(0.12) // 5–40% of chart
  const [showEma, setShowEma] = useState(true)
  const [showVwap, setShowVwap] = useState(true)
  const [auto, setAuto] = useState(true)

  const [data, setData] = useState<TerminalResponse | null>(null)
  const [err, setErr] = useState<string | null>(null)

  // Persist watchlist
  useEffect(() => {
    saveWatchlist(watchlist)
  }, [watchlist])

  // If no selected, default to first scanner candidate once loaded
  useEffect(() => {
    if (selected) return
    if (data?.candidates?.length) {
      setSelected(data.candidates[0].symbol)
    } else if (watchlist.length) {
      setSelected(watchlist[0])
    }
  }, [data?.candidates, selected, watchlist])

  // Poll terminal data
  useEffect(() => {
    let cancelled = false
    let timer: any

    async function tick() {
      try {
        const res = await fetchTerminal(selected || null, tf, 240)
        if (!cancelled) {
          setData(res)
          setErr(null)
        }
      } catch (e: any) {
        if (!cancelled) setErr(String(e?.message || e))
      } finally {
        if (!cancelled && auto) timer = setTimeout(tick, 1500)
      }
    }

    tick()

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [selected, tf, auto])

  const candidates = data?.candidates || []
  const bars = data?.chart?.bars || []
  const indicators = data?.chart?.indicators || { ema9: [], ema21: [], vwap: [] }
  const signals = data?.signals || []
  const trades = data?.trades || []
  const engine = data?.engine || {}

  const latestSignal = useMemo(() => {
    return signals.length ? signals[0] : null
  }, [signals])

  return (
    <div className="terminal">
      <div className="header">
        <div className="left">
          <div style={{ fontWeight: 800, letterSpacing: '0.02em' }}>ScalpFinder</div>
          <span className="badge">v0.6.0-clean</span>
          <span className={badgeClass(Boolean(engine.connected))}>
            {engine.connected ? 'CONNECTED' : 'DISCONNECTED'}
          </span>
          <span className={badgeClass(Boolean(engine.any_fresh))}>{engine.any_fresh ? 'FRESH' : 'STALE'}</span>
          <span className="badge">{engine.provider || '—'}</span>
          {engine.last_error && <span className="badge bad">{String(engine.last_error).slice(0, 60)}</span>}
        </div>

        <div className="controls">
          <label className="toggle">
            <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
            auto
          </label>

          <button
            onClick={async () => {
              if (!confirm('Purge ALL DB data (signals, trades, bars, scanner)?')) return
              await purgeAll()
              setSelected('')
            }}
          >
            Purge
          </button>
        </div>
      </div>

      <div className="body">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, minHeight: 0 }}>
          <div className="panel">
            <div className="panel-title">
              <h3>Lists</h3>
              <div className="controls">
                <button onClick={() => setLeftTab('SCANNER')} style={{ opacity: leftTab === 'SCANNER' ? 1 : 0.6 }}>
                  Scanner
                </button>
                <button
                  onClick={() => setLeftTab('WATCHLIST')}
                  style={{ opacity: leftTab === 'WATCHLIST' ? 1 : 0.6 }}
                >
                  Watchlist
                </button>
              </div>
            </div>
            <div className="panel-content">
              <div className="small">
                Watchlist is yours (local). Scanner universe is bot-owned (separate). The bot never writes your watchlist.
              </div>
            </div>
          </div>

          {leftTab === 'WATCHLIST' ? (
            <WatchlistPanel
              watchlist={watchlist}
              selected={selected}
              onSelect={setSelected}
              onAdd={(sym) => setWatchlist((w) => addToWatchlist(w, sym))}
              onRemove={(sym) => setWatchlist((w) => removeFromWatchlist(w, sym))}
            />
          ) : (
            <ScannerPanel candidates={candidates} selected={selected} onSelect={setSelected} />
          )}
        </div>

        <div className="panel">
          <div className="panel-title">
            <h3>Chart</h3>
            <span className="small">{selected || '—'}</span>
          </div>

          <div className="chart-wrap">
            <div className="chart-toolbar">
              <div className="controls">
                <select value={tf} onChange={(e) => setTf(e.target.value as '1m' | '5m')}>
                  <option value="1m">1m</option>
                  <option value="5m">5m</option>
                </select>

                <select value={chartType} onChange={(e) => setChartType(e.target.value as ChartType)}>
                  <option value="CANDLE">Candles</option>
                  <option value="LINE">Line</option>
                </select>

                <label className="toggle">
                  <input type="checkbox" checked={showVolume} onChange={(e) => setShowVolume(e.target.checked)} />
                  volume
                </label>
                {showVolume && (
                  <label className="toggle" title="Volume bar height">
                    <span style={{ fontSize: 11, opacity: 0.8 }}>vol ht</span>
                    <input
                      type="range"
                      min={0.05}
                      max={0.4}
                      step={0.01}
                      value={volumeHeight}
                      onChange={(e) => setVolumeHeight(Number(e.target.value))}
                      style={{ width: 60, verticalAlign: 'middle' }}
                    />
                  </label>
                )}
                <label className="toggle">
                  <input type="checkbox" checked={showEma} onChange={(e) => setShowEma(e.target.checked)} />
                  EMA
                </label>
                <label className="toggle">
                  <input type="checkbox" checked={showVwap} onChange={(e) => setShowVwap(e.target.checked)} />
                  VWAP
                </label>
              </div>

              <div className="small">
                {bars.length ? `${bars.length} bars` : 'no bars'} {err ? `• ${err}` : ''}
              </div>
            </div>

            <div className="chart-box">
              <ChartPanel
                bars={bars}
                indicators={indicators}
                chartType={chartType}
                showVolume={showVolume}
                showEma={showEma}
                showVwap={showVwap}
                volumeHeight={volumeHeight}
              />
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, minHeight: 0 }}>
          <QuickFirePanel symbol={selected} engine={engine} latestSignal={latestSignal} />
          <SignalsPanel signals={signals} />
        </div>
      </div>

      <div className="footer">
        <TradesTable trades={trades} />
      </div>
    </div>
  )
}
