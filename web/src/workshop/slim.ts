/** What a board file carries that nobody needs to find a fault: poured copper outlines, 3D models, pictures, fonts and ids. */
const BULKY = new Set(['filled_polygon', 'fill_segments', 'model', 'embedded_files', 'image', 'effects', 'uuid', 'tstamp'])

export const MOST_BYTES = 4_000_000

const QUOTE = 34, OPEN = 40, CLOSE = 41, ESCAPE = 92
const space = (c: number) => c === 32 || (c >= 9 && c <= 13)

/** The place just after the closing quote of the string that opens at `at`. */
function pastString(text: string, at: number): number {
  for (let i = at + 1; i < text.length; i++) {
    const c = text.charCodeAt(i)
    if (c === ESCAPE) i++
    else if (c === QUOTE) return i + 1
  }
  return text.length
}

/** The place just after the bracket that closes the one at `at`, or -1 if the file ends first. */
function pastNode(text: string, at: number): number {
  let depth = 0
  for (let i = at; i < text.length; i++) {
    const c = text.charCodeAt(i)
    if (c === QUOTE) i = pastString(text, i) - 1
    else if (c === OPEN) depth++
    else if (c === CLOSE && --depth === 0) return i + 1
  }
  return -1
}

/** Leaves out whole bulky blocks and the indenting. Text in quotes is never touched. */
export function slim(text: string): string {
  const kept: string[] = []
  let from = 0
  let i = 0
  while (i < text.length) {
    const c = text.charCodeAt(i)
    if (c === QUOTE) {
      i = pastString(text, i)
    } else if (c === OPEN) {
      let a = i + 1
      while (space(text.charCodeAt(a))) a++
      let b = a
      while (b < text.length && !space(text.charCodeAt(b)) && ![OPEN, CLOSE, QUOTE].includes(text.charCodeAt(b))) b++
      const end = BULKY.has(text.slice(a, b)) ? pastNode(text, i) : 0
      if (end > 0) {
        kept.push(text.slice(from, i))
        from = i = end
      } else i = b
    } else if (space(c)) {
      let b = i + 1
      while (space(text.charCodeAt(b))) b++
      if (b > i + 1) {
        kept.push(text.slice(from, i), ' ')
        from = b
      }
      i = b
    } else i++
  }
  kept.push(text.slice(from))
  return kept.join('')
}

/** Why this file cannot be a board, in words a person can act on. Null means it looks right. */
export function wrongFile(name: string, start: string): string | null {
  if (/^\s*\(\s*kicad_pcb\b/.test(start)) return null
  const end = /\.([a-z0-9_]+)$/i.exec(name)?.[1].toLowerCase() ?? ''
  if (end === 'kicad_sch' || end === 'sch') return 'That is the schematic, the drawing of the circuit. The board itself is in the file next to it that ends in .kicad_pcb.'
  if (end === 'kicad_pro' || end === 'pro') return 'That is the project file. The board is in the file next to it that ends in .kicad_pcb.'
  if (/^(png|jpe?g|webp|heic|gif|bmp|pdf|svg)$/.test(end)) return 'That is a picture. A picture cannot show which pins are joined, so the bench needs the design file that ends in .kicad_pcb.'
  if (/^(zip|rar|7z|gz)$/.test(end)) return 'That is a packed folder. Unpack it first, then look for the file that ends in .kicad_pcb.'
  if (/^(brd|pcbdoc|json|epro)$/.test(end)) return 'That is from another board program. Open it in KiCad, which is free, save it there, and bring the .kicad_pcb file.'
  if (/^(gbr|gtl|gbl|gko|drl|gm1)$/.test(end)) return 'That is a file for the factory. It shows copper, but not which part is which. Look for the file that ends in .kicad_pcb.'
  return 'This does not look like a KiCad board. Its name should end in .kicad_pcb.'
}
