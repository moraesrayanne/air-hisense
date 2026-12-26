import { useCallback, useState, type CSSProperties } from 'react'
import { api } from './api'
import { Control } from './Control'
import { HistoryView } from './History'
import { Icon, type IconName } from './icons'
import { Login } from './Login'
import { Settings } from './Settings'
import { tone, TONE_OFF, TONE_OFFLINE } from './tone'
import { useAir } from './useAir'

type Tab = 'control' | 'history' | 'settings'
const TABS: { id: Tab; label: string; icon: IconName }[] = [
  { id: 'control', label: 'Controle', icon: 'power' },
  { id: 'history', label: 'Histórico', icon: 'bars' },
  { id: 'settings', label: 'Ajustes', icon: 'sliders' },
]

export function App() {
  const [signedIn, setSignedIn] = useState(true) // the first answer from the server tells if it is not
  const [tab, setTab] = useState<Tab>('control')
  const signedOut = useCallback(() => setSignedIn(false), [])
  const air = useAir(signedIn, signedOut)
  const { state } = air

  async function signOut() {
    await api('POST', 'logout').catch(() => null)
    air.forget()
    setTab('control')
    setSignedIn(false)
  }

  if (!signedIn) return <Login onEnter={() => setSignedIn(true)} />

  const offline = air.unreachable || state?.online === false
  const light = offline || !state ? TONE_OFFLINE : state.on ? tone(state.temp ?? 23) : TONE_OFF
  const index = TABS.findIndex((item) => item.id === tab)

  return (
    <div className="app" style={{ '--tone': light } as CSSProperties}>
      <Control air={air} offline={offline} hidden={tab !== 'control'} />
      {tab === 'history' && <HistoryView onSignedOut={signedOut} />}
      {tab === 'settings' && state && <Settings air={air} state={state} onSignOut={signOut} />}
      <nav className="tabs" aria-label="Telas">
        <span className="tabs-mark" aria-hidden="true" style={{ transform: `translateX(${index * 100}%)` }} />
        {TABS.map((item) => (
          <button key={item.id} aria-current={item.id === tab ? 'page' : undefined} onClick={() => setTab(item.id)}>
            <Icon name={item.icon} size={19} width={1.8} />{item.label}
          </button>
        ))}
      </nav>
    </div>
  )
}
