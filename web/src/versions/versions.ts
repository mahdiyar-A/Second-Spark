import { useCallback, useEffect, useSyncExternalStore } from 'react'
import { api, ApiError } from '../api/client'
import { isOwn, keepBoard, onBench, packOf } from '../api/packs'
import type { CaseView, Pack } from '../api/types'
import { useGame } from '../case/game'
import { all, drop, get, put } from '../ui/keep'
import { add, describe, duplicate, fromFile, go, keyFor, layout, markOf, rename, stepOf, toFile, twin, type Step, type Thread } from './tree'

const MOST_CASES = 20

let thread: Thread | null = null
let wanted: string | null = null // the case on the bench
let queue: Promise<void> = Promise.resolve() // one step is saved at a time, in order
const listeners = new Set<() => void>()
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }

function show(next: Thread | null) {
  thread = next
  listeners.forEach((fn) => fn())
}
function keep(next: Thread) {
  if (next.key === wanted) show(next)
  void put('versions', next.key, next)
}

const id = () => Math.random().toString(36).slice(2, 10)
const newest = (t: Thread) => t.steps.at(-1)?.at ?? ''

async function clearOut() {
  const old = (await all<Thread>('versions')).sort((a, b) => newest(b).localeCompare(newest(a))).slice(MOST_CASES)
  for (const t of old) await drop('versions', t.key)
}

async function save(file: CaseView) {
  const key = keyFor(file)
  let t = thread?.key === key ? thread : null
  if (!t) {
    t = (await get<Thread>('versions', key)) ?? null
    // A page that was reloaded picks its thread up at the step that matches the case.
    const same = t && (stepOf(t)?.mark === markOf(file) ? stepOf(t) : t.steps.findLast((q) => q.mark === markOf(file)))
    if (t && same) return keep(go(t, same.id))
  }
  const mark = markOf(file)
  if (t && stepOf(t)?.mark === mark) return
  const back = t && twin(t, mark)
  if (t && back) return keep(go(t, back.id))
  // A closed case can no longer change, so it is its own copy.
  const copy = file.closed_at ? file : await api.copy(file.id)
  if (markOf(copy) !== mark) return
  const top = file.suspects[0]
  const step = {
    id: id(), caseId: copy.id, ...describe(file, t ? stepOf(t) : undefined), top: top?.part ?? 'Other', p: top?.p ?? 0,
    clues: file.clues.length, at: new Date().toISOString(), mark,
  }
  if (t) return keep(add(t, step))
  keep({ key, board: file.board, number: file.number, complaint: file.complaint, current: step.id, steps: [{ ...step, parent: null }] })
  await clearOut()
}

/** Saves a step whenever the open case moves on. If saving fails, work goes on without it. */
export function useVersions(): void {
  const file = useGame().s.file
  useEffect(() => {
    wanted = file && keyFor(file)
    if (thread && thread.key !== wanted) show(null)
    if (file) queue = queue.then(() => save(file)).catch(() => undefined)
  }, [file])
}

export const useThread = () => useSyncExternalStore(subscribe, () => thread)

function download(name: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const LOST = 'The server no longer has that step. Steps are cleared there after a while.'

/** What a person can do with saved steps. The stored copy itself is never worked on, so it stays as it was. */
export function useSteps() {
  const { dispatch, once, s } = useGame()
  const { views, ending } = s

  const load = useCallback(async (step: Step) => {
    try {
      return await (step.kind === 'closed' ? api.get(step.caseId) : api.copy(step.caseId))
    } catch (error) {
      throw error instanceof ApiError && error.status === 404 ? new ApiError(404, LOST) : error
    }
  }, [])

  const visit = useCallback((step: Step, change: (t: Thread, caseId: string) => Thread, live: string) => once(async () => {
    await queue
    const file = await load(step)
    if (!thread || keyFor(file) !== thread.key) return
    // The bench plays on `file`. The branch keeps its own untouched copy.
    keep(change(thread, step.caseId))
    dispatch({ type: 'clue', id: null })
    if (ending) dispatch({ type: 'ending', ending: null })
    dispatch({ type: 'update', file, live })
  }), [dispatch, ending, load, once])

  const goTo = useCallback((step: Step) => visit(step, (t) => go(t, step.id), `Back at: ${step.label}. The next change starts a branch.`), [visit])
  const branch = useCallback((step: Step) => visit(step, (t, caseId) => duplicate(t, step.id, id(), caseId, new Date().toISOString()), 'A new branch is on the bench.'), [visit])
  const call = useCallback((step: Step, name: string) => { if (thread) keep(rename(thread, step.id, name)) }, [])

  const save = useCallback((step: Step) => once(async () => {
    const file = await api.get(step.caseId).catch((error: unknown) => { throw error instanceof ApiError && error.status === 404 ? new ApiError(404, LOST) : error })
    const pack = isOwn(file.board) ? await packOf(file.board) : null
    download(`${file.number}-${step.name ?? 'step'}-${step.clues}-readings.json`.toLowerCase().replace(/[^\w.-]+/g, '-'), toFile(file, views[file.board]?.name ?? file.board, step, pack))
  }), [once, views])

  /** Resolves to a sentence when the file cannot be used. */
  const bring = useCallback(async (text: string): Promise<string> => {
    const got = fromFile(text)
    if (typeof got === 'string') return got
    try {
      let board = views[got.board.id]
      if (!board && isOwn(got.board.id)) {
        if (!got.own_board) return 'This version is about a board that only its owner has, and the file does not hold that board.'
        const built = await api.buildBoard(got.own_board as Pack)
        await keepBoard(built)
        dispatch({ type: 'own', boards: [built] })
        board = built.view
      }
      board ??= await api.board(got.board.id)
      onBench(board.id)
      await queue
      const file = await api.copy(got.case_id)
      // The same case again: hang it on the first step, so nothing on the bench is lost.
      if (thread?.key === keyFor(file)) show(go(thread, layout(thread).cells[0].step.id))
      dispatch({ type: 'opening', board })
      dispatch({ type: 'opened', file, tips: false, from: null })
      return ''
    } catch (error) {
      return error instanceof ApiError && error.status === 404 ? 'The server no longer has that case. Files stop working once the server clears old cases.' : error instanceof ApiError ? error.message : 'That file could not be opened.'
    }
  }, [dispatch, views])

  return { goTo, branch, call, save, bring }
}
