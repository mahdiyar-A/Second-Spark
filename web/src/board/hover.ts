import { useSyncExternalStore } from 'react'

/** What the pointer or keyboard is on. Kept apart from the game state so it only redraws the few things that show it. */
export interface Hover { net: string | null; part: string | null }
let now: Hover = { net: null, part: null }
const listeners = new Set<() => void>()

export function setHover(next: Partial<Hover>) {
  const merged = { ...now, ...next }
  if (merged.net === now.net && merged.part === now.part) return
  now = merged
  listeners.forEach((fn) => fn())
}

const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }
export const useHover = () => useSyncExternalStore(subscribe, () => now)
