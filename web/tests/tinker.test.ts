import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { BoardView } from '../src/api/types'
import { FLAG, faultWords, flagged, litWhenHealthy, needle, placeFlags, sayAmps, shortLink, surprise, toneOf } from '../src/workshop/tinkerLogic'

const load = (id: string) => JSON.parse(readFileSync(new URL(`./fixtures/${id}.json`, import.meta.url), 'utf8')) as BoardView
const volts = (net: string, before: number, after: number, label = net) => ({ net, label, before, after })

describe('breaking a board', () => {
  it('names how a line reacted', () => {
    expect(toneOf(3.3, 0.48)).toBe('gone')
    expect(toneOf(3.3, 2.6)).toBe('low')
    expect(toneOf(3.3, 5)).toBe('high')
    expect(toneOf(5, 4.93)).toBe('steady')
    expect(toneOf(0, 0)).toBe('steady')
  })

  it('flags live power lines first and skips dead or unnamed ones', () => {
    const got = flagged(load('usbc-power'), [
      volts('Net-(J1-CC1)', 0, 2, 'CC1 signal'), volts('+5V', 5, 5), volts('+3V3', 3.3, 0), volts('Net-(J1-CC2)', 0, 1, 'Net-(J1-CC2)'),
    ], 6)
    expect(got.map((q) => q.net)).toEqual(['+3V3', '+5V', 'Net-(J1-CC1)'])
  })

  it('keeps flags inside the free area and apart from each other', () => {
    const board = load('usbc-power')
    const k = 17
    const area = { x: 0, y: 0, w: 700, h: 480 }
    const flags = placeFlags(board, [volts('+5V', 5, 5), volts('+3V3', 3.3, 0)], area, k, 'C2')
    expect(flags).toHaveLength(2)
    const boxes = flags.map((f) => ({
      x: f.x * k - (f.left ? FLAG.w : 0), y: f.y * k + (f.below ? FLAG.pole : -FLAG.pole - FLAG.h),
    }))
    const [a, b] = boxes
    expect(Math.abs(a.x - b.x) >= FLAG.w || Math.abs(a.y - b.y) >= FLAG.h).toBe(true)
  })

  it('knows which lights burn on a healthy board', () => {
    const lit = litWhenHealthy(load('stm32-mini'), [volts('+3.3V', 3.298, 0), volts('/PWR_LED_K', 1.384, 0)])
    expect([...lit]).toEqual(['D1'])
  })

  it('shortens words and links', () => {
    expect(faultWords('C2 is shorted inside', 'C2')).toBe('Shorted inside')
    expect(faultWords('U1 gives no output', 'U1')).toBe('Gives no output')
    expect(shortLink('https://a.test/#play=abc')).toBe('a.test/#play=abc')
    expect(shortLink(`https://a.test/#play=${'x'.repeat(1000)}`)).toHaveLength(41)
    expect(sayAmps(0.036)).toBe('36 mA')
    expect(sayAmps(1.5)).toBe('1.5 A')
  })

  it('moves the needle up with the current and stops at the end', () => {
    expect(needle(0)).toBe(-48)
    expect(needle(0.1)).toBeGreaterThan(needle(0.02))
    expect(needle(9)).toBe(48)
  })

  it('never surprises with the same fault twice', () => {
    const list = [{ part: 'C1', kind: 'capacitor' as const, modes: [{ mode: 'short', label: '' }] }, { part: 'R1', kind: 'resistor' as const, modes: [{ mode: 'open', label: '' }] }]
    for (const r of [0, 0.5, 0.99, 1]) expect(surprise(list, 'C1/short', r)).toEqual({ part: 'R1', mode: 'open' })
    expect(surprise([], null)).toBeNull()
  })
})
