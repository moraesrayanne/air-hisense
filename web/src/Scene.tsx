import { useEffect, useRef } from 'react'

// Size of the drawing that must stay visible; the walls and the floor go on beyond it.
const WIDTH = 390
const HEIGHT = 494
const TOP = 12
const LINES = 20

interface Props { on: boolean; wind: number; label: string }

/** The dark room: window, air conditioner, plant and the sleeping cat. */
export function Scene({ on, wind, label }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const goal = useRef({ on: 0, wind })
  goal.current = { on: on ? 1 : 0, wind }

  useEffect(() => {
    const element = canvas.current!
    const context = element.getContext('2d')!
    const still = window.matchMedia('(prefers-reduced-motion: reduce)')
    const now = { ...goal.current }
    let time = 4
    let last = 0
    let frame = 0

    function draw() {
      const { clientWidth: width, clientHeight: height } = element
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      if (element.width !== width * ratio || element.height !== height * ratio) {
        element.width = width * ratio
        element.height = height * ratio
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      context.clearRect(0, 0, width, height)
      if (now.on < 0.02) return
      // Same place and size as the drawing: fitted whole, against the right and the bottom
      const scale = Math.min(width / WIDTH, height / HEIGHT)
      context.translate(width - WIDTH * scale, height - (HEIGHT - TOP) * scale)
      context.scale(scale, scale)
      context.lineCap = 'round'
      context.lineWidth = 0.9
      for (let i = 0; i < LINES; i++) {
        const q = i / (LINES - 1) - 0.5
        let px = 266
        let py = 307 + q * 11
        for (let k = 1; k <= 34; k++) {
          const u = k / 34
          const x = 266 - u * 236
          const y = 307 + q * (11 + u * 58) + u * 26 + Math.sin(u * 5.5 - time * 2.2 + q * 2.4) * u * 13
          const glow = 0.22 + 0.78 * Math.max(0, Math.sin(u * 10 - time * 5 + i * 1.7))
          const alpha = Math.min(1, glow * (1 - u) ** 1.1 * now.on * (0.55 + 0.35 * now.wind))
          context.strokeStyle = `rgba(214,238,240,${alpha})`
          context.beginPath()
          context.moveTo(px, py)
          context.lineTo(x, y)
          context.stroke()
          px = x
          py = y
        }
      }
    }

    function step(at: number) {
      const dt = last ? Math.min(0.05, (at - last) / 1000) : 0.016
      last = at
      if (still.matches) {
        Object.assign(now, goal.current)
      } else {
        const ease = 1 - Math.exp(-dt * 4)
        now.on += (goal.current.on - now.on) * ease
        now.wind += (goal.current.wind - now.wind) * ease
        time += dt * (0.12 + now.on * now.wind)
      }
      draw()
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <div className={`scene${on ? '' : ' scene-off'}`}>
      <svg viewBox={`0 ${-TOP} ${WIDTH} ${HEIGHT}`} preserveAspectRatio="xMaxYMax meet" role="img" aria-label={label}>
        
        <defs>
        <radialGradient id="pg" gradientUnits="userSpaceOnUse" cx="284" cy="200" r="270">
        <stop className="w" offset="0" style={{ stopColor: 'var(--tone)' }} stopOpacity="0.5" />
        <stop className="w" offset="1" style={{ stopColor: 'var(--tone)' }} stopOpacity="0" />
        </radialGradient>
        <linearGradient id="pf" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#0E1315" stopOpacity="0" />
        <stop offset="0.85" stopColor="#0E1315" />
        </linearGradient>
        <linearGradient id="ps" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#0B1518" stopOpacity="0.55" />
        <stop offset="1" stopColor="#FFFFFF" stopOpacity="0.45" />
        </linearGradient>
        <linearGradient id="pc" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="9" y2="0" spreadMethod="reflect">
        <stop offset="0" stopColor="#F2F6F6" stopOpacity="0.62" />
        <stop offset="1" stopColor="#9FB0B3" stopOpacity="0.34" />
        </linearGradient>
        <linearGradient id="pa" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#EDF0EF" />
        <stop offset="0.62" stopColor="#C4CCCC" />
        <stop offset="1" stopColor="#6E7A7D" />
        </linearGradient>
        <linearGradient id="pv" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#3A474A" />
        <stop offset="1" stopColor="#1B2427" />
        </linearGradient>
        </defs>
        <rect x="-600" y="-600" width="1590" height="1140" fill="#141C1F" />
        <rect x="-600" y="-600" width="1590" height="1140" fill="url(#pg)" />
        <rect x="-600" y="402" width="1590" height="138" fill="#0C1113" opacity="0.72" />
        <path d="M-600 402h1590" stroke="#334246" strokeWidth="1" />
        <path className="w" d="M52 530L196 403h132l-92 127z" style={{ fill: 'var(--tone)' }} opacity="0.26" />
        <rect x="216" y="92" width="130" height="226" fill="#0C1214" />
        <rect className="w" x="221" y="97" width="120" height="216" style={{ fill: 'var(--tone)' }} />
        <rect x="221" y="97" width="120" height="216" fill="url(#ps)" />
        <path d="M221 282c30-14 54-4 74-10s30-10 46-6v47H221z" fill="#0E1A1D" opacity="0.5" />
        <path d="M281 97v216M221 169h120M221 241h120" stroke="#0C1214" strokeWidth="3.5" />
        <rect x="208" y="314" width="146" height="6" fill="#1C2629" />
        <path d="M186 76h190" stroke="#4B595C" strokeWidth="2" />
        <g className="b" style={{ transformOrigin: 'top left', animation: 'sway var(--sway) ease-in-out infinite alternate' }}>
        <path d="M192 77h40l-3 318h-40z" fill="url(#pc)" />
        </g>
        <path d="M334 77h36l4 318h-38z" fill="url(#pc)" />
        <path d="M334 392c30 0 34-40 26-66" fill="none" stroke="#4A575A" strokeWidth="13" />
        <path d="M334 392c30 0 34-40 26-66" fill="none" stroke="#2C373A" strokeWidth="13" strokeDasharray="1.5 4" />
        <ellipse cx="302" cy="417" rx="50" ry="5" fill="#000000" opacity="0.5" />
        <rect x="266" y="282" width="72" height="132" rx="7" fill="url(#pa)" />
        <path d="M266 289a7 7 0 0 1 7-7h58a7 7 0 0 1 7 7v3h-72z" fill="#2A3437" />
        <rect x="264" y="300" width="44" height="15" rx="2" fill="#1A2225" />
        <path d="M266 304.5h40M266 307.5h40M266 310.5h40" stroke="#6B787B" strokeWidth="0.9" />
        <circle className="w" cx="324" cy="307" r="2" style={{ fill: 'var(--led)' }} />
        <path d="M276 378h52M276 383h52M276 388h52M276 393h52M276 398h52" stroke="#8D989A" strokeWidth="1" />
        <g transform="translate(54 372) scale(.6) translate(-54 -372)">
        <path className="b" d="M50 372C30 320 8 300 2 236c26 26 46 78 50 136z" fill="#27433F" style={{ transformOrigin: 'bottom right', animation: 'leaf var(--sway) ease-in-out 0s infinite alternate' }} />
        <path className="b" d="M52 372c-14-60-10-120 8-176 14 56 10 124-4 176z" fill="#37594F" style={{ transformOrigin: 'bottom', animation: 'leaf var(--sway) ease-in-out -0.6s infinite alternate' }} />
        <path className="b" d="M55 372c4-52 26-90 60-112-4 46-28 84-56 112z" fill="#2C4B45" style={{ transformOrigin: 'bottom left', animation: 'leaf var(--sway) ease-in-out -1.1s infinite alternate' }} />
        <path className="b" d="M52 372C44 330 34 306 20 288c24 10 36 44 38 84z" fill="#1F3733" style={{ transformOrigin: 'bottom right', animation: 'leaf var(--sway) ease-in-out -1.7s infinite alternate' }} />
        </g>
        <path d="M30 370h48l-5 44H35z" fill="url(#pv)" />
        <g transform="translate(24 80) scale(0.82)">
        <ellipse cx="172" cy="410" rx="76" ry="9" fill="#2A3639" />
        <g className="b" style={{ transformOrigin: 'bottom', animation: 'breath 2.8s ease-in-out infinite alternate' }}>
        <path d="M118 404C112 372 136 346 172 346c34 0 56 22 54 46-1 12-8 17-20 17h-78z" fill="#0B0C0F" />
        <path d="M150 351c40-13 74 9 74 38" fill="none" className="rim" strokeWidth="1.8" strokeLinecap="round" style={{ opacity: '0.85' }} />
        </g>
        <path d="M220 392c4 14-10 18-26 18h-46" fill="none" stroke="#0B0C0F" strokeWidth="11" strokeLinecap="round" />
        <path d="M206 402c-10 4-30 3-52 3" fill="none" className="rim" strokeWidth="1.2" strokeLinecap="round" style={{ opacity: '0.85' }} />
        <path d="M113 388c-3-12 0-24 1-33l12 9c5-1 11-1 15 0l12-9c1 10 3 22 0 33-4 12-12 17-20 17s-17-6-20-17z" fill="#0B0C0F" />
        <path d="M114 356l11 9M152 356l-11 9" className="rim" strokeWidth="1.4" strokeLinecap="round" style={{ opacity: '0.85' }} />
        <path d="M119 382c3 2 6 2 8.5 0M138.5 382c3 2 6 2 8.5 0" fill="none" stroke="#9BA1A8" strokeWidth="1.4" strokeLinecap="round" />
        <path d="M131.5 390h3l-1.5 1.6z" fill="#6B6468" />
        </g>
        <rect x="-600" y="400" width="1590" height="141" fill="url(#pf)" />
        <rect x="-600" y="540" width="1590" height="800" fill="#0E1315" />
      </svg>
      <canvas ref={canvas} aria-hidden="true" />
    </div>
  )
}
