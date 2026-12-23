import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { BoardView, CaseView, Test } from '../src/api/types'
import { chipFrame, joinOutline, marking, nearestPad, placeLabels } from '../src/board/geometry'
import { planPower, supplyPart } from '../src/board/power'
import { nextMove } from '../src/case/next'
import { initial, moverOf, percent, reducer, type State } from '../src/case/reducer'
import { route45 } from '../src/clues/route'
import { readEntry } from '../src/meter/entry'
import { matchTest } from '../src/meter/match'
import { segmentsOf, toLcd } from '../src/meter/segments'

const load = (id: string) => JSON.parse(readFileSync(new URL(`./fixtures/${id}.json`, import.meta.url), 'utf8')) as BoardView
const boards = ['usbc-power', 'stm32-mini', 'stm32-breakout'].map(load)
const usbc = boards[0]

const test = (over: Partial<Test>): Test => ({
  id: 'V:+5V', type: 'voltage', label: 'Voltage: 5 V', how: '', powered: true, cost: 1, gain: 1, unit: 'V', input: 'number', choices: [],
  healthy: '4.75 V to 5.25 V', why: '', predictions: [],
  points: [{ part: 'C1', pad: '1', net: '+5V', x: 0, y: 0, lead: 'red' }, { part: 'C1', pad: '2', net: 'GND', x: 0, y: 0, lead: 'black' }],
  ...over,
})
const file = (over: Partial<CaseView> = {}): CaseView => ({
  id: 'a', number: 'SS-0001', board: 'usbc-power', mode: 'practice', simulated: true, opened_at: '', closed_at: null, complaint: '', symptoms: [],
  clues: [], suspects: [], next: [test({})], tests: [test({})], verdict: { state: 'open', part: null, mode: null, label: '', p: 0, reason: '', remaining: [] },
  coach: { text: '', source: 'rule-based', blocked: [] }, safety: { confirmed: false, warnings: [] }, outcome: null, fix: null, planted: false, ...over,
})
const at = (over: Partial<State>): State => ({ ...initial, scene: 'case', board: usbc, file: file(), ...over })

describe('meter', () => {
  it('splits readings into digits, point and unit', () => {
    expect(toLcd('3.28 V')).toMatchObject({ unit: 'V', digits: [{ ch: ' ' }, { ch: '3', point: true }, { ch: '2' }, { ch: '8' }] })
    expect(toLcd('12.4 kΩ')).toMatchObject({ unit: 'kΩ', digits: [{ ch: ' ' }, { ch: '1' }, { ch: '2', point: true }, { ch: '4' }] })
    expect(toLcd('-0.11 V')?.minus).toBe(true)
    expect(toLcd('OL')?.digits.map((d) => d.ch).join('')).toBe(' OL ')
    expect(toLcd('Yes')).toBeNull()
  })
  it('lights the right segments', () => {
    expect(segmentsOf('1')).toBe('bc')
    expect(segmentsOf('8')).toHaveLength(7)
  })
  it('reads typed values and refuses the wrong unit', () => {
    expect(readEntry('3,28', 'V')).toBe(3.28)
    expect(readEntry('4.7k', 'Ω')).toBe(4700)
    expect(readEntry('120 mV', 'V')).toBeCloseTo(0.12)
    expect(readEntry('OL', 'Ω')).toBeNull()
    expect(readEntry('5 V', 'Ω')).toBeUndefined()
    expect(readEntry('about three volts', 'V')).toBeUndefined()
  })
})

describe('probing by hand', () => {
  const c1 = (pad: string) => ({ part: 'C1', pad })
  it('accepts any pad on the same nets', () => {
    expect(matchTest([test({})], usbc, 'voltage', { part: 'U1', pad: '1' }, { part: 'C3', pad: '2' })?.swapped).toBe(false)
  })
  it('notices swapped leads, the wrong dial and unrelated pads', () => {
    expect(matchTest([test({})], usbc, 'voltage', c1('2'), c1('1'))?.swapped).toBe(true)
    expect(matchTest([test({})], usbc, 'resistance', c1('1'), c1('2'))).toBeNull()
    expect(matchTest([test({})], usbc, 'voltage', { part: 'J2', pad: '2' }, c1('2'))).toBeNull()
  })
  it('needs the exact pads when both are on one net', () => {
    const joint = test({ id: 'C:J1', type: 'continuity', points: [
      { part: 'J1', pad: 'A4', net: '+5V', x: 0, y: 0, lead: 'red' }, { part: 'C1', pad: '1', net: '+5V', x: 0, y: 0, lead: 'black' }] })
    expect(matchTest([joint], usbc, 'continuity', { part: 'J1', pad: 'A4' }, c1('1'))).not.toBeNull()
    expect(matchTest([joint], usbc, 'continuity', { part: 'U1', pad: '1' }, c1('1'))).toBeNull()
  })
  it('finds the pad under a dropped probe', () => {
    expect(nearestPad(usbc, 16.9, 13, 1)).toMatchObject({ part: 'C1', pad: '1' })
    expect(nearestPad(usbc, 2, 23, 1)).toBeNull()
  })
})

describe('board drawing', () => {
  it('joins outline pieces into one closed loop', () => {
    for (const b of boards) expect(joinOutline(b.outline).match(/M/g)).toHaveLength(1)
  })
  it('keeps every chip body inside its pads', () => {
    for (const b of boards) for (const p of b.parts.filter((q) => q.kind === 'chip' || q.kind === 'regulator')) {
      const { body } = chipFrame(p)
      expect(body.w).toBeGreaterThan(1)
      expect(body.h).toBeGreaterThan(1)
      expect(body.x).toBeGreaterThanOrEqual(p.bbox[0])
    }
  })
  it('finds room for nearly every reference without overlap', () => {
    for (const b of boards) expect(placeLabels(b).size).toBeGreaterThanOrEqual(b.parts.length - 1)
  })
  it('prints resistor codes', () => {
    expect(['5.1k', '1k5', '10k', '120R', '4R7'].map((v) => marking('resistor', v))).toEqual(['512', '152', '103', '121', '4R7'])
  })
})

describe('current on power-up', () => {
  it.each(boards)('starts at the supply of $id and reaches the regulated side after the regulator', (b) => {
    const plan = planPower(b)
    const when = (ref: string) => plan.wakes.find((w) => w.ref === ref)!.at
    const reg = b.parts.find((p) => p.kind === 'regulator')!.ref
    expect(plan.wakes[0]).toEqual({ ref: supplyPart(b)!.ref, at: 0 })
    expect(when(reg)).toBeGreaterThan(0)
    expect(when('C2')).toBeGreaterThan(when(reg))
    expect(plan.flows.every((f) => Number.isFinite(f.at) && f.at >= 0)).toBe(true)
  })
})

describe('copper trace', () => {
  it.each([[[0, 0], [100, 40]], [[0, 0], [-30, 90]], [[5, 5], [5, 60]], [[0, 0], [50, 50]]] as const)('only turns by 45 degrees from %j to %j', (a, b) => {
    const points = route45([...a], [...b])
    expect(points[0]).toEqual(a)
    expect(points.at(-1)).toEqual(b)
    points.slice(1).forEach(([x, y], i) => {
      const [dx, dy] = [Math.abs(x - points[i][0]), Math.abs(y - points[i][1])]
      expect(dx < 0.01 || dy < 0.01 || Math.abs(dx - dy) < 0.01).toBe(true)
    })
  })
})

describe('the one next step', () => {
  it('asks for the cover before a powered test, then the probe, then the clue', () => {
    expect(nextMove(at({})).kind).toBe('cover')
    const safe = file({ safety: { confirmed: true, warnings: [] } })
    expect(nextMove(at({ file: safe })).kind).toBe('probe')
    const read = { test_id: 'V:+5V', value: 0.1, unit: 'V', display: '0.10 V' }
    expect(nextMove(at({ file: safe, step: 'read', reading: read }))).toMatchObject({ kind: 'keep', title: 'Voltage: 5 V: 0.10 V.' })
  })
  it('goes to the verdict when solved or out of tests', () => {
    expect(nextMove(at({ file: file({ verdict: { ...file().verdict, state: 'solved' } }) })).kind).toBe('verdict')
    expect(nextMove(at({ file: file({ tests: [], next: [] }) })).kind).toBe('verdict')
  })
})

describe('reducer', () => {
  it('turns the dial and the supply to match the test', () => {
    const s = reducer(at({}), { type: 'fly', test: test({ type: 'resistance', powered: false }) })
    expect(s).toMatchObject({ step: 'flying', dial: 'resistance', supplyOn: false, probes: { red: { part: 'C1', pad: '1' } } })
  })
  it('clears the reading once kept and follows the newest clue', () => {
    const clue = { id: 'k', test_id: 'x', type: 'voltage', label: 'L', value: 1, unit: 'V', display: '1.00 V', healthy: '', ok: false, at: '',
      moves: [{ part: 'U1', before: 0.2, after: 0.7 }, { part: 'C1', before: 0.2, after: 0.05 }] } as const
    const s = reducer(at({ step: 'saving' }), { type: 'logged', file: file({ clues: [{ ...clue, moves: [...clue.moves] }] }) })
    expect(s).toMatchObject({ step: 'ready', reading: null, clue: 'k' })
    expect(moverOf(s.file!, 'k')).toBe('U1')
  })
  it('only sparks for a correct practice verdict', () => {
    const outcome = { accepted: true, correct: true, truth: null, lesson: '', tests_used: 1, planner_tests: 1 }
    expect(reducer(at({}), { type: 'closed', file: file({ outcome }) }).ending).toBe('power')
    expect(reducer(at({}), { type: 'closed', file: file({ outcome: { ...outcome, correct: false } }) }).ending).toBe('quiet')
    expect(reducer(at({}), { type: 'closed', file: file({ simulated: false, outcome: { ...outcome, correct: null } }) }).ending).toBe('quiet')
  })
  it('never rounds doubt away', () => {
    expect([0, 0.004, 0.5, 0.996, 1].map(percent)).toEqual(['0%', 'under 1%', '50%', 'over 99%', '100%'])
  })
})
