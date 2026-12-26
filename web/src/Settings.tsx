import { useState } from 'react'
import type { State } from './api'
import { dayOf, money, number, shortDay } from './format'
import type { Air } from './useAir'

const LIMIT_MIN = 50
const LIMIT_MAX = 600
const parsePrice = (text: string) => Number(text.replace(',', '.'))

export function Settings({ air, state, onSignOut }: { air: Air; state: State; onSignOut: () => void }) {
  const { settings } = state
  const today = dayOf(state.now)
  const [price, setPrice] = useState(number(settings.price, 2))
  const [from, setFrom] = useState(today)
  const [limit, setLimit] = useState(settings.limit)
  const [status, setStatus] = useState<'' | 'saving' | 'saved' | 'failed'>('')

  const value = parsePrice(price)
  const validPrice = value >= 0.01 && value <= 20
  const newPrice = value !== settings.price || from !== today
  const newLimit = limit !== settings.limit
  const canSave = validPrice && !!from && (newPrice || newLimit) && status !== 'saving'

  async function save() {
    setStatus('saving')
    const body = { ...(newPrice && { price: value, priceFrom: from }), ...(newLimit && { limit }) }
    const saved = await air.change('POST', 'settings', body, {})
    if (saved) {
      setFrom(today)
      if (from > today) setPrice(number(settings.price, 2))
    } else {
      air.dismiss()
    }
    setStatus(saved ? 'saved' : 'failed')
  }
  const edit = <T,>(set: (value: T) => void) => (next: T) => { set(next); setStatus('') }

  return (
    <main className="page">
      <div className="settings-head">
        <h1>Ajustes</h1>
        <button className="link" disabled={!canSave} onClick={() => void save()}>
          {status === 'saving' ? 'Salvando…' : status === 'saved' && !canSave ? 'Salvo' : 'Salvar'}
        </button>
      </div>
      {status === 'failed' && <p className="form-error" role="alert">Não deu para salvar. Tente de novo.</p>}

      <h2>Tarifa de energia</h2>
      <div className="card">
        <div className="line">
          <label htmlFor="price">Preço do kWh</label>
          <span className="price">R$<input
            id="price" inputMode="decimal" value={price} aria-invalid={!validPrice} style={{ width: `${Math.max(3, price.length) + 0.2}ch` }}
            onChange={(event) => edit(setPrice)(event.target.value.replace(/[^0-9.,]/g, ''))}
          /></span>
        </div>
        <div className="line">
          <label htmlFor="from">Vale a partir de</label>
          <input id="from" type="date" value={from} onChange={(event) => edit(setFrom)(event.target.value)} />
        </div>
        <div className="line"><span>Custo por hora ligado</span><span className="muted">{validPrice ? money(value * settings.watts / 1000) : '–'}</span></div>
      </div>
      <p className="hint">
        {settings.nextPrice
          ? `A partir de ${shortDay(settings.nextPrice.from)}, o kWh passa para ${money(settings.nextPrice.price)}.`
          : 'Os dias anteriores mantêm o preço antigo.'}
      </p>

      <h2>Limite mensal</h2>
      <div className="card card-limit">
        <div className="limit">{money(limit, 0)}</div>
        <div className="slider slider-limit" style={{ '--share': Math.max(0, Math.min(1, (limit - LIMIT_MIN) / (LIMIT_MAX - LIMIT_MIN))) } as React.CSSProperties}>
          <input type="range" min={LIMIT_MIN} max={LIMIT_MAX} step={10} value={limit} aria-label="Limite mensal em reais"
            aria-valuetext={money(limit, 0)} onChange={(event) => edit(setLimit)(Number(event.target.value))} />
          <i className="track" /><i className="fill" /><i className="thumb" />
        </div>
        <p className="hint">{forecastText(settings.forecast, limit)}</p>
      </div>

      <button className="danger sign-out" onClick={onSignOut}>Sair do app</button>
    </main>
  )
}

function forecastText(forecast: number | null, limit: number) {
  if (forecast === null) return 'A previsão do mês aparece depois de 3 dias de dados.'
  if (forecast <= limit) return `A previsão, ${money(forecast)}, cabe no limite.`
  return `A previsão, ${money(forecast)}, passa ${money(forecast - limit)} do limite.`
}
