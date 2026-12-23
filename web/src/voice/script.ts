import type { CaseView, Test } from '../api/types'
import { nextMove } from '../case/next'
import { currentTest, percent, type State } from '../case/reducer'

/** Some labels are questions and bring their own mark. */
const stop = (label: string) => (/[.?!]$/.test(label) ? label : `${label}.`)
const nextRow = (file: CaseView) => file.fix?.rows.find((r) => r.after === null)

/** What the coach says out loud right now. It changes only when there is something new to say. */
export function script(s: State): string {
  const { file } = s
  if (!file || s.ending === 'power' || s.ending === 'quiet') return ''
  const v = file.verdict
  if (s.ending === 'docket') {
    return v.state === 'solved' ? `The verdict: ${v.label}, ${percent(v.p)} likely. ${v.reason} Say next to swap it and measure again.` : `No verdict yet. ${v.reason}`
  }
  if (s.ending === 'fix' && file.fix) {
    const { rows, result, part } = file.fix
    const done = rows.filter((r) => r.after !== null).at(-1)
    const last = done ? `${stop(done.label)} It was ${done.before}, now it is ${done.after}. ` : `${part} is swapped. `
    const row = nextRow(file)
    if (row) return `${last}${file.mode === 'repair' ? `Now measure this again: ${stop(row.label)} ${row.how} Tell me what you read.` : `Say next to measure this again: ${stop(row.label)}`}`
    return last + { works: 'The board works again. Say next to close the case.', mixed: 'One reading is still off. Look at the sheet before you close the case.', still_bad: 'That did not help. Say next to go back to the bench.', waiting: '' }[result]
  }
  if (s.ending === 'file') return `The case is closed. ${file.outcome?.lesson ?? ''}`
  const move = nextMove(s)
  if (move.kind === 'wait') return ''
  const top = file.suspects[0]
  const lead = s.step === 'ready' && file.clues.length && move.kind !== 'file' && !file.fix ? `${top.part ?? 'Something not on the list'} leads with ${percent(top.p)}. ` : ''
  const ask = { keep: 'Shall I keep it?', cover: '', probe: 'Say next to do it.', enter: 'Tell me what you read.', verdict: 'Say next to hear it.', file: 'Say next to open it.', retest: 'Say next.', none: '' }[move.kind]
  return `${lead}${move.title} ${move.detail} ${move.kind === 'cover' ? `${file.safety.warnings[0] ?? ''} Say next when you are ready.` : ask}`
}

/** On a real board: the reading the player is asked to take, so a spoken number has somewhere to go. */
export function asked(s: State): Pick<Test, 'id' | 'label' | 'unit' | 'input' | 'choices'> & { again: boolean } | null {
  const file = s.file
  if (!file || file.mode !== 'repair' || file.closed_at) return null
  if (s.ending === 'fix') {
    const row = nextRow(file)
    return row ? { ...row, id: row.test_id, again: true } : null
  }
  const test = !s.ending && nextMove(s).kind === 'enter' ? currentTest(s) : null
  return test && { ...test, again: false }
}

export { nextRow, stop }
