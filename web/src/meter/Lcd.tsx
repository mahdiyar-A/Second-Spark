import { useEffect, useState } from 'react'
import { still } from '../ui/motion'
import css from './Meter.module.css'
import { segmentsOf, toLcd, type Digit } from './segments'

const W = 30
const H = 54
const T = 6
/** Bevelled segments, so they meet at the corners the way real glass does. */
const across = (x: number, y: number) => `M${x + 3} ${y}l3 -${T / 2}h${W - 12}l3 ${T / 2}l-3 ${T / 2}h-${W - 12}z`
const downwards = (x: number, y: number) => `M${x} ${y + 3}l${T / 2} 3v${H / 2 - 12}l-${T / 2} 3l-${T / 2} -3v-${H / 2 - 12}z`
const SEGMENTS: Record<string, string> = {
  a: across(0, 0), g: across(0, H / 2), d: across(0, H),
  f: downwards(0, 0), b: downwards(W, 0), e: downwards(0, H / 2), c: downwards(W, H / 2),
}

export function Digits({ digits, minus }: { digits: Digit[]; minus: boolean }) {
  return (
    <g transform="skewX(-6)">
      <path d="M-17 27h10" className={css.seg} strokeWidth="5" stroke="currentColor" data-on={minus || undefined} />
      {digits.map((digit, i) => {
        const on = segmentsOf(digit.ch)
        return (
          <g key={i} transform={`translate(${i * 45} 0)`}>
            {Object.entries(SEGMENTS).map(([name, d]) => <path key={name} d={d} className={css.seg} data-on={on.includes(name) || undefined} />)}
            {i < 3 && <circle cx={W + 7.5} cy={H} r="3.6" className={css.seg} data-on={digit.point || undefined} />}
          </g>
        )
      })}
    </g>
  )
}

const blank: Digit[] = Array.from({ length: 4 }, () => ({ ch: ' ', point: false }))
const dashes: Digit[] = Array.from({ length: 4 }, () => ({ ch: '-', point: false }))

/** Digits jump about while the meter settles, then hold the real reading. */
export function useShown(display: string | null, hunting: boolean, off: boolean) {
  const [noise, setNoise] = useState<Digit[]>(dashes)
  useEffect(() => {
    if (!hunting || still()) return
    const id = setInterval(() => {
      const point = 1 + Math.floor(Math.random() * 2)
      setNoise(Array.from({ length: 4 }, (_, i) => ({ ch: String(Math.floor(Math.random() * 10)), point: i === point })))
    }, 75)
    return () => clearInterval(id)
  }, [hunting])
  if (hunting) return { digits: still() ? dashes : noise, minus: false, unit: '', word: null }
  if (display === null) return { digits: off ? blank : dashes, minus: false, unit: '', word: null }
  const lcd = toLcd(display)
  return lcd ? { ...lcd, word: null } : { digits: blank, minus: false, unit: '', word: display }
}
