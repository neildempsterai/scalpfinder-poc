import type { TerminalResponse } from './types'

export async function fetchTerminal(symbol: string | null, tf: '1m' | '5m', limit = 200): Promise<TerminalResponse> {
  const params = new URLSearchParams()
  if (symbol) params.set('symbol', symbol)
  params.set('tf', tf)
  params.set('limit', String(limit))

  const res = await fetch(`/api/terminal?${params.toString()}`)
  if (!res.ok) throw new Error(`terminal: ${res.status}`)
  return res.json()
}

export async function purgeAll(): Promise<void> {
  const res = await fetch(`/api/admin/purge`, { method: 'POST' })
  if (!res.ok) throw new Error(`purge: ${res.status}`)
}

export async function fetchConfig(): Promise<Record<string, any>> {
  const res = await fetch(`/api/config`)
  if (!res.ok) throw new Error(`config: ${res.status}`)
  return res.json()
}
