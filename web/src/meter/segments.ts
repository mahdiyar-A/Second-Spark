/** Segment letters in the usual order: a top, b/c right, d bottom, e/f left, g middle. */
const SHAPES: Record<string, string> = {
  0: 'abcdef', 1: 'bc', 2: 'abdeg', 3: 'abcdg', 4: 'bcfg', 5: 'acdfg', 6: 'acdefg', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg',
  '-': 'g', ' ': '', O: 'abcdef', L: 'def', F: 'aefg', S: 'acdfg', H: 'bcefg', t: 'defg', E: 'adefg', r: 'eg', n: 'ceg', o: 'cdeg',
}
export const segmentsOf = (ch: string) => SHAPES[ch] ?? ''

export interface Digit { ch: string; point: boolean }
export interface Lcd { digits: Digit[]; minus: boolean; unit: string }

/** Splits a reading such as "3.28 V", "12.4 kΩ" or "OL" into four digit places and a unit. */
export function toLcd(display: string): Lcd | null {
  const text = display.trim()
  const open = /^OL\b\s*(.*)$/i.exec(text)
  if (open) return { digits: [' ', 'O', 'L', ' '].map((ch) => ({ ch, point: false })), minus: false, unit: open[1] }
  const m = /^([-−]?)(\d+)(?:\.(\d+))?\s*(.*)$/.exec(text)
  if (!m || m[4].length > 3) return null
  const whole = m[2]
  const rest = (m[3] ?? '').slice(0, Math.max(0, 4 - whole.length))
  const digits: Digit[] = [...whole].map((ch, i) => ({ ch, point: i === whole.length - 1 && rest.length > 0 }))
  digits.push(...[...rest].map((ch) => ({ ch, point: false })))
  if (digits.length > 4) return null
  while (digits.length < 4) digits.unshift({ ch: ' ', point: false })
  return { digits, minus: m[1] !== '', unit: m[4] }
}
