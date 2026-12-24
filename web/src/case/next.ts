import type { Test } from '../api/types'
import { isProbed } from '../meter/match'
import { currentTest, percent, type State } from './reducer'

export interface NextMove {
  kind: 'wait' | 'cover' | 'probe' | 'enter' | 'keep' | 'verdict' | 'file' | 'retest' | 'none'
  title: string
  detail: string
  button: string | null
  test: Test | null
}

const verbs: Record<Test['type'], string> = {
  voltage: 'Probe here', resistance: 'Probe here', continuity: 'Probe here', diode: 'Probe here',
  visual: 'Take a look', heat: 'Check for heat', lift: 'Lift the part',
}

/** The single thing to do now. Everything on the bench that says "next" reads it from here. */
export function nextMove(s: State): NextMove {
  const file = s.file
  const blank = { button: null, test: null, detail: '' }
  if (!file) return { kind: 'none', title: '', ...blank }
  if (s.ending === 'power') {
    return { kind: 'wait', ...blank, title: `A new ${file.outcome?.truth?.part ?? 'part'} is fitted. Switching on.`, detail: 'Watch the current find its way through the board.' }
  }
  if (file.closed_at) {
    return { kind: 'file', title: 'This case is closed.', detail: 'The case file has every reading and the cause.', button: 'Open the case file', test: null }
  }
  const test = currentTest(s)
  if (s.step === 'flying' || s.step === 'measuring') {
    const probed = test && isProbed(test.type)
    return { kind: 'wait', ...blank, test, title: s.step === 'flying' && probed ? 'Probes on the way.' : 'Hold still. Reading.', detail: test?.label ?? '' }
  }
  if (s.step === 'saving') return { kind: 'wait', ...blank, test, title: 'Weighing it against every part.' }
  if (s.step === 'read' && s.reading) {
    return {
      kind: 'keep', test, button: 'Keep this reading',
      title: answer(test, showReading(test, s.reading.display)),
      detail: !test ? '' : s.reading.value === null ? `OL means no path at all. A healthy board reads ${test.healthy}.` : test.input === 'choice' ? `On a healthy board: ${test.healthy}.` : `A healthy board reads ${test.healthy}.`,
    }
  }
  if (file.fix && file.fix.result !== 'still_bad') {
    const waiting = file.fix.result === 'waiting'
    return {
      kind: 'retest', test: null, button: waiting ? 'Measure it again' : 'See the result',
      title: waiting ? `${file.fix.part} is swapped. Did it help?` : `The board works again with a new ${file.fix.part}.`,
      detail: waiting ? 'Take the bad readings once more. Only the meter can say.' : 'Close the case, or keep looking around.',
    }
  }
  const v = file.verdict
  if (v.state === 'solved') {
    return { kind: 'verdict', test: null, button: 'See the result', title: 'You have enough to name the part.', detail: `${v.label}: ${percent(v.p)}.` }
  }
  if (v.state === 'not_solved' || !test) {
    return { kind: 'verdict', test: null, button: 'See what is known', title: 'No test left would settle it.', detail: 'See what is known and what is still open.' }
  }
  // A line that is almost joined to ground is never given full power. Only a heat check with the current held low is left.
  const short = file.clues.find((c) => c.type === 'resistance' && c.label.includes('to ground') && typeof c.value === 'number' && c.value < 10 && !c.ok)
  if (test.powered && short && !file.safety.confirmed) {
    return { kind: 'cover', test, button: 'Lift the cover', title: 'Set the supply to a low current first.', detail: 'There is a short, so never give it full power. Read the warning on the supply first.' }
  }
  if (test.powered && !file.safety.confirmed) {
    return {
      kind: 'cover', test, button: 'Lift the cover', title: 'Switch the bench supply on.',
      detail: 'The next test needs power. Read the warning on the supply first.',
    }
  }
  if (file.mode === 'repair') {
    return { kind: 'enter', test, button: null, title: sentence(test.label), detail: short && !test.powered ? `Keep the power off until the short is found. ${test.how}` : test.how }
  }
  return { kind: 'probe', test, button: verbs[test.type], title: sentence(test.label), detail: test.how }
}

/** Choice answers come back as codes, so show their label. */
export function showReading(test: Test | null, display: string): string {
  return test?.choices.find((c) => c.value === display)?.label ?? display
}

const answer = (test: Test | null, said: string) => {
  const label = test?.label ?? 'Reading'
  return label.endsWith('?') ? `${label} ${said}.` : `${label}: ${said}.`
}

const sentence = (label: string) => (/[.?!]$/.test(label) ? label : `${label}.`)
