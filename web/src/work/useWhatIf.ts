import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { BoardView, Breakable, Broken, BrokenReading } from '../api/types'
import { useGame } from '../case/game'
import { sound } from '../ui/sound'
import { litWhenHealthy, surprise } from '../workshop/tinkerLogic'

/** A simulated twin of the board on the mat: fail one part and every number is worked out again. `on` waits until it is first wanted. */
export function useWhatIf(board: BoardView, on: boolean) {
  const { dispatch } = useGame()
  const [faults, setFaults] = useState<Breakable[]>([])
  const [base, setBase] = useState<Broken | null>(null)
  const [part, setPart] = useState<string | null>(null)
  const [broken, setBroken] = useState<Broken | null>(null)
  const [look, setLook] = useState<BrokenReading | null>(null)
  const wanted = useRef(0)
  const last = useRef<string | null>(null)
  const done = useRef(new Map<string, Broken>())

  const fail = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status > 0) dispatch({ type: 'notice', text: error.message, bad: true })
    else dispatch({ type: 'down' })
  }, [dispatch])

  const load = useCallback(async (ref: string, mode: string) => {
    const key = `${ref}/${mode}`
    const got = done.current.get(key) ?? (await api.breakIt(board.id, ref, mode))
    done.current.set(key, got)
    return got
  }, [board.id])

  useEffect(() => {
    if (!on) return
    let gone = false
    api.faults(board.id).then(async (list) => {
      if (gone) return
      setFaults(list)
      // Any fault carries the healthy numbers beside its own, so the first one tells how the board normally runs.
      if (list.length) { const first = await load(list[0].part, list[0].modes[0].mode); if (!gone) setBase(first) }
    }).catch((e: unknown) => { if (!gone) fail(e) })
    return () => { gone = true }
  }, [on, board.id, load, fail])

  const breakIt = useCallback(async (ref: string, mode: string) => {
    const turn = ++wanted.current
    setPart(ref)
    setLook(null)
    try {
      const got = await load(ref, mode)
      if (turn !== wanted.current) return
      last.current = `${ref}/${mode}`
      sound.click()
      setBroken(got)
    } catch (error) {
      if (turn === wanted.current) fail(error)
    }
  }, [load, fail])

  const mend = useCallback(() => {
    wanted.current++
    setBroken(null)
    setPart(null)
    setLook(null)
  }, [])
  const chance = () => {
    const only = part && !broken ? faults.filter((f) => f.part === part) : []
    const got = surprise(only.length ? only : faults, last.current)
    if (got) void breakIt(got.part, got.mode)
  }
  const wasLit = useMemo(() => (base ? litWhenHealthy(board, base.nets) : new Set<string>()), [base, board])
  const lit = useMemo(() => (broken ? broken.lights.filter((l) => l.after).map((l) => l.part) : [...wasLit]), [broken, wasLit])
  return { faults, base, part, setPart, broken, look, setLook, breakIt, mend, chance, lit, wasLit }
}
export type Twin = ReturnType<typeof useWhatIf>
