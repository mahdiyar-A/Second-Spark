/** Reads what a person types off their own meter. `undefined` means it is not a plain reading. */
export function readEntry(text: string, unit: string): number | null | undefined {
  const t = text.trim().replace(',', '.')
  if (/^(ol|o\.l\.?|open|over ?load|1\.?_*)$/i.test(t) && !/^1/.test(t)) return null
  const m = /^([-+]?\d*\.?\d+)\s*(m|k|K|M)?\s*(v|volts?|ohms?|Ω|r)?$/i.exec(t)
  if (!m) return undefined
  const said = m[3] ? (/^v/i.test(m[3]) ? 'V' : 'Ω') : unit
  if (said !== unit) return undefined
  const scale = m[2] === 'm' ? 1e-3 : m[2] === 'M' ? 1e6 : m[2] ? 1e3 : 1
  return Number(m[1]) * scale
}
