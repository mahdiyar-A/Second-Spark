import type { Pair, PairKind } from '../api/types'
import { readEntry } from '../meter/entry'

/** One line on the slip, kept as typed. `at` ties a suggested line to its place on the drawing. */
export interface Spot { id: string; at: number | null; name: string; kind: PairKind; good: string; bad: string }

const MOST: Record<PairKind, number> = { diode: 4, ohms: 1e9, volts: 60 }

/** Undefined while there is nothing typed, a sentence when it cannot be right, else the value (null is OL). */
export function readSpot(text: string, kind: PairKind): { value: number | null } | { problem: string } | undefined {
  if (!text.trim()) return undefined
  const value = readEntry(text, kind === 'ohms' ? 'Ω' : 'V')
  if (value === undefined) return { problem: kind === 'ohms' ? 'Write a number, like 470 or 4.7k, or OL.' : 'Write a number, like 0.52.' }
  if (value === null) return kind === 'volts' ? { problem: 'A volts reading is a number. OL belongs to ohms and diode.' } : { value }
  if (value < 0) return { problem: 'Below zero means the probes are swapped. Black goes to ground.' }
  if (value > MOST[kind]) return { problem: kind === 'diode' ? 'Diode mode reads 0 to 4. More than that shows as OL.' : 'That is more than this meter can read.' }
  return { value }
}

/** A line that is ready to send, or null while it is not. */
export function toPair(s: Spot): Pair | null {
  const [good, bad] = [readSpot(s.good, s.kind), readSpot(s.bad, s.kind)]
  if (!s.name.trim() || !good || !bad || !('value' in good) || !('value' in bad)) return null
  return { name: s.name.trim().slice(0, 60), kind: s.kind, good: good.value, bad: bad.value }
}

const line = (at: number, name: string, kind: PairKind, good = '', bad = ''): Spot => ({ id: `s${at}`, at, name, kind, good, bad })

export const suggested = (): Spot[] => [
  line(0, 'Power pin of the plug', 'diode'),
  line(1, 'Big capacitor 1, plus side', 'diode'),
  line(2, 'Big capacitor 2, plus side', 'ohms'),
  line(3, 'Connector, pin 1', 'diode'),
  line(4, 'Connector, pin 2', 'diode'),
]

export const example = (): Spot[] => [
  line(0, 'Power pin of the plug', 'diode', '0.52', '0.51'),
  line(1, 'Big capacitor 1, plus side', 'diode', '0.48', '0.49'),
  line(2, 'Big capacitor 2, plus side', 'ohms', '4.7k', '1.2'),
  line(3, 'Connector, pin 1', 'diode', '0.61', '0.60'),
  line(4, 'Connector, pin 2', 'diode', '0.58', 'OL'),
]

/** Lines from an earlier visit. Anything damaged is left out. */
export function restore(text: string | null): Spot[] {
  try {
    const found = JSON.parse(text ?? '') as unknown
    if (!Array.isArray(found)) return suggested()
    const good = found.filter((s: Spot | null): s is Spot =>
      !!s && [s.id, s.name, s.good, s.bad].every((v) => typeof v === 'string') && s.kind in MOST && (s.at === null || typeof s.at === 'number'))
    return good.length ? good.slice(0, 40) : suggested()
  } catch {
    return suggested()
  }
}
