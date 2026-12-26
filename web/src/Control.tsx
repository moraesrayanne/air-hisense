import { useEffect, useRef, useState, type PointerEvent } from 'react'
import type { Command, Fan, Mode, State } from './api'
import { faultOf } from './faults'
import { clock, clockValue, dayOf, duration, money } from './format'
import { Icon, type IconName } from './icons'
import { Scene } from './Scene'
import { Sheet } from './Sheet'
import type { Air } from './useAir'

const MODES: { id: Mode; label: string }[] = [
  { id: 'cool', label: 'Frio' }, { id: 'fan', label: 'Ventilar' }, { id: 'dry', label: 'Secar' }, { id: 'auto', label: 'Auto' },
]
const FANS: { id: Fan; label: string; icon: IconName; wind: number; sway: string }[] = [
  { id: 'auto', label: 'Auto', icon: 'auto', wind: 0.55, sway: '2.4s' },
  { id: 'low', label: 'Baixa', icon: 'low', wind: 0.3, sway: '3.4s' },
  { id: 'mid', label: 'Média', icon: 'mid', wind: 0.7, sway: '2s' },
  { id: 'high', label: 'Alta', icon: 'high', wind: 1.4, sway: '.9s' },
]
const EXTRAS: { id: 'swing' | 'sleep' | 'quick'; label: string; icon: IconName }[] = [
  { id: 'swing', label: 'Oscilar', icon: 'swing' },
  { id: 'sleep', label: 'Dormir', icon: 'sleep' },
  { id: 'quick', label: 'Resfriamento rápido', icon: 'quick' },
]
const TIMES = [{ minutes: 30, label: '30 min' }, ...[1, 2, 4, 8].map((h) => ({ minutes: h * 60, label: `${h} h` }))]
const TEMPS = Array.from({ length: 17 }, (_, i) => 16 + i)
type Panel = '' | 'more' | 'room' | 'timer' | 'fault'

interface Props { air: Air; offline: boolean; hidden: boolean }

export function Control({ air, offline, hidden }: Props) {
  const { state } = air
  const [panel, setPanel] = useState<Panel>('')
  const now = useNow()
  const close = () => setPanel('')

  const on = state?.on ?? false
  const temp = state?.temp ?? 23
  const wind = FANS.find((item) => item.id === state?.fan) ?? FANS[0]
  const active = on && !offline
  const fault = faultOf(state?.faults ?? [])
  const disabled = offline || !state
  const fixedTemp = state?.mode === 'fan' // there is no temperature to reach when it only blows

  function send(command: Command, patch?: Partial<State>) {
    void air.command(command, patch)
  }
  function power() {
    send({ on: !on }, { on: !on })
  }

  return (
    <main className={`control led-${offline ? 'offline' : fault ? 'fault' : on ? 'on' : 'off'}`} hidden={hidden}
      style={{ '--sway': wind.sway } as React.CSSProperties}>
      <div className="stage">
        <Scene on={active} wind={wind.wind} label={`Quarto em penumbra, ar-condicionado ${active ? 'ligado' : 'desligado'}`} />
        <Readout state={state} offline={offline} now={now} temp={temp} disabled={disabled || fixedTemp} onTemp={air.setTemp} />
        {state && (
          <button className="room" onClick={() => setPanel('room')} aria-label={`Ar em ${state.room}. Trocar cômodo`}>
            {state.room}<Icon name="down" size={16} width={1.8} />
          </button>
        )}
        <Notice air={air} offline={offline} fault={fault !== null} onFault={() => setPanel('fault')} />
      </div>

      <fieldset className="controls" disabled={disabled}>
        <TempSlider temp={temp} disabled={disabled || fixedTemp} onTemp={air.setTemp} />
        <div className="choices" role="group" aria-label="Modo">
          {MODES.map((item) => (
            <button key={item.id} aria-pressed={state?.mode === item.id} onClick={() => send({ mode: item.id })}>
              <Icon name={item.id} size={24} />{item.label}
            </button>
          ))}
        </div>
        <div className="bottom">
          <div className="rows">
            <button onClick={() => setPanel('more')}>
              <span><b>Vento e funções</b><small>{state ? summary(state, wind.label) : '–'}</small></span>
              <Icon name="right" size={20} />
            </button>
            <button onClick={() => setPanel('timer')} disabled={!on}>
              <span>
                <b>Desligamento automático</b>
                <small className={state?.timer && on ? 'accent' : ''}>
                  {state?.timer && on ? `Daqui a ${left(state.timer.offAt, now)}, às ${clock(state.timer.offAt)}` : 'Sem horário'}
                </small>
              </span>
              <Icon name="right" size={20} />
            </button>
          </div>
          <button className={`power${on ? ' power-on' : ''}`} onClick={power} aria-label={on ? 'Desligar' : 'Ligar'}>
            <Icon name="power" size={24} width={1.8} />
          </button>
        </div>
      </fieldset>

      {state && (
        <>
          <Sheet open={panel === 'more'} title="Vento e funções" onClose={close}>
            <div className="choices" role="group" aria-label="Ventilação">
              {FANS.map((item) => (
                <button key={item.id} aria-pressed={state.fan === item.id} onClick={() => send({ fan: item.id }, { fan: item.id, quick: false })}>
                  <Icon name={item.icon} width={2} />{item.label}
                </button>
              ))}
            </div>
            <div className="switches">
              {EXTRAS.map((item) => (
                <button key={item.id} role="switch" aria-checked={state[item.id]} disabled={item.id === 'quick' && !on}
                  onClick={() => toggleExtra(state, item.id, send)}>
                  <Icon name={item.icon} size={20} /><span>{item.label}</span><i className="switch" />
                </button>
              ))}
            </div>
          </Sheet>
          <RoomSheet air={air} state={state} open={panel === 'room'} onClose={close} />
          <TimerSheet air={air} state={state} now={now} open={panel === 'timer'} onClose={close} />
          <Sheet open={panel === 'fault'} title={fault?.title ?? 'Falha do ar'} onClose={close} done={false}>
            <div className="fault">
              <Icon name="warning" size={30} width={1.5} />
              <h2>{fault?.title ?? 'A falha já passou'}</h2>
              <p>{fault?.text ?? 'O ar não informa mais nenhum problema.'}</p>
              {on && <button className="primary" onClick={() => { power(); close() }}>Desligar o ar</button>}
              <button className="plain" onClick={close}>Fechar</button>
            </div>
          </Sheet>
        </>
      )}
    </main>
  )
}

function toggleExtra(state: State, id: 'swing' | 'sleep' | 'quick', send: (command: Command, patch?: Partial<State>) => void) {
  const value = !state[id]
  if (id === 'quick') send({ quick: value }, value ? { quick: true, temp: 16, fan: 'high' } : { quick: false })
  else send({ [id]: value } as Command)
}

function summary(state: State, fan: string) {
  const extras = EXTRAS.filter((item) => state[item.id])
  if (!extras.length) return fan
  return `${fan}, ${extras.length === 1 ? extras[0].label.toLowerCase() : `${extras.length} funções`}`
}

const left = (offAt: number, now: number) => duration(Math.max(60, offAt - now))

function useNow() {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now() / 1000), 5000)
    return () => window.clearInterval(id)
  }, [])
  return now
}

// -- readout --------------------------------------------------------------------

function statusLines(state: State | null, offline: boolean, now: number): [string, string] {
  if (!state) return [offline ? 'Sem conexão' : 'Carregando…', '\u00a0']
  if (offline || state.on === null) return ['Sem conexão', state.lastReadAt ? `Última leitura às ${clock(state.lastReadAt)}` : '\u00a0']
  if (state.on) {
    if (!state.use) return ['Ligando…', '\u00a0']
    return [`Ligado há ${duration(Math.max(0, now - state.use.startedAt))}`, `${money(state.use.cost)} até agora`]
  }
  if (state.use) return ['Desligando…', `${money(state.use.cost)} neste uso`]
  return ['Desligado', state.lastUse ? `Último uso: ${money(state.lastUse.cost)}` : '\u00a0']
}

interface ReadoutProps {
  state: State | null; offline: boolean; now: number; temp: number; disabled: boolean; onTemp: (temp: number) => void
}

function Readout({ state, offline, now, temp, disabled, onTemp }: ReadoutProps) {
  const drag = useRef<{ y: number; temp: number } | null>(null)
  const [status, spent] = statusLines(state, offline, now)

  function move(event: PointerEvent) {
    if (!drag.current) return
    const next = clamp(drag.current.temp + Math.round((drag.current.y - event.clientY) / 16))
    if (next !== temp) onTemp(next)
  }

  return (
    <div
      className="readout"
      onPointerDown={(event) => {
        if (disabled) return
        drag.current = { y: event.clientY, temp }
        event.currentTarget.setPointerCapture(event.pointerId)
      }}
      onPointerMove={move}
      onPointerUp={() => { drag.current = null }}
      onPointerCancel={() => { drag.current = null }}
    >
      <h1>{status}</h1>
      <p>{spent}</p>
      <div className="temp" role="img" aria-label={`${temp} graus`}>
        <div className="temp-window">
          <div className="temp-roll" style={{ transform: `translateY(${-(temp - 16)}em)` }}>
            {TEMPS.map((value) => <div key={value}>{value}</div>)}
          </div>
        </div>
        <span>°</span>
      </div>
      {state?.roomTemp != null && <p className="room-temp">Cômodo em {Math.round(state.roomTemp)}°</p>}
    </div>
  )
}

const clamp = (temp: number) => Math.max(16, Math.min(32, temp))

function TempSlider({ temp, disabled, onTemp }: { temp: number; disabled: boolean; onTemp: (temp: number) => void }) {
  const share = (temp - 16) / 16
  const step = (by: number) => clamp(temp + by) !== temp && onTemp(clamp(temp + by))
  return (
    <div className={`slider-row${disabled ? ' dim' : ''}`}>
      <button onClick={() => step(-1)} disabled={disabled} aria-label="Diminuir temperatura"><Icon name="minus" /></button>
      <div className="slider" style={{ '--share': share } as React.CSSProperties}>
        <input
          type="range" min={16} max={32} step={1} value={temp} disabled={disabled} aria-label="Temperatura"
          aria-valuetext={`${temp} graus`} onChange={(event) => onTemp(Number(event.target.value))}
        />
        <i className="track" /><i className="fill" /><i className="thumb" />
      </div>
      <button onClick={() => step(1)} disabled={disabled} aria-label="Aumentar temperatura"><Icon name="plus" /></button>
    </div>
  )
}

// -- notices ----------------------------------------------------------------------

interface NoticeProps { air: Air; offline: boolean; fault: boolean; onFault: () => void }

function Notice({ air, offline, fault, onFault }: NoticeProps) {
  const { state, unreachable, failure } = air
  let notice: { icon: IconName; tone: string; text: string; action: string; run: () => void } | null = null
  if (unreachable) {
    notice = { icon: 'offline', tone: 'calm', text: 'Sem conexão com o servidor', action: 'Tentar agora', run: () => void air.load() }
  } else if (offline && state) {
    notice = { icon: 'offline', tone: 'calm', text: 'Sem conexão com o ar', action: 'Tentar agora', run: () => void air.load('POST', 'refresh') }
  } else if (failure) {
    notice = {
      icon: 'warning', tone: 'alert', text: failure.text, action: failure.retry ? 'Tentar de novo' : 'Entendi',
      run: failure.retry ?? air.dismiss,
    }
  } else if (state?.notice) {
    const { text, retry } = state.notice
    notice = {
      icon: 'warning', tone: 'alert', text, action: retry ? 'Tentar de novo' : 'Entendi',
      run: () => void (retry ? air.command(retry) : air.change('DELETE', 'notice', undefined, { notice: null })),
    }
  } else if (fault) {
    notice = { icon: 'warning', tone: 'alert', text: 'O ar informou uma falha', action: 'Ver', run: onFault }
  }
  return (
    <div className={`notice${notice ? ' open' : ''}`} role="status">
      {notice && (
        <>
          <span className={notice.tone}><Icon name={notice.icon} size={20} width={1.8} /></span>
          <span className="notice-text">{notice.text}</span>
          <button className="link" onClick={notice.run}>{notice.action}</button>
        </>
      )}
    </div>
  )
}

// -- sheets -------------------------------------------------------------------------

interface SheetProps { air: Air; state: State; open: boolean; onClose: () => void }

function RoomSheet({ air, state, open, onClose }: SheetProps) {
  return (
    <Sheet open={open} title="Onde o ar está" onClose={onClose}>
      <div className="options" role="group" aria-label="Cômodo">
        {state.rooms.map((room) => (
          <button key={room} aria-pressed={state.room === room} onClick={() => void air.change('POST', 'room', { room }, { room })}>
            <span>{room}</span><Icon name="check" width={2} />
          </button>
        ))}
      </div>
      <p className="hint">
        {state.use ? `Vale para todo o uso atual, desde ${clock(state.use.startedAt)}.` : 'Vale para o próximo uso.'}
      </p>
    </Sheet>
  )
}

function TimerSheet({ air, state, now, open, onClose }: SheetProps & { now: number }) {
  const { timer, settings } = state
  const wait = useRef<number | undefined>(undefined)
  const [typed, setTyped] = useState<string | null>(null)

  function program(minutes: number) {
    window.clearTimeout(wait.current)
    setTyped(null)
    const offAt = Math.round(Date.now() / 1000) + minutes * 60
    void air.change('POST', 'timer', { minutes }, { timer: { offAt, minutes } })
  }
  function choose(time: string) {
    setTyped(time)
    window.clearTimeout(wait.current)
    if (!time) return
    // The wheel on the phone reports every value it passes by
    wait.current = window.setTimeout(() => {
      void air.change('POST', 'timer', { time }, {}).then(() => setTyped(null))
    }, 900)
  }

  const cost = timer ? (Math.max(0, timer.offAt - now) / 3600) * (settings.watts / 1000) * settings.price : 0
  const tomorrow = timer !== null && dayOf(timer.offAt) !== dayOf(now)
  return (
    <Sheet open={open} title="Desligamento automático" onClose={onClose}>
      <div role="status">
        <div className={`big${timer ? '' : ' big-empty'}`}>{timer ? clock(timer.offAt) : 'Sem horário'}</div>
        <p className="big-note">
          {timer
            ? `${tomorrow ? 'Amanhã, em' : 'Daqui a'} ${left(timer.offAt, now)} · cerca de ${money(cost)}`
            : 'Escolha um tempo ou um horário'}
        </p>
      </div>
      <div className="times" role="group" aria-label="Desligar daqui a">
        {TIMES.map((item) => (
          <button key={item.minutes} aria-pressed={timer?.minutes === item.minutes} onClick={() => program(item.minutes)}>{item.label}</button>
        ))}
      </div>
      <div className="line">
        <label htmlFor="off-at">Escolher horário</label>
        <input id="off-at" type="time" value={typed ?? (timer ? clockValue(timer.offAt) : '')} onChange={(event) => choose(event.target.value)} />
      </div>
      <div className="sheet-end">
        {timer
          ? <button className="danger" onClick={() => void air.change('DELETE', 'timer', undefined, { timer: null })}>Cancelar desligamento</button>
          : <span>Funciona mesmo com o app fechado.</span>}
      </div>
    </Sheet>
  )
}
