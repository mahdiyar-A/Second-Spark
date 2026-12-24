import type { BoardView, CaseView, Theory } from '../api/types'

/** What was said so far, kept until the page is closed so a sheet can be put away and picked up again. */
export interface Line { id: number; who: 'you' | 'them'; text: string; source?: string; note?: string; blocked?: { text: string; reasons: string[] }[] }

const books = new Map<string, Line[]>()
export const book = (sheet: string, key: string) => books.get(`${sheet} ${key}`) ?? []
export const write = (sheet: string, key: string, lines: Line[]) => { books.set(`${sheet} ${key}`, lines.slice(-24)) }

/** Some answers are looked up or worked out rather than written, and say so themselves. */
export const writtenBy = (source: string) => (source === 'rule-based' ? 'written by fixed rules' : /^(looked up|worked out|fixed safety)/.test(source) ? source : `written by ${source.replace(/, then checked$/, '')}, then checked`)

const QUESTIONS: Record<string, string> = {
  dark: 'Does the power light come on?', no_run: 'Does your program start?', no_usb: 'Does your computer see it?', no_sensor: 'Does the sensor answer?',
  no_blue: 'Does the blue light ever blink?', no_power: 'Does what you plug in get power?', no_header: 'Does what you plug in get power?',
  one_way: 'Is it different with the plug turned over?', hot: 'Did anything get hot or smell odd?',
}

/** Questions that can still teach something: not the complaint itself, and not what is already a clue. */
export function questions(board: BoardView, file: CaseView): string[] {
  const known = new Set([...file.symptoms.map((q) => q.id), ...file.clues.map((c) => c.test_id.replace(/^S:/, ''))])
  return board.symptoms.filter((q) => !known.has(q.id) && QUESTIONS[q.id]).map((q) => QUESTIONS[q.id]).slice(0, 4)
}

/** Says what a new observation changed, in words. */
export function moved(file: CaseView, percent: (p: number) => string): string {
  const best = [...(file.clues.at(-1)?.moves ?? [])].sort((a, b) => Math.abs(b.after - b.before) - Math.abs(a.after - a.before))[0]
  if (!best || Math.abs(best.after - best.before) < 0.005) return 'Noted. It changed little.'
  return `Noted. ${best.part ?? 'Something else'} went from ${percent(best.before)} to ${percent(best.after)}.`
}

export const STAMPS: Record<Theory['state'], string> = { fits: 'Holds up', shaky: 'Weak', contradicted: 'Contradicted', unread: 'Not clear yet' }
