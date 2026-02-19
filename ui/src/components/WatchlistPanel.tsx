import { useMemo, useState } from 'react'

export default function WatchlistPanel(props: {
  watchlist: string[]
  selected: string
  onSelect: (sym: string) => void
  onAdd: (sym: string) => void
  onRemove: (sym: string) => void
}) {
  const { watchlist, selected, onSelect, onAdd, onRemove } = props
  const [input, setInput] = useState('')

  const items = useMemo(() => {
    return watchlist.map((s) => ({ symbol: s }))
  }, [watchlist])

  return (
    <div className="panel">
      <div className="panel-title">
        <h3>Watchlist</h3>
        <span className="small">local only</span>
      </div>
      <div className="panel-content">
        <div className="row" style={{ marginBottom: 8 }}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Add symbol (e.g. TSLA)"
            style={{ width: '100%' }}
          />
          <button
            onClick={() => {
              onAdd(input)
              setInput('')
            }}
          >
            Add
          </button>
        </div>

        <div className="list">
          {items.length === 0 && <div className="small">No watchlist items yet.</div>}
          {items.map((it) => (
            <div
              key={it.symbol}
              className={`item ${selected === it.symbol ? 'active' : ''}`}
              onClick={() => onSelect(it.symbol)}
            >
              <div className="row" style={{ gap: 10 }}>
                <div className="sym">{it.symbol}</div>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  onRemove(it.symbol)
                }}
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
