import { expect, test } from 'vitest'
import type { CaseView } from '../src/api/types'
import { add, describe, duplicate, fromFile, glimpse, go, layout, markOf, rename, stepOf, trim, twin, type Step, type Thread } from '../src/versions/tree'

let clock = 0
const step = (id: string, mark = id): Omit<Step, 'parent'> => ({
  id, caseId: `case-${id}`, kind: 'clue', label: id, top: 'U1', p: 0.4, clues: 0, mark, at: new Date(1e12 + ++clock * 1000).toISOString(),
})
const start = (): Thread => ({ key: 'k', board: 'b', number: 'SS-1', complaint: '', current: 'a', steps: [{ ...step('a'), parent: null }] })
const place = (t: Thread) => Object.fromEntries(layout(t).cells.map((c) => [c.step.id, [c.col, c.row]]))

test('steps follow each other, and going back makes the next one a named branch', () => {
  let t = add(add(start(), step('b')), step('c'))
  expect(place(t)).toEqual({ a: [0, 0], b: [1, 0], c: [2, 0] })
  t = add(go(t, 'a'), step('d'))
  expect(stepOf(t)?.name).toBe('Branch 1')
  expect(place(t)).toEqual({ a: [0, 0], b: [1, 0], c: [2, 0], d: [1, 1] })
  expect(go(t, 'nowhere')).toBe(t)
})

test('undo and redo find the step that already exists', () => {
  const t = add(add(start(), step('b')), step('c'))
  expect(twin(t, 'b')?.id).toBe('b')
  expect(twin(go(t, 'b'), 'c')?.id).toBe('c')
  expect(twin(t, 'x')).toBeUndefined()
  // A step on another branch is not this one's past.
  expect(twin(add(go(t, 'a'), step('d')), 'c')).toBeUndefined()
})

test('a copy made first does not push the main line off its row', () => {
  let t = duplicate(add(start(), step('b')), 'b', 'copy', 'case-new', 'now')
  expect(stepOf(t)).toMatchObject({ id: 'copy', parent: 'b', caseId: 'case-new', name: 'Branch 1', label: 'Copy of: b', mark: 'b' })
  t = add(go(t, 'b'), step('c'))
  const at = place(t)
  expect(at.copy[1]).not.toBe(at.b[1])
  expect(rename(t, 'copy', '  Try C2  ').steps.find((q) => q.id === 'copy')?.name).toBe('Try C2')
  expect(rename(t, 'copy', ' ').steps.find((q) => q.id === 'copy')?.name).toBe('Branch 1')
})

test('long threads lose their oldest plain steps and stay in one piece', () => {
  let t = start()
  for (let i = 0; i < 60; i++) t = add(t, step(`s${i}`))
  expect(t.steps).toHaveLength(40)
  expect(t.steps[0].id).toBe('a')
  expect(t.steps[1]).toMatchObject({ id: 's21', parent: 'a' })
  expect(layout(t)).toMatchObject({ rows: 1, cols: 40 })
  expect(trim(t, 1).steps.map((q) => q.id)).toEqual(['a', 's59'])
})

test('the corner shows where the person is and what changed last', () => {
  let t = start()
  for (let i = 0; i < 9; i++) t = add(t, step(`s${i}`))
  t = add(go(t, 's1'), step('x'))
  const few = glimpse(layout(t).cells, t.current, 5, 2)
  expect(few.length).toBeLessThanOrEqual(10)
  expect(few.some((c) => c.step.id === 'x')).toBe(true)
  expect(Math.max(...few.map((c) => c.col))).toBeLessThan(5)
})

test('steps are named after what happened', () => {
  const file = (extra: object) => ({ clues: [], fix: null, closed_at: null, ...extra }) as unknown as CaseView
  const clue = { test_id: 'V', value: 3.3, label: 'Voltage: 3.3 V rail', display: '3.30 V' }
  const from = { ...step('a', markOf(file({}))), parent: null }
  expect(describe(file({}))).toEqual({ kind: 'open', label: 'Case opened' })
  expect(describe(file({ clues: [clue] }), from)).toEqual({ kind: 'clue', label: 'Voltage: 3.3 V rail: 3.30 V' })
  expect(describe(file({ fix: { part: 'U1', result: 'waiting' } }), from)).toEqual({ kind: 'swap', label: 'Swapped U1' })
  expect(describe(file({ fix: { part: 'U1', result: 'works' } }), from).label).toBe('Measured again: it works')
  expect(describe(file({ closed_at: 'x' }), from).kind).toBe('closed')
  expect(describe(file({}), { ...from, clues: 2 }).kind).toBe('back')
})

test('only files from this bench are taken in', () => {
  const good = { format: 'second-spark-version', version: 1, board: { id: 'b', name: 'B' }, case_id: 'abcdefgh1' }
  expect(fromFile(JSON.stringify(good))).toMatchObject({ case_id: 'abcdefgh1' })
  for (const bad of ['', 'null', '{}', '[1]', JSON.stringify({ ...good, version: 2 }), JSON.stringify({ ...good, case_id: '../../x y' }), JSON.stringify({ ...good, board: null })]) expect(typeof fromFile(bad)).toBe('string')
})
