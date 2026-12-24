import type { Seen } from '../api/types'

export interface Maker { key: number; marking: string; into: string; out: string }
export interface User { key: number; name: string; line: number }
export interface Draft { name: string; plug: string; volts: string; fuse: boolean; makers: Maker[]; chips: User[]; lights: User[] }

export const blank: Draft = { name: '', plug: 'USB-C', volts: '5', fuse: false, makers: [{ key: -1, marking: '', into: '5', out: '3.3' }], chips: [{ key: -2, name: '', line: 1 }], lights: [] }

const number = (text: string) => { const m = /^\s*(\d{1,2}(?:[.,]\d{1,3})?)\s*v?\s*$/i.exec(text); return m ? Number(m[1].replace(',', '.')) : NaN }

/** What each line is called in the lists: the input first, then what each regulator makes. */
export const lineNames = (d: Draft) => [`the input, ${d.volts.trim() || '?'} V`, ...d.makers.map((m) => `${m.out.trim() || '?'} V${m.marking.trim() ? ` from ${m.marking.trim().slice(0, 16)}` : ''}`)]

/** Which line feeds each regulator: the nearest one above it that carries its volts in. Null when none does. */
export function sources(d: Draft): (number | null)[] {
  const volts = [number(d.volts), ...d.makers.map((m) => number(m.out))]
  return d.makers.map((m, i) => {
    const at = volts.slice(0, i + 1).findIndex((v) => Math.abs(v - number(m.into)) <= Math.max(0.3, number(m.into) * 0.08))
    return at < 0 ? null : at
  })
}

/** The form as the server wants it, or the first thing that is missing. Rows nobody touched are left out. */
export function ready(d: Draft): Seen | string {
  if (!d.name.trim()) return 'Say what it is first, like “bedside lamp”.'
  const volts = number(d.volts)
  if (!(volts >= 1 && volts <= 24)) return 'Volts in must be a number from 1 to 24. The bench does not work on anything higher, and never on mains.'
  const regulators: Seen['regulators'] = []
  for (const m of d.makers) {
    const into = number(m.into), out = number(m.out), name = m.marking.trim() || 'the regulator'
    if (Number.isNaN(into) || Number.isNaN(out)) return `Write the volts in and out of ${name} as numbers, like 5 and 3.3.`
    if (out >= into) return `${name === 'the regulator' ? 'The regulator' : name} must give out less than it takes in. The bench can only work with regulators that lower the voltage.`
    regulators.push({ marking: m.marking.trim() || 'Regulator', into, out })
  }
  const named = (list: User[], word: string) => list.filter((u) => u.name.trim() || word === 'Light').map((u) => ({ name: u.name.trim() || word, line: u.line }))
  return { name: d.name.trim(), plug: d.plug, volts, fuse: d.fuse, regulators, chips: named(d.chips, 'Chip'), lights: named(d.lights, 'Light') }
}
