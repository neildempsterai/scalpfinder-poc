import type { Signal } from '../lib/types'

export default function SignalsPanel(props: { signals: Signal[] }) {
  const { signals } = props
  return (
    <div className="panel">
      <div className="panel-title">
        <h3>Signals</h3>
        <span className="small">latest first</span>
      </div>
      <div className="panel-content">
        <div className="list">
          {signals.length === 0 && <div className="small">No signals yet.</div>}
          {signals.slice(0, 50).map((s, idx) => (
            <div key={`${s.ts_utc || idx}`} className="item" style={{ cursor: 'default' }}>
              <div>
                <div className="sym">
                  {s.action} {s.side}
                </div>
                <div className="small">{s.ts_utc ? new Date(s.ts_utc).toLocaleTimeString() : '—'}</div>
              </div>
              <div className="small">{(s.rationale || []).slice(0, 2).join(', ') || s.reason || '—'}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
