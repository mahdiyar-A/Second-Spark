import { describe, expect, it } from 'vitest'
import type { PartKind } from '../src/api/types'
import { divide, half, partPaths, search, step, type Lot } from '../src/hall/shelf'

const lot = (id: string, more: Partial<Lot> = {}): Lot => ({
  id, name: id, maker: 'Kit Works', kind: 'Development board', chip: '', blurb: '', mask: 'green', parts: 1, nets: 1, width: 30, height: 20,
  volts: 5, rails: [], licence: 'MIT', url: '', checked: 'auto', suspects: 1, art: { outline: [], parts: [] }, ...more,
})
const shelf = [
  lot('USB-C power board', { kind: 'Power board' }), lot('STM32 mini controller', { chip: 'STM32F103', maker: 'Micah Pinto' }),
  lot('Uno-style board', { chip: 'ATmega328P' }), lot('My lamp', { mine: true, maker: 'You' }),
]
const names = (list: Lot[]) => list.map((b) => b.name)

describe('typing on the search line', () => {
  it('finds a board by name, maker, chip or kind, however it is spelled', () => {
    expect(names(search(shelf, 'usbc'))).toEqual(['USB-C power board'])
    expect(names(search(shelf, 'atmega'))).toEqual(['Uno-style board'])
    expect(names(search(shelf, 'pinto stm'))).toEqual(['STM32 mini controller'])
    expect(names(search(shelf, 'POWER'))).toEqual(['USB-C power board'])
    expect(search(shelf, '  ')).toHaveLength(4)
  })
  it('puts a name before a board that only shares its kind', () => {
    expect(names(search([lot('Relay', { kind: 'Uno shield' }), ...shelf], 'uno'))[0]).toBe('Uno-style board')
  })
  it('finds nothing rather than something else', () => expect(search(shelf, 'toaster')).toEqual([]))
})

describe('the divisions of the drawer', () => {
  it('keep the person’s own boards first', () => {
    expect(divide(shelf, 'kind').map((g) => [g.name, g.lots.length])).toEqual([['Yours', 1], ['Development boards', 2], ['Power boards', 1]])
  })
  it('put makers with one board together', () => {
    const more = [...shelf, lot('Buck', { maker: 'Jo Kade' })]
    expect(divide(more, 'maker').map((g) => g.name)).toEqual(['Yours', 'Kit Works', 'One board each'])
  })
})

it('moves along a row, and up and down in the same column', () => {
  // Two rows of boards that stand on their feet, each of another height.
  const boxes = [[0, 10, 40], [50, 30, 20], [100, 0, 50], [0, 80, 20], [90, 60, 40]].map(([x, y, h]) => ({ x, y, w: 40, h }))
  expect(step(boxes, 0, 'ArrowRight')).toBe(1)
  expect(step(boxes, 4, 'ArrowRight')).toBe(-1)
  expect(step(boxes, 2, 'ArrowDown')).toBe(4)
  expect(step(boxes, 3, 'ArrowUp')).toBe(0)
  expect(step(boxes, 1, 'ArrowUp')).toBe(-1)
  expect(step(boxes, 1, 'End')).toBe(4)
})

it('draws one path for each colour, the large parts first', () => {
  const parts: [number, number, number, number, PartKind][] = [[1, 1, 2, 2, 'chip'], [0, 0, 9, 9, 'regulator'], [3, 3, 4, 4, 'capacitor']]
  expect(partPaths(parts)).toEqual([['chip', 'M0 0H9V9H0zM1 1H2V2H1z'], ['tan', 'M3 3H4V4H3z']])
})

it('draws only very large boards at half size', () => {
  expect(half({ width: 68.6, height: 53.4 })).toBe(false)
  expect(half({ width: 285, height: 95 })).toBe(true)
})
