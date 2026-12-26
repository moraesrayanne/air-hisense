type Color = [number, number, number]
const COLD_TO_WARM: [number, Color][] = [
  [16, [70, 122, 184]], [23, [98, 162, 170]], [28, [190, 160, 108]], [32, [204, 118, 74]],
]
const css = (color: Color) => `rgb(${color.map(Math.round).join(',')})`

/** The light in the room follows the chosen temperature. */
export function tone(temp: number) {
  let i = 0
  while (i < COLD_TO_WARM.length - 2 && temp > COLD_TO_WARM[i + 1][0]) i++
  const [low, a] = COLD_TO_WARM[i]
  const [high, b] = COLD_TO_WARM[i + 1]
  const share = Math.max(0, Math.min(1, (temp - low) / (high - low)))
  return css(a.map((c, k) => c + (b[k] - c) * share) as Color)
}
export const TONE_OFF = css([176, 108, 66])
export const TONE_OFFLINE = css([74, 88, 94])
