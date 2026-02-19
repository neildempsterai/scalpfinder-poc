const KEY = 'scalpfinder_watchlist_v1'

export function loadWatchlist(): string[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.map((x) => String(x).toUpperCase()).filter(Boolean)
  } catch {
    return []
  }
}

export function saveWatchlist(list: string[]) {
  localStorage.setItem(KEY, JSON.stringify(list))
}

export function addToWatchlist(list: string[], symRaw: string): string[] {
  const sym = String(symRaw || '').trim().toUpperCase()
  if (!sym) return list
  if (list.includes(sym)) return list
  return [sym, ...list].slice(0, 50)
}

export function removeFromWatchlist(list: string[], sym: string): string[] {
  return list.filter((x) => x !== sym)
}
