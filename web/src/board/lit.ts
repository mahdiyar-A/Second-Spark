import { useSyncExternalStore } from 'react'

/** What is lit on the board: parts and whole lines. Everything else dims. Kept outside React state, like the hover. */
export interface Lit { parts: string[]; nets: string[] }
interface Lamp { now: Lit | null; held: Lit | null }
let lamp: Lamp = { now: null, held: null }
const listeners = new Set<() => void>()

function set(next: Lamp) {
  lamp = next
  listeners.forEach((fn) => fn())
}
/** For a moment, while something is pointed at. */
export const light = (lit: Lit | null) => { if (lit !== lamp.now) set({ ...lamp, now: lit }) }
/** Until something else is chosen. */
export const hold = (lit: Lit | null) => set({ now: null, held: lit })

const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }
export const useLamp = () => useSyncExternalStore(subscribe, () => lamp)
