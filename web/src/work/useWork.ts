import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import type { BoardView, Checked, Notes, Spot } from '../api/types'
import { useGame } from '../case/game'
import { duplicate, go, rename, type Kind, type Step } from '../versions/tree'
import { get, put } from '../ui/keep'
import type { Mended } from '../repair/mendLogic'
import { sayValue, type Talk } from './logic'
import { advance, answered, begin, EMPTY, keyOfWork, unpack, withNote, withReading, workFile, workOf, type Work, type WorkThread } from './saved'

const newId = () => Math.random().toString(36).slice(2, 10)
const now = () => new Date().toISOString()

/** The workbench of one board: what was measured, ticked, noted and asked, kept in this browser as a thread of steps. */
export function useWork(board: BoardView) {
  const { dispatch } = useGame()
  const [spots, setSpots] = useState<Spot[]>([])
  const [thread, setThread] = useState<WorkThread | null>(null)
  const [checked, setChecked] = useState<Checked | null>(null)
  const latest = useRef<WorkThread | null>(null)
  const work = useMemo(() => (thread ? workOf(thread) : EMPTY), [thread])

  const fail = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status > 0) dispatch({ type: 'notice', text: error.message, bad: true })
    else dispatch({ type: 'down' })
  }, [dispatch])

  const keep = useCallback((next: WorkThread) => {
    latest.current = next
    setThread(next)
    void put('versions', next.key, next)
  }, [])

  useEffect(() => {
    let here = true
    void (async () => {
      try {
        const [found, old] = await Promise.all([api.spots(board.id), get<WorkThread>('versions', keyOfWork(board.id))])
        if (!here) return
        const start = old?.steps?.length ? old : begin(board, newId(), now())
        const more = unpack(board.id, workOf(start), found)
        setSpots(found)
        keep(more ? advance(start, more, 'clue', 'Readings from the step by step search', newId(), now()) : start)
      } catch (error) { if (here) fail(error) }
    })()
    return () => { here = false }
  }, [board, keep, fail])

  const change = useCallback((make: (w: Work) => Work, kind: Kind, label: string) => {
    if (latest.current) keep(advance(latest.current, make(workOf(latest.current)), kind, label, newId(), now()))
  }, [keep])

  const { readings, symptoms } = work
  const quiet = !readings.length && !symptoms.length
  useEffect(() => {
    if (quiet) return
    let here = true
    const id = setTimeout(() => {
      api.check(board.id, readings.slice(-80), symptoms).then((got) => { if (here) setChecked(got) }, (e: unknown) => { if (here) fail(e) })
    }, 220)
    return () => { here = false; clearTimeout(id) }
  }, [board.id, readings, symptoms, quiet, fail])

  const find = useRef(spots)
  useLayoutEffect(() => { find.current = spots })
  const measure = useCallback((id: string, value: number | null) => {
    const s = find.current.find((q) => q.id === id)
    if (s) change((w) => withReading(w, id, value), 'clue', `${s.label}: ${sayValue(value, s.unit)}`)
  }, [change])
  const forget = useCallback((id: string) => {
    change((w) => ({ ...w, readings: w.readings.filter((r) => r.id !== id) }), 'back', 'Took a reading back')
  }, [change])
  const tick = useCallback((id: string) => {
    const on = !!latest.current && !workOf(latest.current).symptoms.includes(id)
    const label = board.symptoms.find((q) => q.id === id)?.label ?? id
    change((w) => ({ ...w, symptoms: on ? [...w.symptoms, id] : w.symptoms.filter((q) => q !== id) }), 'symptom', on ? label : `Not any more: ${label}`)
  }, [change, board])
  const stick = useCallback((part: string, text: string) => change((w) => withNote(w, part, text), 'note', text.trim() ? `Note on ${part}` : `Note taken off ${part}`), [change])
  const mended = useCallback((fix: Mended) => change((w) => ({ ...w, fixes: [...(w.fixes ?? []), fix].slice(-12) }), 'swap', `${fix.title}: ${fix.works ? 'works now' : 'still wrong'}`), [change])
  const learn = useCallback((talk: Talk) => { if (latest.current) keep(answered(latest.current, talk)) }, [keep])
  const setTips = useCallback((tips: Notes) => { if (latest.current) keep({ ...latest.current, tips }) }, [keep])

  const goTo = useCallback((step: Step) => { if (latest.current) keep(go(latest.current, step.id) as WorkThread) }, [keep])
  const branch = useCallback((step: Step) => { if (latest.current) keep(duplicate(latest.current, step.id, newId(), '', now()) as WorkThread) }, [keep])
  const call = useCallback((step: Step, name: string) => { if (latest.current) keep(rename(latest.current, step.id, name) as WorkThread) }, [keep])
  const save = useCallback((step: Step) => {
    download(`${board.id}-${step.name ?? 'step'}.json`.toLowerCase().replace(/[^\w.-]+/g, '-'), JSON.stringify(workFile(board, find.current, step), null, 2), 'application/json')
  }, [board])

  return { spots, thread, work, checked: quiet ? null : checked, tips: thread?.tips ?? null, measure, forget, tick, stick, mended, learn, setTips, goTo, branch, call, save }
}
export type Bench = ReturnType<typeof useWork>

export function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
