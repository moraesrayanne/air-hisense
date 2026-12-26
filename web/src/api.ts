export type Mode = 'cool' | 'fan' | 'dry' | 'auto'
export type Fan = 'auto' | 'low' | 'mid' | 'high'
export type Period = 'day' | 'week' | 'month' | 'year'
export type Measure = 'cost' | 'kwh' | 'seconds'

export interface Amount { seconds: number; kwh: number; cost: number }
export interface Use extends Amount { id: number; startedAt: number; endedAt: number | null; room: string }
export type Command =
  | { on: boolean } | { temp: number } | { mode: Mode } | { fan: Fan }
  | { swing: boolean } | { sleep: boolean } | { quick: boolean }

export interface State {
  now: number
  online: boolean
  lastReadAt: number | null
  on: boolean | null
  mode: Mode | null
  temp: number | null
  fan: Fan | null
  swing: boolean
  sleep: boolean
  quick: boolean
  pending: boolean
  roomTemp: number | null
  faults: string[]
  room: string
  rooms: string[]
  use: Use | null
  lastUse: Use | null
  timer: { offAt: number; minutes: number | null } | null
  notice: { text: string; retry: Command | null } | null
  settings: {
    price: number
    priceFrom: string
    nextPrice: { price: number; from: string } | null
    limit: number
    watts: number
    forecast: number | null
  }
}

export interface History {
  period: Period
  start: string
  end: string
  current: boolean
  hasPrevious: boolean
  previous: string
  next: string | null
  total: Amount
  estimated: boolean
  bars: (Amount & { key: number | string; known: boolean })[]
  compare:
    | { reason: 'no_data' | 'not_used' }
    | { cost: number | null; kwh: number | null; seconds: number | null; partial: boolean }
  costPerHour: number | null
  secondsPerUseDay: number | null
  forecast: number | null
  limit: number
  uses: Use[]
}

export class ApiError extends Error {
  /** 0 means the server could not be reached. */
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

export async function api<T = State>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(40_000), // a command waits for the ConnectLife cloud
    })
  } catch {
    throw new ApiError(0, 'Sem conexão com o servidor')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) throw new ApiError(response.status || 500, data?.error ?? 'Algo deu errado.')
  return data as T
}
