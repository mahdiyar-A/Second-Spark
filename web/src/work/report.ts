import type { BoardView, Checked, Spot, Taken } from '../api/types'
import { findPad } from '../board/geometry'
import { mirror, redOf, type Side } from './logic'

export interface Mark { x: number; y: number; text: string; off: boolean }

/** Numbered marks for the drawing. Readings on the same pad share one mark. */
export function marksOn(board: BoardView, view: BoardView, side: Side, spots: Spot[], readings: Taken[], checked: Checked | null): Mark[] {
  const at = new Map<string, Mark>()
  readings.forEach((r, i) => {
    const spot = spots.find((s) => s.id === r.id)
    const red = spot && redOf(spot)
    if (!red || !findPad(view, { part: red.part, pad: red.pad })) return
    const [{ x, y }] = mirror(board, side, [red])
    const key = `${x.toFixed(1)} ${y.toFixed(1)}`
    const old = at.get(key)
    const state = checked?.rows.find((q) => q.id === r.id)?.state
    const off = !!state && state !== 'ok'
    at.set(key, old ? { ...old, text: `${old.text}, ${i + 1}`, off: old.off || off } : { x, y, text: String(i + 1), off })
  })
  return [...at.values()]
}

/** What has been looked at so far, and what has not. */
export function coverage(board: BoardView, spots: Spot[], readings: Taken[]) {
  const done = spots.filter((s) => readings.some((r) => r.id === s.id))
  const rails = board.nets.filter((q) => q.role === 'power' && spots.some((s) => s.net === q.name && !s.part))
  const seen = (net: string, type: Spot['type']) => done.some((s) => s.net === net && s.type === type)
  const parts = [...new Set(done.map((s) => s.part).filter((q) => q !== null))]
  return {
    done: done.length, spots: spots.length, parts,
    railsBoth: rails.filter((q) => seen(q.name, 'voltage') && seen(q.name, 'resistance')).map((q) => q.label),
    railsHalf: rails.filter((q) => seen(q.name, 'voltage') !== seen(q.name, 'resistance')).map((q) => `${q.label} (${seen(q.name, 'voltage') ? 'volts only' : 'ohms only'})`),
    railsNone: rails.filter((q) => !seen(q.name, 'voltage') && !seen(q.name, 'resistance')).map((q) => q.label),
  }
}

/** The style rules the sheet itself uses, so a saved file looks like the print. */
function rulesFor(root: Element): string {
  const names = new Set([root, ...root.querySelectorAll('*')].flatMap((el) => [...el.classList]))
  const wanted = (rule: CSSRule): string => {
    if (rule instanceof CSSStyleRule) return rule.selectorText.includes(':root') || [...names].some((q) => rule.selectorText.includes(`.${CSS.escape(q)}`)) ? rule.cssText : ''
    if (rule instanceof CSSMediaRule) { const inner = [...rule.cssRules].map(wanted).join(''); return inner && `@media ${rule.conditionText}{${inner}}` }
    return ''
  }
  return [...document.styleSheets].flatMap((sheet) => { try { return [...sheet.cssRules].map(wanted) } catch { return [] } }).join('\n')
}

export function asPage(sheet: HTMLElement, title: string): string {
  const copy = sheet.cloneNode(true) as HTMLElement
  copy.querySelectorAll('[data-screen]').forEach((el) => el.remove())
  const defs = document.querySelector('svg[data-defs]')?.outerHTML ?? ''
  const safe = title.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]!)
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>${safe}</title><style>${rulesFor(sheet)}
*{box-sizing:border-box}body{margin:0;padding:24px;background:#dfe5e6;font-family:'Barlow Semi Condensed','Arial Narrow',sans-serif;color:#14212a}@media print{body{padding:0;background:#fff}}</style></head><body>${defs}${copy.outerHTML}</body></html>`
}
