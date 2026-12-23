import type {
  BoardCard, BoardView, CaseView, Challenge, ClosedCase, Coach, NewCase, Parsed, Reading, Value,
} from './types'

/** `status` 0 means the server could not be reached at all. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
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

const seg = encodeURIComponent

export const api = {
  boards: () => call<BoardCard[]>('GET', '/boards'),
  board: (id: string) => call<BoardView>('GET', `/boards/${seg(id)}`),
  open: (body: NewCase) => call<CaseView>('POST', '/cases', body),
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
}
