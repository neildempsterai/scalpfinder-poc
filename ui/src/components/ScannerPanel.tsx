import type { Candidate } from '../lib/types'

function fmtPrice(p: number | null) {
  if (p === null || Number.isNaN(p)) return '—'
  return p.toFixed(2)
}

export default function ScannerPanel(props: {
  candidates: Candidate[]
  selected: string
  onSelect: (sym: string) => void
}) {
  const { candidates, selected, onSelect } = props

  return (
    <div className="panel">
      <div className="panel-title">
        <h3>Scanner universe</h3>
        <span className="small">bot owned</span>
      </div>
      <div className="panel-content">
        <div className="list">
          {candidates.length === 0 && <div className="small">No candidates yet.</div>}
          {candidates.map((c) => (
            <div
              key={c.symbol}
              className={`item ${selected === c.symbol ? 'active' : ''}`}
              onClick={() => onSelect(c.symbol)}
            >
              <div>
                <div className="sym">{c.symbol}</div>
                <div className="small">since {new Date(c.active_since_ts).toLocaleTimeString()}</div>
              </div>
              <div className="price">{fmtPrice(c.price)}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
