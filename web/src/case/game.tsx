import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useReducer, useRef, type Dispatch, type ReactNode } from 'react'
import { api, ApiError } from '../api/client'
import { ownBoards, onBench } from '../api/packs'
import type { BoardView, CaseView, NewCase, Test, Value } from '../api/types'
import { matchTest, type Dial } from '../meter/match'
import { setSound, sound } from '../ui/sound'
import { still } from '../ui/motion'
import { drawer, keep } from './drawer'
import { nextMove } from './next'
import { currentTest, initial, reducer, type Action, type From, type State } from './reducer'

const TIPS = 'second-spark.tips-seen'
const seenTips = () => { try { return localStorage.getItem(TIPS) !== null } catch { return true } }

export interface Game {
  s: State
  dispatch: Dispatch<Action>
  boot(): Promise<void>
  open(body: NewCase, from: (() => From) | null): Promise<void>
  /** Open a case from a shared link: a fault somebody else hid on a simulated board. */
  play(code: string, brief?: string): Promise<void>
  /** Lay any board, from the library or your own, on the workbench. `from` is where its picture lies now. */
  work(id: string, from?: () => From | null): Promise<void>
  /** Put a healthy board on the mat to break on purpose. */
  tinker(board: BoardView): void
  swap(part: string): Promise<void>
  retest(testId: string, value?: Value): Promise<void>
  /** Run a request that changes the case. Only one runs at a time, and errors are shown on the bench. */
  once(work: () => Promise<void>): Promise<void>
  leave(): void
  primary(): void
  begin(test: Test): void
  landed(): void
  place(lead: 'red' | 'black', at: { part: string; pad: string } | null): void
  turn(dial: Dial): void
  log(testId: string, value: Value): Promise<void>
  undo(): Promise<void>
  cover(): Promise<void>
  decide(accept: boolean, note?: string): Promise<void>
  tellTips(at: number | null): void
}

const Context = createContext<Game | null>(null)

export function useGame(): Game {
  const game = useContext(Context)
  if (!game) throw new Error('useGame outside GameProvider')
  return game
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, still() ? 0 : ms))

export function GameProvider({ children }: { children: ReactNode }) {
  const [s, dispatch] = useReducer(reducer, initial)
  const now = useRef(s)
  const busy = useRef(false)
  // Before paint, so a key pressed the moment the bench changes acts on what is shown.
  useLayoutEffect(() => {
    now.current = s
  })

  const fail = useCallback((error: unknown) => {
    dispatch({ type: 'failed' })
    if (error instanceof ApiError && error.status > 0) dispatch({ type: 'notice', text: error.message, bad: true })
    else if (error instanceof ApiError) dispatch({ type: 'down' })
    else throw error
  }, [])

  /** One request that changes the case at a time, so a double press cannot log a reading twice. */
  const once = useCallback(async (work: () => Promise<void>) => {
    if (busy.current) return
    busy.current = true
    try {
      await work()
    } catch (error) {
      fail(error)
    } finally {
      busy.current = false
    }
  }, [fail])

  const askCoach = useCallback((file: CaseView, moment: 'next' | 'clue' | 'lesson') => {
    api.coach(file.id, moment).then(
      (coach) => {
        const at = now.current.file
        if (at?.id === file.id && at.clues.length === file.clues.length && at.closed_at === file.closed_at) dispatch({ type: 'coach', coach })
      },
      () => undefined, // the instant rule-based note stays on the bench
    )
  }, [])

  const boot = useCallback(async () => {
    try {
      const boards = await api.boards()
      dispatch({ type: 'boards', boards })
      dispatch({ type: 'own', boards: await ownBoards() })
      await Promise.all(boards.map(async (b) => {
        if (!now.current.views[b.id]) dispatch({ type: 'view', view: await api.board(b.id) })
      }))
      dispatch({ type: 'shelf', shelf: drawer(await api.closed()) })
    } catch (error) {
      fail(error)
    }
  }, [fail])

  useEffect(() => { void boot() }, [boot])
  useEffect(() => { setSound(s.sound) }, [s.sound])

  const show = useCallback(async (file: CaseView, brief = '') => {
    onBench(file.board)
    const board = now.current.views[file.board] ?? (await api.board(file.board))
    dispatch({ type: 'opening', board })
    dispatch({ type: 'opened', file, tips: !seenTips(), from: null, brief })
    askCoach(file, 'next')
  }, [askCoach])

  const play = useCallback((code: string, brief = 'Somebody set up this fault for you. It is simulated.') => once(async () => show(await api.openPlant(code), brief)), [once, show])

  const tinker = useCallback((board: BoardView) => {
    onBench(board.id)
    dispatch({ type: 'break', board })
  }, [])

  const work = useCallback((id: string, from?: () => From | null) => once(async () => {
    onBench(id)
    const board = now.current.views[id] ?? (await api.board(id))
    dispatch({ type: 'view', view: board })
    dispatch({ type: 'work', board, from: from?.() ?? null })
  }), [once])

  const swap = useCallback((part: string) => once(async () => {
    const { file } = now.current
    if (!file || file.closed_at) return
    const next = await api.fix(file.id, part)
    sound.click()
    dispatch({ type: 'swapped', file: next })
  }), [once])

  const retest = useCallback((testId: string, value?: Value) => once(async () => {
    const { file } = now.current
    if (!file) return
    const [next] = await Promise.all([api.retest(file.id, testId, value), wait(520)])
    const row = next.fix?.rows.find((r) => r.test_id === testId)
    sound.print()
    dispatch({ type: 'update', file: next, live: row ? `${row.label}: was ${row.before}, now ${row.after}.` : undefined })
  }), [once])

  const open = useCallback((body: NewCase, from: (() => From) | null) => once(async () => {
    onBench(body.board)
    const board = now.current.views[body.board] ?? (await api.board(body.board))
    dispatch({ type: 'opening', board })
    try {
      const [file] = await Promise.all([api.open(body), wait(620)])
      dispatch({ type: 'opened', file, tips: !seenTips(), from: from?.() ?? null })
      askCoach(file, 'next')
    } catch (error) {
      dispatch({ type: 'openFailed' })
      throw error
    }
  }), [once, askCoach])

  const leave = useCallback(() => {
    dispatch({ type: 'leave' })
    api.closed().then((shelf) => dispatch({ type: 'shelf', shelf: drawer(shelf) }), () => undefined)
  }, [])

  const begin = useCallback((test: Test) => {
    sound.click()
    dispatch({ type: 'fly', test })
  }, [])

  const landed = useCallback(() => {
    const { file, step } = now.current
    const test = currentTest(now.current)
    if (!file || !test || step !== 'flying') return
    sound.touch()
    dispatch({ type: 'landed' })
    void once(async () => {
      const [reading] = await Promise.all([api.measure(file.id, test.id), wait(780)])
      if (test.type === 'continuity' && typeof reading.value === 'number' && reading.value < 30) sound.beep()
      sound.print()
      dispatch({ type: 'reading', reading })
    })
  }, [once])

  const log = useCallback((testId: string, value: Value) => once(async () => {
    const { file } = now.current
    if (!file) return
    dispatch({ type: 'saving' })
    const next = await api.clue(file.id, testId, value)
    sound.stamp()
    dispatch({ type: 'logged', file: next })
    askCoach(next, 'clue')
  }), [once, askCoach])

  const undo = useCallback(() => once(async () => {
    const { file, step } = now.current
    if (!file || file.closed_at) return
    if (step === 'read') return dispatch({ type: 'discard' })
    if (step !== 'ready' || !file.clues.length) return
    dispatch({ type: 'undone', file: await api.undo(file.id) })
  }), [once])

  const cover = useCallback(() => once(async () => {
    const { file } = now.current
    if (!file) return
    const next = await api.safety(file.id)
    sound.switchOn()
    dispatch({ type: 'covered', file: next })
  }), [once])

  const decide = useCallback((accept: boolean, note?: string) => once(async () => {
    const { file } = now.current
    if (!file) return
    const next = await api.verdict(file.id, accept, note)
    sound.stamp()
    keep(next, now.current.board?.name ?? '')
    dispatch({ type: 'closed', file: next })
    dispatch({ type: 'shelf', shelf: drawer(now.current.shelf) })
    askCoach(next, 'lesson')
  }), [once, askCoach])

  /** Probing by hand: if the dial and the two pads add up to a listed test, take that reading. */
  const attempt = useCallback((dial: Dial, probes: State['probes']) => {
    const { file, board, step } = now.current
    if (!file || !board || file.closed_at || file.mode !== 'practice' || (step !== 'ready' && step !== 'read')) return
    if (!probes.red || !probes.black) return
    if (dial === 'off') return dispatch({ type: 'notice', text: 'The dial is on OFF. Turn it to volts, ohms, continuity or diode.' })
    const found = matchTest(file.tests, board, dial, probes.red, probes.black)
    if (!found) {
      return dispatch({ type: 'notice', text: 'A reading between those two would not narrow it down, so there is none to take. Try the marked pads.' })
    }
    if (found.test.powered && !file.safety.confirmed) {
      dispatch({ type: 'pick', testId: found.test.id })
      return dispatch({ type: 'notice', text: 'This reading needs power. Lift the cover on the supply first.' })
    }
    if (found.swapped) dispatch({ type: 'notice', text: 'Right spots, but red and black were swapped. The bench turned them round.' })
    const { red, black } = probes
    dispatch({ type: 'fly', test: found.test, probes: found.swapped ? { red: black, black: red } : probes })
  }, [])

  const place = useCallback((lead: 'red' | 'black', at: { part: string; pad: string } | null) => {
    dispatch({ type: 'place', lead, at })
    if (at) {
      sound.touch()
      attempt(now.current.dial, { ...now.current.probes, [lead]: at })
    }
  }, [attempt])

  const turn = useCallback((dial: Dial) => {
    if (now.current.step === 'flying' || now.current.step === 'measuring') return
    sound.click()
    dispatch({ type: 'dial', dial })
    if (dial !== 'off') attempt(dial, now.current.probes)
  }, [attempt])

  const primary = useCallback(() => {
    const move = nextMove(now.current)
    const { reading } = now.current
    switch (move.kind) {
      case 'cover': return void cover()
      case 'probe': return begin(move.test!)
      case 'keep': return void (reading && log(reading.test_id, reading.value))
      case 'verdict': return dispatch({ type: 'ending', ending: 'docket' })
      case 'retest': return dispatch({ type: 'ending', ending: 'fix' })
      case 'file': return dispatch({ type: 'ending', ending: 'file' })
    }
  }, [cover, begin, log])

  const tellTips = useCallback((at: number | null) => {
    if (at === null) try { localStorage.setItem(TIPS, '1') } catch { /* private window: tips show again next time */ }
    dispatch({ type: 'tips', at })
  }, [])

  const game = useMemo<Game>(() => ({
    s, dispatch, boot, open, play, work, tinker, swap, retest, once, leave, primary, begin, landed, place, turn, log, undo, cover, decide, tellTips,
  }), [s, boot, open, play, work, tinker, swap, retest, once, leave, primary, begin, landed, place, turn, log, undo, cover, decide, tellTips])
  return <Context value={game}>{children}</Context>
}
