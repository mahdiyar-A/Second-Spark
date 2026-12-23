import type { BoardCard, BoardView, CaseView, ClosedCase, Coach, OwnBoard, Reading, Test } from '../api/types'
import type { PadRef } from '../board/geometry'
import { isProbed, type Dial } from '../meter/match'

export type Step = 'ready' | 'flying' | 'measuring' | 'read' | 'saving'
export type Ending = 'docket' | 'power' | 'quiet' | 'file' | 'fix'
export type Panel = 'search' | 'fool' | 'tests' | 'help' | 'shelf' | 'owner' | 'ask' | 'theory' | 'versions'
/** What the front hall is set up for. */
export type Desk = 'library' | 'own' | 'compare' | 'demos'
export type Tray = 'meter' | 'suspects' | 'clues'
export type From = { x: number; y: number; w: number; h: number }
export type Probes = Record<'red' | 'black', PadRef | null>

/** `?` stands for "something not on this list", which has no reference of its own. */
export const keyOf = (part: string | null) => part ?? '?'

export interface State {
  link: 'loading' | 'ok' | 'down'
  boards: BoardCard[]
  views: Record<string, BoardView>
  shelf: ClosedCase[]
  scene: 'intake' | 'work' | 'case' | 'break'
  desk: Desk
  own: string[] // boards the person brought, by id
  brief: string // a line about where this case came from
  opening: boolean
  from: From | null
  board: BoardView | null
  file: CaseView | null
  step: Step
  testId: string | null
  reading: Reading | null
  probes: Probes
  dial: Dial
  supplyOn: boolean
  suspect: string | null
  clue: string | null
  coach: Coach | null
  ending: Ending | null
  panel: Panel | null
  loupe: boolean
  sound: boolean
  tray: Tray
  tips: number | null
  notice: { id: number; text: string; bad: boolean } | null
  live: string
}

const parked: Probes = { red: null, black: null }

export const initial: State = {
  link: 'loading', boards: [], views: {}, shelf: [], scene: 'intake', desk: 'library', own: [], brief: '', opening: false, from: null,
  board: null, file: null, step: 'ready', testId: null, reading: null, probes: parked, dial: 'off', supplyOn: false,
  suspect: null, clue: null, coach: null, ending: null, panel: null, loupe: false, sound: false, tray: 'meter',
  tips: null, notice: null, live: '',
}

export type Action =
  | { type: 'boards'; boards: BoardCard[] }
  | { type: 'view'; view: BoardView }
  | { type: 'shelf'; shelf: ClosedCase[] }
  | { type: 'down' }
  | { type: 'reconnect' }
  | { type: 'desk'; desk: Desk }
  | { type: 'own'; boards: OwnBoard[] }
  | { type: 'disown'; id: string }
  | { type: 'break'; board: BoardView }
  | { type: 'work'; board: BoardView; from?: From | null }
  | { type: 'opening'; board: BoardView }
  | { type: 'openFailed' }
  | { type: 'opened'; file: CaseView; tips: boolean; from: From | null; brief?: string }
  | { type: 'update'; file: CaseView; live?: string }
  | { type: 'swapped'; file: CaseView }
  | { type: 'pick'; testId: string }
  | { type: 'fly'; test: Test; probes?: Probes }
  | { type: 'guide'; test: Test }
  | { type: 'place'; lead: 'red' | 'black'; at: PadRef | null }
  | { type: 'dial'; dial: Dial }
  | { type: 'landed' }
  | { type: 'reading'; reading: Reading }
  | { type: 'discard' }
  | { type: 'saving' }
  | { type: 'logged'; file: CaseView }
  | { type: 'undone'; file: CaseView }
  | { type: 'failed' }
  | { type: 'covered'; file: CaseView }
  | { type: 'suspect'; key: string | null }
  | { type: 'clue'; id: string | null }
  | { type: 'coach'; coach: Coach }
  | { type: 'ending'; ending: Ending | null }
  | { type: 'closed'; file: CaseView }
  | { type: 'panel'; panel: Panel | null }
  | { type: 'loupe'; on?: boolean }
  | { type: 'sound' }
  | { type: 'tray'; tray: Tray }
  | { type: 'tips'; at: number | null }
  | { type: 'notice'; text: string; bad?: boolean }
  | { type: 'quiet' }
  | { type: 'leave' }

export const percent = (p: number) => {
  const v = p * 100
  return v > 0 && v < 1 ? 'under 1%' : v > 99 && v < 100 ? 'over 99%' : `${Math.round(v)}%`
}

const nameOf = (part: string | null) => part ?? 'Something not on this list'

export function rankingSentence(file: CaseView): string {
  const top = file.suspects.slice(0, 3).map((s) => `${nameOf(s.part)} ${percent(s.p)}`)
  return `Most likely now: ${top.join(', ')}.`
}

export function currentTest(s: State): Test | null {
  if (!s.file) return null
  return s.file.tests.find((t) => t.id === s.testId) ?? s.file.next[0] ?? null
}

/** The suspect a clue moved the most, which is where its copper trace leads. */
export function moverOf(file: CaseView, clueId: string): string | null {
  const moves = file.clues.find((c) => c.id === clueId)?.moves ?? []
  const best = moves.reduce<(typeof moves)[number] | null>(
    (a, m) => (!a || Math.abs(m.after - m.before) > Math.abs(a.after - a.before) ? m : a), null)
  return best && Math.abs(best.after - best.before) > 0.004 ? keyOf(best.part) : null
}

/** Back to an empty bench, keeping what belongs to the hall. */
const fresh = (s: State): State => ({
  ...initial, link: s.link, boards: s.boards, views: s.views, own: s.own, shelf: s.shelf, sound: s.sound, desk: s.desk,
})

const settled = { step: 'ready', testId: null, reading: null } as const

export function reducer(s: State, a: Action): State {
  switch (a.type) {
    case 'boards': return { ...s, boards: [...a.boards, ...s.boards.filter((b) => s.own.includes(b.id))], link: 'ok' }
    case 'view': return { ...s, views: { ...s.views, [a.view.id]: a.view } }
    case 'shelf': return { ...s, shelf: a.shelf }
    case 'down': return { ...s, link: 'down', opening: false, step: s.step === 'read' ? 'read' : 'ready' }
    case 'reconnect': return { ...s, link: s.boards.length ? 'ok' : 'loading' }
    case 'desk': return { ...s, desk: a.desk, notice: null }
    case 'own': {
      const added = a.boards.filter((b) => !s.boards.some((q) => q.id === b.card.id))
      return {
        ...s, boards: [...s.boards, ...added.map((b) => b.card)], own: [...s.own, ...added.map((b) => b.card.id)],
        views: { ...s.views, ...Object.fromEntries(a.boards.map((b) => [b.card.id, b.view])) },
      }
    }
    case 'disown': return { ...s, boards: s.boards.filter((b) => b.id !== a.id), own: s.own.filter((id) => id !== a.id) }
    case 'break': return { ...fresh(s), scene: 'break', board: a.board }
    case 'work': return { ...fresh(s), scene: 'work', board: a.board, from: a.from ?? null, live: `${a.board.name} is on the workbench.` }
    case 'opening': return { ...s, opening: true, board: a.board, notice: null }
    case 'openFailed': return { ...s, opening: false, board: null }
    case 'opened':
      return {
        ...fresh(s), link: 'ok', board: s.board, from: a.from, brief: a.brief ?? '', scene: 'case', file: a.file, tips: a.tips ? 0 : null,
        live: `Case ${a.file.number} is open. ${a.file.complaint} ${rankingSentence(a.file)}`,
      }
    // The same case, changed by something other than a reading: an answer from the owner, a retest, an older version.
    case 'update':
      return { ...s, file: a.file, coach: null, ...(s.step === 'ready' ? {} : settled), live: a.live ?? s.live }
    case 'swapped':
      return { ...s, ...settled, file: a.file, probes: parked, dial: 'off', suspect: null, panel: null, clue: null, ending: 'fix',
        live: `${a.file.fix?.part ?? 'The part'} is swapped. Measure again to see if it helped.` }
    case 'pick': return s.step === 'ready' ? { ...s, testId: a.testId, panel: null } : s
    case 'fly':
      return {
        ...s, step: 'flying', testId: a.test.id, probes: a.probes ?? pointsToProbes(a.test), reading: null, panel: null,
        suspect: null, clue: null, tray: 'meter', dial: isProbed(a.test.type) ? a.test.type : 'off', supplyOn: a.test.powered,
      }
    // On a real board nothing is measured here; the bench only shows how to set up.
    case 'guide':
      return { ...s, probes: pointsToProbes(a.test), dial: isProbed(a.test.type) ? a.test.type : 'off', supplyOn: a.test.powered }
    case 'place': return { ...s, probes: { ...s.probes, [a.lead]: a.at } }
    case 'dial': return { ...s, dial: a.dial }
    case 'landed': return s.step === 'flying' ? { ...s, step: 'measuring' } : s
    case 'reading':
      return { ...s, step: 'read', reading: a.reading, live: `The meter reads ${a.reading.display}.` }
    case 'discard': return { ...s, ...settled, probes: parked }
    case 'saving': return { ...s, step: 'saving' }
    case 'logged': {
      const clue = a.file.clues.at(-1)
      return {
        ...s, ...settled, file: a.file, coach: null, clue: clue?.id ?? null, notice: null,
        tray: 'suspects', // on small screens, show who moved
        live: `Reading ${a.file.clues.length} kept: ${clue?.label ?? ''}, ${clue?.display ?? ''}. ${rankingSentence(a.file)}`,
      }
    }
    case 'undone':
      return { ...s, ...settled, file: a.file, probes: parked, clue: null, suspect: null, coach: null,
        live: `Last reading removed. ${rankingSentence(a.file)}` }
    case 'failed': return { ...s, step: s.reading ? 'read' : 'ready' }
    case 'covered':
      return { ...s, file: a.file, supplyOn: true, live: 'The guard cover is open and the supply is ready.' }
    case 'suspect': return { ...s, suspect: a.key, panel: a.key ? null : s.panel, tray: a.key ? 'suspects' : s.tray }
    case 'clue': return { ...s, clue: a.id }
    case 'coach': return { ...s, coach: a.coach }
    case 'ending': return { ...s, ending: a.ending, suspect: null, panel: null }
    case 'closed':
      return {
        ...s, file: a.file, probes: parked, dial: 'off', clue: null, suspect: null, coach: null,
        ending: a.file.outcome?.correct && a.file.simulated ? 'power' : 'quiet',
      }
    case 'panel': return { ...s, panel: s.panel === a.panel ? null : a.panel, suspect: a.panel ? null : s.suspect }
    case 'loupe': return { ...s, loupe: a.on ?? !s.loupe }
    case 'sound': return { ...s, sound: !s.sound }
    case 'tray': return { ...s, tray: a.tray }
    case 'tips': return { ...s, tips: a.at }
    case 'notice': return { ...s, notice: { id: (s.notice?.id ?? 0) + 1, text: a.text, bad: a.bad ?? false } }
    case 'quiet': return { ...s, notice: null }
    case 'leave':
      return fresh(s)
  }
}

export function pointsToProbes(test: Test): Probes {
  const at = (lead: 'red' | 'black') => {
    const p = test.points.find((q) => q.lead === lead)
    return p ? { part: p.part, pad: p.pad } : null
  }
  return { red: at('red'), black: at('black') }
}
