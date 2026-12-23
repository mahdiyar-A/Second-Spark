import { useEffect, useState } from 'react'

const query = window.matchMedia('(prefers-reduced-motion: reduce)')
export const still = () => query.matches

export function useMedia(text: string): boolean {
  const [match, setMatch] = useState(() => window.matchMedia(text).matches)
  useEffect(() => {
    const media = window.matchMedia(text)
    const update = () => setMatch(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [text])
  return match
}

export const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

/** Runs `frame` with 0..1 until done. Returns a function that stops it. */
export function tween(ms: number, frame: (t: number) => void, done?: () => void): () => void {
  if (still() || ms <= 0) {
    frame(1)
    done?.()
    return () => undefined
  }
  const start = performance.now()
  let id = requestAnimationFrame(function step(now) {
    const t = Math.min(1, (now - start) / ms)
    frame(t)
    if (t < 1) id = requestAnimationFrame(step)
    else done?.()
  })
  return () => cancelAnimationFrame(id)
}
