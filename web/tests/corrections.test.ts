import { describe, expect, it } from 'vitest'
import type { BoardPlan, BoardView, Spot } from '../src/api/types'
import { corrections, moved, withFilled } from '../src/work/corrections'
import { advance, begin, EMPTY, withReading, workOf } from '../src/work/saved'
import { blank, lineNames, ready, sources } from '../src/workshop/sketch'

const plan: BoardPlan = { ground: 'GND', part: 'J1', net: 'VIN', volts: 5, regulators: [{ ref: 'U1', into: 'VIN', out: '3V3', volts: 3.3 }], jobs: { U1: 'Makes 3.3 V' }, name: 'x' }
const board = { id: 'own-a', name: 'x', parts: [{ ref: 'R1', value: '10k', job: 'Pulls up' }, { ref: 'U1', value: 'LDO', job: 'Makes 3.3 V' }], nets: [{ name: '3V3', label: '3V3 rail' }] } as unknown as BoardView
const spots = [{ id: 'V:3V3', label: 'Voltage: 3V3', unit: 'V', net: '3V3', part: null }] as unknown as Spot[]
const printed = { value: () => '10k', label: () => '3V3 rail' }

describe('correcting a board', () => {
  it('sends only what changed', () => {
    expect(withFilled(plan, board, { kind: 'part', id: 'R1' }, { value: '10k', job: 'Pulls up', healthy: {} })).toEqual(plan)
    expect(withFilled(plan, board, { kind: 'part', id: 'R1' }, { value: '4.7k', healthy: {} }).values).toEqual({ R1: '4.7k' })
    expect(withFilled(plan, board, { kind: 'part', id: 'J1' }, { volts: 9, healthy: {} }).volts).toBe(9)
  })
  it('lists every correction, and each can be undone alone', () => {
    let now = withFilled(plan, board, { kind: 'part', id: 'U1' }, { value: 'XC6206', job: 'Feeds the chip', volts: 3, healthy: {} })
    now = withFilled(now, board, { kind: 'net', id: '3V3' }, { label: 'Logic', healthy: { 'V:3V3': [2.9, 3.1] } })
    const list = corrections(plan, now, printed, spots)
    expect(list.map((c) => c.key)).toEqual(['value U1', 'job U1', 'volts U1', 'label 3V3', 'healthy V:3V3'])
    expect(list[4].now).toBe('2.90 V to 3.10 V')
    const back = list.reduce((p, c) => c.undo(p), now)
    expect(corrections(plan, back, printed, spots)).toEqual([])
    expect(back.jobs).toEqual(plan.jobs)
    expect(corrections(plan, list[2].undo(now), printed, spots).map((c) => c.key)).not.toContain('volts U1')
  })
  it('carries readings and versions to the corrected board', () => {
    const old = advance(begin(board, 'a', '1'), withReading(EMPTY, 'V:3V3', 3.1), 'clue', '3.1', 'b', '2')
    const next = moved({ ...old, tips: { notes: [], source: '' } }, { id: 'own-b', name: 'y' }, 'Corrected R1', 'c', '3')
    expect(next.key).toBe('work/own-b')
    expect(next.steps).toHaveLength(3)
    expect(workOf(next).readings).toEqual([{ id: 'V:3V3', value: 3.1 }])
    expect(next.tips).toBeUndefined()
  })
})

describe('a board written down by hand', () => {
  it('says what is missing first', () => {
    expect(ready(blank)).toContain('Say what it is')
    expect(ready({ ...blank, name: 'a', volts: '230' })).toContain('24')
    expect(ready({ ...blank, name: 'a', makers: [{ key: 1, marking: 'x', into: '5', out: '12' }] })).toContain('less than')
    expect(ready({ ...blank, name: 'a', makers: [{ key: 1, marking: '', into: '5', out: '' }] })).toContain('numbers')
  })
  it('leaves out rows nobody filled in', () => {
    expect(ready({ ...blank, name: ' Lamp ', volts: '5 V' })).toEqual({ name: 'Lamp', plug: 'USB-C', volts: 5, fuse: false, regulators: [{ marking: 'Regulator', into: 5, out: 3.3 }], chips: [], lights: [] })
    expect(sources({ ...blank, volts: '12', makers: [{ key: 1, marking: '', into: '12', out: '5' }, { key: 2, marking: '', into: '5', out: '3.3' }, { key: 3, marking: '', into: '9', out: '5' }] })).toEqual([0, 1, null])
    expect(lineNames(blank)).toEqual(['the input, 5 V', '3.3 V'])
  })
})
