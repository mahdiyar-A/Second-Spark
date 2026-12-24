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

export const isKicad = (text: string) => /^\uFEFF?\s*\(\s*kicad_pcb\b/.test(text)

/** Only KiCad files carry bulk that can be left out without reading them. Everything else goes as it is. */
export const prepare = (text: string) => (isKicad(text) ? slim(text) : text)

export const TAKES = '.kicad_pcb,.brd,.json,.ipc,.d356,.356,.net,.bvr,.txt'
const NO_FILE = 'If you cannot find one, take “I only have the board” instead.'

/** Why this file cannot be a board, in words a person can act on. Null means the bench can try to read it. */
export function wrongFile(name: string, start: string): string | null {
  if (isKicad(start) || /<eagle\b|BVRAW_FORMAT_1|str_length:|^P {2}(JOB|UNITS|CODE)|^3[0-9]7.{29,40}A\d\dX/m.test(start)) return null
  const end = /\.([a-z0-9_]+)$/i.exec(name)?.[1].toLowerCase() ?? ''
  if (end === 'kicad_sch' || end === 'sch' || end === 'schdoc') return 'That is the schematic, the drawing of the circuit. The board itself is in another file next to it, like one that ends in .kicad_pcb or .brd.'
  if (end === 'kicad_pro' || end === 'pro') return 'That is the project file. The board is in the file next to it that ends in .kicad_pcb.'
  if (/^(png|jpe?g|webp|heic|gif|bmp|svg)$/.test(end)) return `That is a picture. A picture cannot show which pins are joined, so the bench cannot work out the readings from it. ${NO_FILE}`
  if (end === 'pdf' || start.startsWith('%PDF')) return `That is a PDF. People can read the circuit in it, but the connections are only lines on a page. ${NO_FILE}`
  if (/^(zip|rar|7z|gz)$/.test(end) || start.startsWith('PK\u0003\u0004')) return 'That is a packed folder. Unpack it first, then bring the file inside that ends in .kicad_pcb, .brd, .json, .ipc or .d356.'
  if (end === 'pcbdoc') return 'That is Altium’s own file, which only Altium can read. In Altium, export an IPC-D-356 netlist from the fabrication outputs and bring that.'
  if (/^(epro|eprj)$/.test(end)) return 'That is an EasyEDA Pro project. In EasyEDA Pro, export the board as an IPC-D-356 netlist and bring that.'
  if (/^(gbr|gtl|gbl|gts|gbs|gto|gbo|gtp|gbp|gko|gm1|drl|xln)$/.test(end) || /%FS[LT]A|%MO(MM|IN)\*%/.test(start)) return 'That is a Gerber file for the factory. It holds the shape of the copper, but not the names of the parts. Ask for the board file itself, or an IPC-D-356 netlist.'
  if (/^(brd|json|ipc|d356|356|net|bvr|txt|cad)$/.test(end)) return null // the server looks inside
  return 'This does not look like a board file. The bench reads .kicad_pcb, Eagle .brd, EasyEDA .json, IPC-D-356 netlists and boardview files.'
}
