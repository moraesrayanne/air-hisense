import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, type History, type Measure, type Period, type Use } from './api'
import { addDays, clock, dayOf, duration, measure, money, MONTHS, number, parseDay, shortDay, shortMonth, weekDay, WEEKDAYS } from './format'
import { Icon } from './icons'

const PERIODS: { id: Period; label: string }[] = [
  { id: 'day', label: 'Dia' }, { id: 'week', label: 'Semana' }, { id: 'month', label: 'Mês' }, { id: 'year', label: 'Ano' },
]
const MEASURES: { id: Measure; label: string }[] = [{ id: 'cost', label: 'R$' }, { id: 'kwh', label: 'kWh' }, { id: 'seconds', label: 'Tempo' }]
const TITLES: Record<Measure, [string, string]> = {
  cost: ['Custo estimado', 'Custo'], kwh: ['Consumo estimado', 'Consumo'], seconds: ['Tempo ligado', 'Tempo ligado'],
}
const today = () => dayOf(Date.now() / 1000)

export function HistoryView({ onSignedOut }: { onSignedOut: () => void }) {
  const [period, setPeriod] = useState<Period>('month')
  const [day, setDay] = useState<string | null>(null) // null follows the current period
  const [unit, setUnit] = useState<Measure>('cost')
  const [picked, setPicked] = useState<number | null>(null)
  const [data, setData] = useState<History | null>(null)
  const [error, setError] = useState('')
  const asked = useRef(0)

  const load = useCallback(async () => {
    const mine = ++asked.current
    try {
      const next = await api<History>('GET', `history?period=${period}${day ? `&date=${day}` : ''}`)
      if (mine !== asked.current) return
      setData(next)
      setError('')
    } catch (problem) {
      if (mine !== asked.current) return
      if (problem instanceof ApiError && problem.status === 401) onSignedOut()
      else setError(problem instanceof ApiError ? problem.message : 'Algo deu errado.')
    }
  }, [period, day, onSignedOut])

  useEffect(() => {
    void load()
    const id = window.setInterval(() => document.hidden || void load(), 60_000)
    return () => window.clearInterval(id)
  }, [load])

  function go(nextPeriod: Period, nextDay: string | null) {
    setPeriod(nextPeriod)
    setDay(nextDay)
    setPicked(null)
  }

  return (
    <main className="page">
      <div className="periods" role="group" aria-label="Período">
        {PERIODS.map((item) => (
          <button key={item.id} aria-pressed={item.id === period} onClick={() => go(item.id, null)}>{item.label}</button>
        ))}
      </div>
      {error && <div className="page-error" role="alert"><span>{error}</span><button className="link" onClick={() => void load()}>Tentar de novo</button></div>}
      {data && data.period === period && (
        <PeriodView data={data} unit={unit} picked={picked} onPick={setPicked} onUnit={setUnit} onGo={go} />
      )}
    </main>
  )
}

interface ViewProps {
  data: History; unit: Measure; picked: number | null
  onPick: (index: number) => void; onUnit: (unit: Measure) => void; onGo: (period: Period, day: string | null) => void
}

function PeriodView({ data, unit, picked, onPick, onUnit, onGo }: ViewProps) {
  const { bars, period, total } = data
  const top = Math.max(...bars.map((bar) => bar[unit]), 0.0001)
  const lastKnown = bars.findLastIndex((bar) => bar.known)
  const lastUsed = bars.findLastIndex((bar) => bar.known && bar.seconds > 0)
  const selected = picked ?? (lastUsed >= 0 ? lastUsed : lastKnown)
  const bar = selected >= 0 ? bars[selected] : null
  const show = measure[unit]
  const gap = bars.length > 20 ? 1.5 : bars.length > 10 ? 4 : 9
  const crosses = data.uses.some((use) => use.endedAt !== null && dayOf(use.startedAt) !== dayOf(use.endedAt - 1))

  return (
    <>
      <div className="period-nav">
        <h1>{title(data)}</h1>
        {!data.current && <button className="link" onClick={() => onGo(period, null)}>{period === 'day' ? 'Hoje' : 'Atual'}</button>}
        <button aria-label="Período anterior" disabled={!data.hasPrevious} onClick={() => onGo(period, data.previous)}><Icon name="back" size={20} width={1.7} /></button>
        <button aria-label="Próximo período" disabled={!data.next} onClick={() => onGo(period, data.next)}><Icon name="forward" size={20} width={1.7} /></button>
      </div>

      <p className="muted total-label">{TITLES[unit][data.estimated || !total.seconds ? 0 : 1]}</p>
      <div className="total">{show(total[unit])}</div>
      <p className="muted compare">{comparison(data, unit)}</p>

      <div className="chart" role="group" aria-label="Gráfico do período">
        {bars.map((item, index) => (
          <button
            key={item.key} disabled={!item.known} aria-pressed={index === selected} onClick={() => onPick(index)}
            aria-label={`${barName(data, index)}: ${item.known ? show(item[unit]) : 'sem dados'}`} style={{ padding: `0 ${gap}px` }}
          >
            <span className={item.known ? '' : 'unknown'}
              style={{ height: item[unit] > 0 ? `max(4px, ${(item[unit] / top) * 100}%)` : 3 }} />
          </button>
        ))}
      </div>
      <div className="axis" aria-hidden="true">
        {bars.map((item, index) => <span key={item.key}>{barLabel(data, index)}</span>)}
      </div>

      <div className="picked">
        {bar && (
          <div>
            <b>{barName(data, selected)}</b>
            <p className="muted">{bar.seconds ? [measure.cost(bar.cost), measure.kwh(bar.kwh), duration(bar.seconds)].join(' · ') : 'Não ligou'}</p>
          </div>
        )}
        {bar && period !== 'day' && bar.seconds > 0 && (
          <button className="link" onClick={() => onGo(period === 'year' ? 'month' : 'day', String(bar.key))}>
            {period === 'year' ? 'Abrir mês' : 'Abrir dia'}<Icon name="right" size={18} width={1.8} />
          </button>
        )}
      </div>

      <div className="units" role="group" aria-label="Medida">
        {MEASURES.map((item) => <button key={item.id} aria-pressed={item.id === unit} onClick={() => onUnit(item.id)}>{item.label}</button>)}
      </div>

      <div className="averages">
        <div><b>{data.costPerHour === null ? '–' : money(data.costPerHour)}</b><p className="muted">por hora ligado</p></div>
        {period === 'day'
          ? <div><b>{data.uses.length} {data.uses.length === 1 ? 'vez' : 'vezes'}</b><p className="muted">que ligou no dia</p></div>
          : <div><b>{data.secondsPerUseDay === null ? '–' : duration(data.secondsPerUseDay)}</b><p className="muted">por dia de uso</p></div>}
      </div>

      {period === 'month' && data.current && <Forecast data={data} />}

      <section className="uses">
        <h2>{period === 'day' ? 'Usos do dia' : 'Últimos usos'}</h2>
        {data.uses.map((use) => (
          <div key={use.id} className="use">
            <div>
              <div>{useTitle(use, period)}</div>
              <p className="muted">{duration(use.seconds)} · {measure.kwh(use.kwh)} · {use.room}</p>
            </div>
            <b>{money(use.cost)}</b>
          </div>
        ))}
        {!data.uses.length && <p className="muted">O ar não ligou neste período.</p>}
        {crosses && <p className="muted">O uso que passa da meia-noite fica no dia em que começou.</p>}
      </section>
    </>
  )
}

function Forecast({ data }: { data: History }) {
  const { forecast, limit, total } = data
  const share = (value: number) => `${Math.min(100, (value / limit) * 100)}%`
  return (
    <section className="forecast">
      <div><span>Previsão de {MONTHS[parseDay(data.start).getUTCMonth()].toLowerCase()}</span><b>{forecast === null ? 'Em breve' : money(forecast)}</b></div>
      <div className="meter"><i style={{ width: share(forecast ?? 0) }} /><i style={{ width: share(total.cost) }} /></div>
      <p className="muted">{forecast === null ? 'Aparece depois de 3 dias de dados. ' : ''}Limite {money(limit, 0)}</p>
    </section>
  )
}

// -- words --------------------------------------------------------------------------

function title({ period, start, end, current }: History) {
  const date = parseDay(start)
  if (period === 'day') return current ? 'Hoje' : start === addDays(today(), -1) ? `Ontem, ${shortDay(start)}` : weekDay(start)
  if (period === 'year') return String(date.getUTCFullYear())
  if (period === 'month') {
    const year = date.getUTCFullYear()
    return MONTHS[date.getUTCMonth()] + (String(year) === today().slice(0, 4) ? '' : ` de ${year}`)
  }
  const sameMonth = start.slice(0, 7) === end.slice(0, 7)
  return `${date.getUTCDate()}${sameMonth ? '' : ` ${shortMonth(date)}`} a ${shortDay(end)}`
}

function barName({ period, bars }: History, index: number) {
  const key = String(bars[index].key)
  if (period === 'day') return `${key}h às ${Number(key) + 1}h`
  return period === 'year' ? MONTHS[parseDay(key).getUTCMonth()] : weekDay(key)
}

function barLabel({ period }: History, index: number) {
  if (period === 'day') return index % 6 ? '' : `${index}h`
  if (period === 'week') return WEEKDAYS[index]
  if (period === 'year') return MONTHS[index][0]
  return index % 7 ? '' : index + 1
}

function previousName({ period, start, current }: History) {
  const date = parseDay(start)
  if (period === 'day') return current ? 'ontem' : 'o dia anterior'
  if (period === 'week') return current ? 'a semana passada' : 'a semana anterior'
  if (period === 'year') return String(date.getUTCFullYear() - 1)
  return MONTHS[(date.getUTCMonth() + 11) % 12].toLowerCase()
}

function comparison(data: History, unit: Measure) {
  const { compare } = data
  const before = previousName(data)
  if ('reason' in compare) {
    return compare.reason === 'no_data' ? `Sem dados d${/^[ao] /.test(before) ? before : `e ${before}`} para comparar` : 'O ar não ligou no período anterior'
  }
  const change = compare[unit]
  if (change === null) return ''
  if (compare.partial && change !== 0 && (data.period === 'month' || data.period === 'year')) {
    const [year, month, day] = today().split('-').map(Number)
    const same = data.period === 'month' ? `${day} de ${before}` : `${day} de ${MONTHS[month - 1].toLowerCase()} de ${year - 1}`
    return `${percent(change)} que até ${same}`
  }
  const until = compare.partial ? ' até agora' : ''
  if (change === 0) return `Igual a ${before}${until}`.replace('a a ', 'à ').replace('a o ', 'ao ')
  return `${percent(change)} que ${before}${until}`
}
const percent = (change: number) => `${number(Math.abs(change), 0)}% a ${change > 0 ? 'mais' : 'menos'}`

function useTitle(use: Use, period: Period) {
  const day = dayOf(use.startedAt)
  const time = use.endedAt === null ? `desde ${clock(use.startedAt)}` : `${clock(use.startedAt)} às ${clock(use.endedAt)}`
  if (period === 'day') return time[0].toUpperCase() + time.slice(1)
  return `${day === today() ? 'Hoje' : weekDay(day)}, ${time}`
}
