import { inUse, packOf } from './packs'
import type {
  Answer, MendAsk, MendPlan, BoardBuilt, BoardCard, BoardRead, BoardView, Breakable, Broken, CaseView, Challenge, ClosedCase, Coach, Compared,
  Checked, Debrief, Found, Interview, NewCase, Notes, Pack, Pair, Parsed, Question, Reading, ShelfBoard, Spot, Taken, Theory, Value,
  Doubt, Seen, Heard, PhotoRead,
} from './types'

/** `status` 0 means the server could not be reached at all. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

async function send<T>(method: string, path: string, body?: unknown, own = false): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json', ...(own && { 'x-own-board': '1' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'The bench server is not answering.')
  }
  const data: unknown = await response.json().catch(() => null)
  if (response.ok && data !== null) return data as T
  const detail = (data as { detail?: unknown } | null)?.detail
  // A proxy in front of a dead server answers 5xx with no JSON body.
  if (typeof detail !== 'string') {
    const gone = response.status >= 500 || response.ok
    throw new ApiError(gone ? 0 : response.status, gone ? 'The bench server is not answering.' : 'The server did not accept that.')
  }
  throw new ApiError(response.status, detail)
}

/** A server that has never met the person's own board answers 428. It gets the board from this browser and is asked again. */
async function call<T>(method: string, path: string, body?: Record<string, unknown>): Promise<T> {
  for (let left = 3; ; left--) {
    try {
      return await send<T>(method, path, body)
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 428) throw error
      const pack = await packOf(/own-\w+/.exec(`${path} ${String(body?.board ?? '')}`)?.[0] ?? inUse())
      if (!pack) throw new ApiError(404, 'This case is about a board that only its owner has. Ask them for its design file.')
      if (method !== 'GET') return send<T>(method, path, { ...body, own_board: pack }, true)
      if (!left) throw error
      await send('POST', '/boards/build', pack)
    }
  }
}

const seg = encodeURIComponent

export const api = {
  boards: () => call<BoardCard[]>('GET', '/boards'),
  board: (id: string) => call<BoardView>('GET', `/boards/${seg(id)}`),
  open: (body: NewCase) => call<CaseView>('POST', '/cases', { ...body }),
  get: (id: string) => call<CaseView>('GET', `/cases/${seg(id)}`),
  closed: () => call<ClosedCase[]>('GET', '/cases'),
  safety: (id: string) => call<CaseView>('POST', `/cases/${seg(id)}/safety`, { confirm: true }),
  measure: (id: string, test_id: string) => call<Reading>('POST', `/cases/${seg(id)}/measure`, { test_id }),
  clue: (id: string, test_id: string, value: Value) => call<CaseView>('POST', `/cases/${seg(id)}/clues`, { test_id, value }),
  parse: (id: string, text: string) => call<Parsed>('POST', `/cases/${seg(id)}/clues/parse`, { text }),
  undo: (id: string) => call<CaseView>('DELETE', `/cases/${seg(id)}/clues/last`),
  coach: (id: string, moment: 'next' | 'clue' | 'lesson') => call<Coach>('POST', `/cases/${seg(id)}/coach`, { moment }),
  challenge: (id: string, text: string) => call<Challenge>('POST', `/cases/${seg(id)}/challenge`, { text }),
  verdict: (id: string, accept: boolean, note?: string) => call<CaseView>('POST', `/cases/${seg(id)}/verdict`, { accept, note }),

  copy: (id: string) => call<CaseView>('POST', `/cases/${seg(id)}/copy`),
  fix: (id: string, part: string) => call<CaseView>('POST', `/cases/${seg(id)}/fix`, { part }),
  retest: (id: string, test_id: string, value?: Value) => call<CaseView>('POST', `/cases/${seg(id)}/retest`, { test_id, value }),

  faults: (board: string) => call<Breakable[]>('GET', `/boards/${seg(board)}/faults`),
  breakIt: (board: string, part: string, mode: string) => call<Broken>('POST', `/boards/${seg(board)}/break`, { part, mode }),
  plant: (board: string, part: string, mode: string, complaint = '') => call<{ code: string }>('POST', '/plants', { board, part, mode, complaint }),
  openPlant: (code: string) => call<CaseView>('POST', `/plants/${seg(code)}/open`),

  readBoard: (file: string, name: string, ask_ai: boolean, filename = '') => call<BoardRead>('POST', '/boards/read', { file, name, ask_ai, filename }),
  sketchBoard: (seen: Seen) => call<BoardBuilt>('POST', '/boards/sketch', { ...seen }),
  pack: (board: string) => call<Pack>('GET', `/boards/${seg(board)}/pack`),
  doubts: (board: string) => call<Doubt[]>('POST', `/boards/${seg(board)}/doubts`, {}),
  buildBoard: (pack: Pack) => call<BoardBuilt>('POST', '/boards/build', { ...pack }),
  compare: (points: Pair[]) => call<Compared>('POST', '/compare', { points }),

  library: () => call<ShelfBoard[]>('GET', '/library'),
  findBoard: (text: string) => call<Found>('POST', '/library/find', { text }),
  spots: (board: string) => call<Spot[]>('GET', `/boards/${seg(board)}/spots`),
  check: (board: string, readings: Taken[], symptoms: string[] = []) => call<Checked>('POST', `/boards/${seg(board)}/check`, { readings, symptoms }),
  readPhoto: (image: string) => call<PhotoRead>('POST', '/library/photo', { image }),
  listen: (board: string, text: string) => call<Heard>('POST', `/boards/${seg(board)}/listen`, { text }),
  askBoard: (board: string, question: Question) => call<Answer>('POST', `/boards/${seg(board)}/ask`, { ...question }),
  mend: (board: string, ask: MendAsk) => call<MendPlan>('POST', `/boards/${seg(board)}/mend`, { ...ask }),
  notes: (board: string, readings: Taken[] = []) => call<Notes>('POST', `/boards/${seg(board)}/notes`, { readings }),

  interview: (id: string, text: string) => call<Interview>('POST', `/cases/${seg(id)}/interview`, { text }),
  theory: (id: string, text: string) => call<Theory>('POST', `/cases/${seg(id)}/theory`, { text }),
  ask: (id: string, text: string) => call<Coach>('POST', `/cases/${seg(id)}/ask`, { text }),
  debrief: (id: string) => call<Debrief>('GET', `/cases/${seg(id)}/debrief`),
}
