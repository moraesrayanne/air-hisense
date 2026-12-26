const paths = {
  minus: 'M5 12h14',
  plus: 'M5 12h14M12 5v14',
  power: 'M12 3v9M6.3 6.8a8 8 0 1 0 11.4 0',
  bars: 'M5 20v-7M12 20V4M19 20v-11',
  sliders: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4',
  right: 'M9 5l7 7-7 7',
  back: 'M14 5l-7 7 7 7',
  forward: 'M10 5l7 7-7 7',
  down: 'M6 9l6 6 6-6',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  cool: 'M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9',
  fan: 'M3 9h11a3 3 0 1 0-3-3M3 14h15a3 3 0 1 1-3 3',
  dry: 'M12 3.5s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z',
  auto: 'M20 12a8 8 0 1 1-2.4-5.7M20 3v5h-5',
  low: 'M12 19v-6',
  mid: 'M8.5 19v-6M15.5 19V9',
  high: 'M5 19v-6M12 19V9M19 19V5',
  swing: 'M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4',
  sleep: 'M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z',
  quick: 'M13 3L5 14h6l-1 7 8-11h-6z',
  warning: 'M12 4L2.5 20h19zM12 10v4M12 17v.500',
  offline: 'M4 4l16 16M8.5 16a5 5 0 0 1 7 0M5 12.5a10 10 0 0 1 5-2.7M19 12.5a10 10 0 0 0-3-2M12 20v.010',
  eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  eyeOff: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 20L20 4',
}
export type IconName = keyof typeof paths

export function Icon({ name, size = 22, width = 1.6 }: { name: IconName; size?: number; width?: number }) {
  return (
    <svg
      width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  )
}
