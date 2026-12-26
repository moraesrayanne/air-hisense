import { useState, type CSSProperties, type FormEvent } from 'react'
import { api, ApiError } from './api'
import { Icon } from './icons'
import { Scene } from './Scene'
import { tone } from './tone'

export function Login({ onEnter }: { onEnter: () => void }) {
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function enter(event: FormEvent) {
    event.preventDefault()
    if (!password) return setError('Digite a senha para entrar.')
    setBusy(true)
    try {
      await api('POST', 'login', { password })
      onEnter()
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : 'Algo deu errado.')
      setBusy(false)
    }
  }

  return (
    <main className="app login" style={{ '--tone': tone(23) } as CSSProperties}>
      <div className="stage">
        <Scene on={false} wind={0} label="Quarto em penumbra com um gato preto dormindo" />
        <h1>Entrar</h1>
      </div>
      <form onSubmit={enter}>
        {/* Password managers save the password under this name */}
        <input className="visually-hidden" name="username" autoComplete="username" value="ar" readOnly tabIndex={-1} aria-hidden="true" />
        <label htmlFor="password">Senha do app</label>
        <div className={`password${error ? ' password-error' : ''}`}>
          <input
            id="password" name="password" type={visible ? 'text' : 'password'} autoComplete="current-password"
            value={password} aria-describedby="login-error" aria-invalid={!!error}
            onChange={(event) => { setPassword(event.target.value); setError('') }}
          />
          <button type="button" aria-label={visible ? 'Esconder senha' : 'Mostrar senha'} onClick={() => setVisible(!visible)}>
            <Icon name={visible ? 'eyeOff' : 'eye'} />
          </button>
        </div>
        <div id="login-error" className="form-error" role="alert">{error}</div>
        <button className="primary" disabled={busy}>{busy ? 'Entrando…' : 'Entrar'}</button>
        <p>Você continua conectado por 180 dias.</p>
      </form>
    </main>
  )
}
