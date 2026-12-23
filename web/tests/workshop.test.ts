import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { slim, wrongFile } from '../src/workshop/slim'
import { example, readSpot, restore, suggested, toPair } from '../src/workshop/spots'

describe('slimming a board file', () => {
  it('leaves out bulky blocks and keeps the rest', () => {
    expect(slim('(kicad_pcb (zone (net 1) (filled_polygon (pts (xy 1 2)))) (model "a.wrl" (at 0 0)) (net 1 "GND"))'))
      .toBe('(kicad_pcb (zone (net 1) )  (net 1 "GND"))')
  })
  it('is not fooled by brackets, quotes and escapes in text', () => {
    expect(slim('(a (property "V" "5) \\" (model x)") (image (data "ab)\\")c")) (b "\\\\"))')).toBe('(a (property "V" "5) \\" (model x)")  (b "\\\\"))')
  })
  it('does not confuse longer names, and never cuts text in quotes', () => {
    expect(slim('(a (modeling 1)\n\t\t(b "two  spaces\n  here"))')).toBe('(a (modeling 1) (b "two  spaces\n  here"))')
  })
  it('leaves a broken file for the server to explain', () => {
    expect(slim('(a (model (b')).toBe('(a (model (b')
    expect(slim('(a "never closed')).toBe('(a "never closed')
  })
  it('handles a real board, and a very large one quickly', () => {
    const real = readFileSync(new URL('../../boards/usbc-power/board.kicad_pcb', import.meta.url), 'utf8')
    const small = slim(real)
    expect(small.length).toBeLessThan(60_000)
    expect(small.match(/\(footprint /g)).toEqual(real.match(/\(footprint /g))
    const huge = `(kicad_pcb ${'(filled_polygon (pts (xy 1.234 5.678) (xy 2 "a)b")))\n\t\t(segment (start 1 2))'.repeat(200_000)})`
    const began = performance.now()
    expect(slim(huge).length).toBeLessThan(huge.length / 2)
    expect(performance.now() - began).toBeLessThan(3000)
  })
  it('explains the wrong file', () => {
    expect(wrongFile('x.kicad_pcb', '\n(kicad_pcb (version 1)')).toBeNull()
    expect(wrongFile('x.kicad_sch', '(kicad_sch')).toContain('schematic')
    expect(wrongFile('x.JPG', '....')).toContain('picture')
    expect(wrongFile('x', '')).toContain('.kicad_pcb')
  })
})

describe('comparing two boards', () => {
  it('reads what a person types', () => {
    expect(readSpot('', 'ohms')).toBeUndefined()
    expect(readSpot('4.7k', 'ohms')).toEqual({ value: 4700 })
    expect(readSpot('ol', 'diode')).toEqual({ value: null })
    expect(readSpot('OL', 'volts')).toHaveProperty('problem')
    expect(readSpot('-0.4', 'diode')).toHaveProperty('problem')
    expect(readSpot('9', 'diode')).toHaveProperty('problem')
    expect(readSpot('soon', 'volts')).toHaveProperty('problem')
  })
  it('sends only finished lines', () => {
    expect(suggested().map(toPair)).toEqual([null, null, null, null, null])
    expect(example().map(toPair)[2]).toEqual({ name: 'Big capacitor 2, plus side', kind: 'ohms', good: 4700, bad: 1.2 })
  })
  it('restores saved lines and survives nonsense', () => {
    expect(restore(JSON.stringify(example()))).toEqual(example())
    for (const bad of [null, '', '{}', '[null, 3]', '[{"id":"a"}]']) expect(restore(bad)).toEqual(suggested())
  })
})
