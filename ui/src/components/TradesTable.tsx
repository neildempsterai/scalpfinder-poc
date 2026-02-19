import type { Trade } from '../lib/types'

function pnlClass(pnl: number | null) {
  if (pnl === null || Number.isNaN(pnl)) return ''
  return pnl >= 0 ? 'pnl-pos' : 'pnl-neg'
}

export default function TradesTable(props: { trades: Trade[] }) {
  const { trades } = props

  return (
    <div className="panel" style={{ height: '100%' }}>
      <div className="panel-title">
        <h3>Shadow trades</h3>
        <span className="small">deterministic</span>
      </div>
      <div className="panel-content" style={{ padding: 0 }}>
        <table className="table">
          <thead>
            <tr>
              <th>Open</th>
              <th>Side</th>
              <th>Entry</th>
              <th>Exit</th>
              <th>P&amp;L</th>
            </tr>
          </thead>
          <tbody>
            {trades.length === 0 && (
              <tr>
                <td colSpan={5} className="small" style={{ padding: 10 }}>
                  No trades yet.
                </td>
              </tr>
            )}
            {trades.slice(0, 50).map((t) => (
              <tr key={t.trade_id}>
                <td>{new Date(t.ts_open).toLocaleTimeString()}</td>
                <td>{t.side}</td>
                <td>{t.entry_price.toFixed(2)}</td>
                <td>{t.exit_price === null ? '—' : t.exit_price.toFixed(2)}</td>
                <td className={pnlClass(t.pnl)}>{t.pnl === null ? '—' : t.pnl.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
