import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { BoardView, CaseView, Checked, Cite, Spot } from '../src/api/types'
import { cards, face, hasBack, linesOf, litOf, nextSpot, pieces, readTyped, safeUrl, sayValue, search, sideOf, startOrder, unsafe } from '../src/work/logic'
import { coverage, marksOn } from '../src/work/report'
import { advance, answered, begin, carry, EMPTY, unpack, withNote, withReading, workOf } from '../src/work/saved'

const load = (id: string) => JSON.parse(readFileSync(new URL(`./fixtures/${id}.json`, import.meta.url), 'utf8')) as BoardView
const board = load('usbc-power')
const at = (net: string) => { const p = board.parts.find((q) => q.pads.some((k) => k.net === net))!; const k = p.pads.find((q) => q.net === net)!; return { part: p.ref, pad: k.number, x: k.x, y: k.y, lead: 'red' as const, net } }
const spot = (id: string, type: Spot['type'], net: string, more: Partial<Spot> = {}): Spot => ({
  id, type, net, label: id, how: '', powered: type === 'voltage', unit: type === 'voltage' ? 'V' : 'Ω', part: null, value: 1, display: '1', low: 0, high: 2, healthy: '1', why: '', sure: true, weighs: true,
  points: [at(net)] as Spot['points'], ...more,
})
const spots = [spot('v3', 'voltage', '+3V3'), spot('v5', 'voltage', '+5V'), spot('r3', 'resistance', '+3V3'), spot('r5', 'resistance', '+5V')]
const said = (next: string): Checked => ({ rows: [], off: 0, headline: '', suspects: [], next: { id: next, label: '' } })

describe('what to measure next', () => {
  const order = startOrder(spots, board)
  it('looks for shorts with the power off before any volts, the input first', () => expect(order.map((s) => s.id)).toEqual(['r5', 'r3', 'v5', 'v3']))
  it('does not follow the fault finder to a powered reading before the first look for a short', () => {
    expect(nextSpot(order, board, [], said('v3'))?.id).toBe('r5')
    expect(nextSpot(order, board, [{ id: 'r5', value: 9000 }], said('v3'))?.id).toBe('v3')
  })
  it('asks for nothing that needs power once a rail is almost joined to ground', () => {
    const short = [{ id: 'r5', value: 1.2 }]
    expect(unsafe(spots, board, short)?.id).toBe('r5')
    expect(nextSpot(order, board, short, said('v3'))?.id).toBe('r3')
    expect(nextSpot(order, board, [...short, { id: 'r3', value: null }], said('v3'))).toBeNull()
    expect(unsafe(spots, board, [{ id: 'r5', value: null }])).toBeNull()
  })
})

describe('typing a reading', () => {
  const read = (text: string, type: Spot['type']) => { const got = readTyped(text, { type }); return got && 'value' in got ? got.value : undefined }
  it('takes the ways people write values', () => {
    expect(read('4.7k', 'resistance')).toBeCloseTo(4700)
    expect(read('4k7', 'resistance')).toBeCloseTo(4700)
    expect(read('4R7', 'resistance')).toBeCloseTo(4.7)
    expect(read('3v3', 'voltage')).toBeCloseTo(3.3)
    expect(read('OL', 'resistance')).toBeNull()
  })
  it('has no value for words that are not a reading', () => expect(read('hello', 'voltage')).toBeUndefined())
  it('says it back the way a meter would', () => expect([sayValue(null, 'Ω'), sayValue(3.3, 'V'), sayValue(4700, 'Ω'), sayValue(999.7, 'Ω'), sayValue(1.2, 'Ω'), sayValue(2.2e6, 'Ω')]).toEqual(['OL', '3.30 V', '4.70 kΩ', '1.00 kΩ', '1.2 Ω', '2.20 MΩ']))
})

describe('two sides of a board', () => {
  it('leaves a board with nothing behind it as it is', () => { expect(hasBack(board)).toBe(false); expect(face(board, 'front').view).toBe(board) })
  it('mirrors the back, and shows only the pins of what sits on the front', () => {
    const [first, ...rest] = board.parts
    const two = { ...board, parts: [{ ...first, side: 'back' as const, pads: first.pads.map((q) => ({ ...q, side: 'back' as const })) }, ...rest] }
    const { view, bare } = face(two, 'back')
    const seen = view.parts.find((p) => p.ref === first.ref)!
    expect(seen.pads[0].x).toBeCloseTo(board.width - first.pads[0].x)
    expect(seen.bbox[0]).toBeLessThan(seen.bbox[2])
    expect(bare.has(first.ref)).toBe(false)
    expect(view.parts.filter((p) => p.ref !== first.ref).every((p) => bare.has(p.ref) && p.pads.every((q) => q.side === 'both'))).toBe(true)
    expect(face(two, 'front').view.parts.some((p) => p.ref === first.ref)).toBe(false)
    expect(sideOf(two, first.ref)).toBe('back')
  })
})

describe('finding things', () => {
  it('has a card for every part, and puts the exact name first', () => {
    const all = cards(board)
    expect(all.flatMap((g) => g.cards).filter((c) => c.focus.kind === 'part')).toHaveLength(board.parts.length)
    expect(search(all, 'c2')[0].cards[0].name).toBe('C2')
    expect(search(all, 'nothing like it')).toEqual([])
  })
  it('lists the lines of a part, power first and ground last', () => {
    const roles = linesOf(board, spots, 'U1').map((q) => q.role)
    expect(roles[0]).toBe('power')
    expect(roles.at(-1)).toBe('ground')
  })
})

describe('answers', () => {
  const cite = (n: number, more: Partial<Cite> = {}): Cite => ({ n, kind: 'part', label: '', detail: '', url: '', parts: [], nets: [], ...more })
  it('turns marks into stamps and drops the ones that point at nothing', () => {
    const one = cite(1)
    expect(pieces('U1 is hot [1]. So is C2 [1, 9].', [one])).toEqual(['U1 is hot', one, '. So is C2', one, '.'])
  })
  it('lights only what is on this board, and links only to web addresses', () => {
    expect(litOf(board, cite(1, { parts: ['U1', 'U99'] }))).toEqual({ parts: ['U1'], nets: [] })
    expect(litOf(board, cite(1, { parts: ['U99'] }))).toBeNull()
    expect(safeUrl('javascript:alert(1)')).toBeUndefined()
    expect(safeUrl('https://example.com')).toBe('https://example.com')
  })
})

describe('the thread of work', () => {
  const start = begin(board, 'a', '')
  const one = advance(start, withReading(EMPTY, 'r5', 9000), 'clue', 'one', 'b', '')
  it('adds a step for a change, and goes back when the change is undone', () => {
    expect(one.steps).toHaveLength(2)
    const undone = advance(one, EMPTY, 'clue', 'undone', 'c', '')
    expect([undone.current, undone.steps.length]).toEqual(['a', 2])
  })
  it('branches when something else is measured from an older step', () => {
    const other = advance({ ...one, current: 'a' }, withReading(EMPTY, 'r3', 5), 'clue', 'other', 'c', '')
    expect(other.steps.find((q) => q.id === 'c')?.parent).toBe('a')
    expect(other.steps).toHaveLength(3)
  })
  it('keeps an answer on the step it was asked on', () => {
    const told = answered(one, { q: 'Why', part: null, net: null, at: '', answer: { text: '', source: '', cites: [], steps: [], follow: [], blocked: [] } })
    expect(told.steps).toHaveLength(2)
    expect(workOf(told).questions).toHaveLength(1)
  })
  it('replaces a reading or a note instead of keeping two', () => {
    expect(withReading(withReading(EMPTY, 'r5', 1), 'r5', null).readings).toEqual([{ id: 'r5', value: null }])
    expect(withNote(withNote(EMPTY, 'U1', 'hot'), 'U1', ' ').notes).toEqual([])
  })
  it('brings readings home from the step by step diagnosis, once, and only to their own board', () => {
    const file = { mode: 'repair', board: board.id, clues: [{ test_id: 'r5', value: 2 }, { test_id: 'gone', value: 3 }, { test_id: 'S:x', value: 'yes' }] } as unknown as CaseView
    carry(file)
    expect(unpack(board.id, EMPTY, spots)?.readings).toEqual([{ id: 'r5', value: 2 }])
    expect(unpack(board.id, EMPTY, spots)).toBeNull()
    carry(file)
    expect(unpack('other', EMPTY, spots)).toBeNull()
  })
})

describe('the report', () => {
  const taken = [{ id: 'r5', value: 1 }, { id: 'v5', value: 5 }, { id: 'r3', value: 9000 }]
  it('says which rails were measured in full, in part and not at all', () => {
    const got = coverage(board, spots, taken)
    expect(got.done).toBe(3)
    expect(got.railsBoth).toHaveLength(1)
    expect(got.railsHalf[0]).toContain('ohms only')
    expect(coverage(board, spots, []).railsNone).toHaveLength(2)
  })
  it('shares one mark between readings on the same pad', () => expect(marksOn(board, board, 'front', spots, taken, null).map((m) => m.text)).toEqual(['1, 2', '3']))
})
