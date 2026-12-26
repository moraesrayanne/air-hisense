import { useEffect, useId, useRef, type ReactNode } from 'react'

interface Props { open: boolean; title: string; onClose: () => void; done?: boolean; children: ReactNode }

/** Panel that slides up from the bottom. */
export function Sheet({ open, title, onClose, done = true, children }: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const close = useRef(onClose)
  close.current = onClose
  const id = useId()

  useEffect(() => {
    if (!open) return
    const before = document.activeElement as HTMLElement | null
    panel.current?.focus({ preventScroll: true })
    const key = (event: KeyboardEvent) => event.key === 'Escape' && close.current()
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('keydown', key)
      before?.focus({ preventScroll: true })
    }
  }, [open])

  return (
    <>
      <div className={`scrim${open ? ' open' : ''}`} onClick={onClose} aria-hidden="true" />
      <div
        ref={panel} className={`sheet${open ? ' open' : ''}`} role="dialog" aria-modal="true"
        aria-labelledby={id} tabIndex={-1} inert={!open}
      >
        {done ? (
          <header><h2 id={id}>{title}</h2><button className="link" onClick={onClose}>Pronto</button></header>
        ) : null}
        {done ? children : <div aria-labelledby={id}><span id={id} className="visually-hidden">{title}</span>{children}</div>}
      </div>
    </>
  )
}
