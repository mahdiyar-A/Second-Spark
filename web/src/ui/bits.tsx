import type { ReactNode } from 'react'
import css from './bits.module.css'

export function Tape({ at }: { at: 'top' | 'left' | 'right' | 'corner' }) {
  return <i className={css.tape} data-at={at} aria-hidden="true" />
}

/** A cross-head screw. It turns when `out` is set, as panels open. */
export function Screw({ x, y, out, r = 7 }: { x: number; y: number; out?: boolean; r?: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle r={r} fill="#11171a" opacity="0.35" cy={r * 0.16} />
      <circle r={r * 0.92} fill="url(#steel)" stroke="#5b676c" strokeWidth={r * 0.1} />
      <g className={css.screw} data-out={out || undefined}><path d={`M${-r * 0.52} 0H${r * 0.52}M0 ${-r * 0.52}V${r * 0.52}`} stroke="#39444a" strokeWidth={r * 0.26} strokeLinecap="round" /></g>
    </g>
  )
}

export function Close({ onClick, label }: { onClick: () => void; label: string }) {
  return (
    <button className={css.close} onClick={onClick} aria-label={label} title={`${label} (Esc)`}>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" /></svg>
    </button>
  )
}

export const Key = ({ children }: { children: ReactNode }) => <kbd className={css.key}>{children}</kbd>

const JARGON: [RegExp, string][] = [
  [/\brail\b/i, 'Rail: a shared power line that feeds many parts.'],
  [/\bground\b/i, 'Ground: the 0 volt side every reading is measured against.'],
  [/\bshort(ed)?\b/i, 'Short: two points joined that should not be, so current takes a shortcut.'],
  [/\bcontinuity\b/i, 'Continuity: whether two points are joined. The meter beeps if they are.'],
  [/\bdiode (check|mode)\b/i, 'Diode mode: pushes a tiny current through a part and shows the voltage it takes.'],
  [/\bregulator\b/i, 'Regulator: turns a higher voltage into a steady lower one.'],
  [/\bpads?\b/i, 'Pad: the bare metal patch where a part is soldered.'],
  [/\bohms?\b/i, 'Ohms: how hard it is for current to pass. Low means easy, OL means no path.'],
]

/** Underlines trade words the first time they appear and explains them on hover or focus. */
export function Plain({ text }: { text: string }) {
  const parts: ReactNode[] = []
  let rest = text
  const open = [...JARGON]
  for (;;) {
    const found = open.map(([re, tip], i) => ({ i, tip, m: re.exec(rest) })).filter((f) => f.m).sort((a, b) => a.m!.index - b.m!.index)[0]
    if (!found?.m || parts.length > 5) break
    parts.push(rest.slice(0, found.m.index))
    parts.push(
      <span key={parts.length} className={css.term} tabIndex={0} data-tip={found.tip} aria-label={`${found.m[0]}. ${found.tip}`}>{found.m[0]}</span>,
    )
    rest = rest.slice(found.m.index + found.m[0].length)
    open.splice(found.i, 1)
  }
  return <>{parts}{rest}</>
}
