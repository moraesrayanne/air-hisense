import type { Measure } from './api'

export const TZ = 'America/Sao_Paulo'
export const WEEKDAYS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']
export const MONTHS = [
  'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
  'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
]

export const number = (value: number, digits: number) =>
  value.toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits })

export const money = (value: number, digits = 2) => `R$ ${number(value, digits)}`

/** 5400 → "1 h 30"; long totals drop the minutes. */
export function duration(seconds: number) {
  const total = Math.round(seconds / 60)
  const hours = Math.floor(total / 60)
  const minutes = total % 60
  if (!hours) return `${minutes} min`
  return `${number(hours, 0)} h${minutes && hours < 100 ? ` ${String(minutes).padStart(2, '0')}` : ''}`
}

export const measure: Record<Measure, (value: number) => string> = {
  cost: (value) => money(value),
  kwh: (value) => `${number(value, value < 10 ? 2 : 1)} kWh`,
  seconds: duration,
}

const clockParts = new Intl.DateTimeFormat('pt-BR', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const isoDay = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })

/** "8h24", "13h" */
export function clock(ts: number) {
  const [hour, minute] = clockParts.format(ts * 1000).split(':')
  return `${Number(hour)}h${minute === '00' ? '' : minute}`
}

/** "13:05", for time inputs */
export const clockValue = (ts: number) => clockParts.format(ts * 1000)

/** Local day of a moment, as YYYY-MM-DD */
export const dayOf = (ts: number) => isoDay.format(ts * 1000)

// Days travel as YYYY-MM-DD and are handled in UTC, so the phone's time zone never moves them.
export const parseDay = (iso: string) => new Date(`${iso}T00:00:00Z`)
export const addDays = (iso: string, days: number) =>
  new Date(parseDay(iso).getTime() + days * 86_400_000).toISOString().slice(0, 10)
export const shortMonth = (date: Date) => MONTHS[date.getUTCMonth()].slice(0, 3).toLowerCase()
export const shortDay = (iso: string) => {
  const date = parseDay(iso)
  return `${date.getUTCDate()} ${shortMonth(date)}`
}
export const weekDay = (iso: string) => `${WEEKDAYS[parseDay(iso).getUTCDay()]}, ${shortDay(iso)}`
