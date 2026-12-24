import { describe, expect, it } from 'vitest'
import { healthyNow, stepNow, toggleTool, toolsToSend } from '../src/repair/mendLogic'
import { EMPTY, begin, advance, workOf } from '../src/work/saved'

describe('the work card', () => {
  it('judges a new reading by the range on the card', () => {
    expect(healthyNow({ healthy: '3.20 V to 3.40 V' }, 3.3)).toBe(true)
    expect(healthyNow({ healthy: '3.20 V to 3.40 V' }, 0)).toBe(false)
    expect(healthyNow({ healthy: 'more than 5.00 kΩ, or OL' }, 2)).toBe(false)
    expect(healthyNow({ healthy: 'more than 5.00 kΩ, or OL' }, null)).toBe(true)
    expect(healthyNow({ healthy: 'less than 2.0 Ω' }, 0.3)).toBe(true)
    expect(healthyNow({ healthy: 'less than 2.0 Ω' }, null)).toBe(false)
    expect(healthyNow({ healthy: '4.90 kΩ to 5.30 kΩ' }, 5100)).toBe(true)
    expect(healthyNow({ healthy: 'none of them' }, 1)).toBeNull()
  })
  it('tells no tools apart from nothing said', () => {
    expect(toolsToSend(null)).toBeUndefined()
    expect(toolsToSend([])).toEqual(['none'])
    expect(toggleTool(toggleTool(null, 'iron'), 'braid')).toEqual(['iron', 'braid'])
    expect(toggleTool(['iron'], 'iron')).toEqual([])
  })
  it('puts the first step that is not ticked in hand', () => {
    const steps = ['off', 'flux', 'fit'].map((id) => ({ id })) as never
    expect(stepNow({ steps }, ['off'])?.id).toBe('flux')
    expect(stepNow({ steps }, ['off', 'flux', 'fit'])).toBeNull()
  })
  it('keeps a finished repair as its own step', () => {
    const t = begin({ id: 'b', name: 'B' }, 'a', '1')
    const fix = { part: 'U1', title: 'Replace U1', done: [], rows: [], works: true, at: '2' }
    const next = advance(t, { ...EMPTY, fixes: [fix] }, 'swap', 'Replace U1: works now', 'b', '2')
    expect(next.steps).toHaveLength(2)
    expect(workOf(next).fixes).toEqual([fix])
  })
})
