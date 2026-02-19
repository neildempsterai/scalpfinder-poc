import type { EngineStatus, Signal } from '../lib/types'

function fmt(n: number | undefined | null) {
  if (n === undefined || n === null || Number.isNaN(n)) return '—'
  return n.toFixed(2)
}

export default function QuickFirePanel(props: {
  symbol: string
  engine: EngineStatus
  latestSignal: Signal | null
}) {
  const { symbol, engine, latestSignal } = props

  const side = latestSignal?.side
  const action = latestSignal?.action

  const header = latestSignal
    ? `${action} ${side}`
    : 'No active suggestion'

  return (
    <div className="panel">
      <div className="panel-title">
        <h3>QuickFire</h3>
        <span className="small">{symbol || '—'}</span>
      </div>

      <div className="panel-content">
        <div style={{ marginBottom: 10 }}>
          <div style={{ fontSize: 14, fontWeight: 700 }}>{header}</div>
          <div className="small">
            strategy {engine?.stats?.strategy_id || latestSignal?.strategy_id || '—'} /{' '}
            {engine?.stats?.strategy_version || latestSignal?.strategy_version || '—'}
          </div>
        </div>

        {latestSignal ? (
          <>
            <div className="split" style={{ marginBottom: 8 }}>
              <div>
                <div className="small">Entry</div>
                <div>{fmt(latestSignal.entry)}</div>
              </div>
              <div>
                <div className="small">Stop</div>
                <div>{fmt(latestSignal.stop)}</div>
              </div>
              <div>
                <div className="small">Target</div>
                <div>{fmt(latestSignal.target)}</div>
              </div>
            </div>

            {latestSignal.action === 'EXIT' && (
              <div className="split" style={{ marginBottom: 8 }}>
                <div>
                  <div className="small">Exit</div>
                  <div>{fmt(latestSignal.exit)}</div>
                </div>
                <div>
                  <div className="small">Reason</div>
                  <div>{latestSignal.reason || '—'}</div>
                </div>
              </div>
            )}

            <div style={{ marginTop: 10 }}>
              <div className="small">Rationale</div>
              <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {(latestSignal.rationale || []).length === 0 && <span className="small">—</span>}
                {(latestSignal.rationale || []).map((r) => (
                  <span key={r} className="badge">{r}</span>
                ))}
              </div>
            </div>
          </>
        ) : (
          <div className="small">Waiting for signals…</div>
        )}
      </div>
    </div>
  )
}
