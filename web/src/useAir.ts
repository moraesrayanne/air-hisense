import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, type Command, type State } from './api'

export interface Failure { text: string; retry: (() => void) | null }

/** Talks to the server: keeps the state fresh and shows each change before it is confirmed. */
export function useAir(signedIn: boolean, onSignedOut: () => void) {
  const [state, setState] = useState<State | null>(null)
  const [local, setLocal] = useState<Partial<State>>({})
  const [unreachable, setUnreachable] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)
  const working = useRef(0) // requests on the way plus choices not sent yet
  const tempTimer = useRef<number | undefined>(undefined)

  const failed = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) onSignedOut()
    else if (error instanceof ApiError && error.status === 0) setUnreachable(true)
  }, [onSignedOut])

  const load = useCallback(async (method = 'GET', path = 'state') => {
    try {
      const next = await api(method, path)
      setUnreachable(false)
      if (!working.current) setState(next)
    } catch (error) {
      failed(error)
    }
  }, [failed])

  const pending = state?.pending ?? false
  useEffect(() => {
    if (!signedIn) return
    void load()
    const id = window.setInterval(() => document.hidden || void load(), pending ? 3000 : 10_000)
    const visible = () => document.hidden || void load()
    document.addEventListener('visibilitychange', visible)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [signedIn, load, pending])

  const change = useCallback(async (method: string, path: string, body: unknown, patch: Partial<State>) => {
    working.current++
    setLocal((now) => ({ ...now, ...patch }))
    setFailure(null)
    try {
      setState(await api(method, path, body))
      setUnreachable(false)
      return true
    } catch (error) {
      failed(error)
      const text = error instanceof ApiError ? error.message : 'Algo deu errado.'
      setFailure({ text, retry: () => void change(method, path, body, patch) })
      return false
    } finally {
      working.current--
      if (!working.current) setLocal({})
    }
  }, [failed])

  const command = useCallback((body: Command, patch: Partial<State> = body as Partial<State>) => {
    return change('POST', 'command', body, patch)
  }, [change])

  /** Waits for the finger to stop before sending. */
  const setTemp = useCallback((temp: number) => {
    setLocal((now) => ({ ...now, temp }))
    if (tempTimer.current === undefined) working.current++
    window.clearTimeout(tempTimer.current)
    tempTimer.current = window.setTimeout(() => {
      tempTimer.current = undefined
      void command({ temp }, { temp, quick: false })
      working.current--
    }, 700)
  }, [command])

  return {
    state: state && { ...state, ...local },
    unreachable, failure, change, command, setTemp, load,
    dismiss: () => setFailure(null),
    forget: () => setState(null),
  }
}
export type Air = ReturnType<typeof useAir>
