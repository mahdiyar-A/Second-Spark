import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'
import { api } from '../api/client'
import type { Value } from '../api/types'
import { useGame } from '../case/game'
import { nextMove } from '../case/next'
import { begin, canListen, canSpeak, end, say, think, useVoice } from './engine'
import css from './HandsFree.module.css'
import { asked, nextRow, script, stop } from './script'
import { command, digits, spokenAnswer } from './words'

const TOLD = 'second-spark.voice-told'
const HELP = 'You can say next, keep it, undo, repeat, why, or stop. Or ask me a question.'

function show(value: Value, unit: string, choices: { value: string; label: string }[]) {
  if (value === null) return 'OL'
  if (typeof value === 'string') return choices.find((c) => c.value === value)?.label ?? value
  return unit === 'Ω' && value >= 1e6 ? `${+(value / 1e6).toFixed(3)} MΩ` : unit === 'Ω' && value >= 1000 ? `${+(value / 1000).toFixed(3)} kΩ` : `${+value.toFixed(3)} ${unit}`
}

/** The switch on the rail, and the little window that shows what was heard. */
export function HandsFree() {
  const game = useGame()
  const { s, dispatch } = game
  const voice = useVoice()
  const now = useRef(game)
  useLayoutEffect(() => { now.current = game })
  /** A question that only a spoken yes can answer. It goes away when anything on the bench changes. */
  const waiting = useRef<{ question: string; run: () => void } | null>(null)
  const line = script(s)
  const { on } = voice

  useEffect(() => {
    waiting.current = null
    if (on && line) say(line)
  }, [on, line])
  useEffect(() => end, []) // leaving the bench switches it off

  const confirm = useCallback((question: string, run: () => void) => {
    waiting.current = { question, run }
    say(`${question} Say yes or no.`)
  }, [])

  const proceed = useCallback(() => {
    const { s, primary, swap, retest, decide, leave, dispatch } = now.current
    const file = s.file
    if (!file) return
    const v = file.verdict
    if (s.ending === 'power') return dispatch({ type: 'ending', ending: 'file' })
    if (s.ending === 'docket') {
      return v.state === 'solved' && v.part ? confirm(`Swap ${v.part} and measure again?`, () => void swap(v.part!)) : confirm('Close this case without an answer?', () => void decide(false))
    }
    if (s.ending === 'fix' && file.fix) {
      const row = nextRow(file)
      if (row) return file.mode === 'repair' ? say(`Tell me what you read for this: ${stop(row.label)}`) : void retest(row.test_id)
      if (file.fix.result === 'still_bad') return dispatch({ type: 'ending', ending: null })
      return confirm(file.fix.result === 'works' ? `Name ${file.fix.part} as the fault and close the case?` : `A reading is still off. Name ${file.fix.part} and close the case anyway?`, () => void decide(true))
    }
    if (s.ending === 'file') return confirm('Put this file away and go back to the boards?', leave)
    const { kind } = nextMove(s)
    if (kind === 'cover') return confirm('This switches the bench supply on. Did you read the warning, and shall I lift the cover?', primary)
    if (kind === 'enter') return say('That one is yours to measure. Tell me what your meter shows.')
    if (kind !== 'wait') primary()
  }, [confirm])

  const hear = useCallback(async (text: string) => {
    const { s, log, retest, undo } = now.current
    const file = s.file
    if (!file) return
    const cmd = command(text)
    const open = waiting.current
    waiting.current = null
    if (cmd === 'stop') return end()
    if (open && cmd === 'yes') return open.run()
    if (open && cmd === 'repeat') return confirm(open.question, open.run)
    if (open && (cmd === 'no' || cmd === 'undo')) return say('All right. Nothing was changed.')

    const test = asked(s)
    const take = (label: string, shown: string, id: string, value: Value, again: boolean) =>
      confirm(`${stop(label)} Your answer: ${shown}. Is that right?`, () => void (again ? retest(id, value) : log(id, value)))
    if (test) {
      const value = spokenAnswer(text, test)
      if (value !== undefined) return take(test.label, show(value, test.unit, test.choices), test.id, value, test.again)
    }
    switch (cmd) {
      case 'repeat': return say(script(s))
      case 'help': return say(HELP)
      case 'no': return s.step === 'read' ? say('Say undo to throw this reading away, or keep it.') : say('Nothing is waiting for an answer.')
      case 'undo': return s.step === 'read' || (file.clues.length && !s.ending) ? void undo() : say('There is nothing to undo.')
      case 'keep': return s.step === 'read' ? now.current.primary() : say('There is no reading to keep yet.')
      case 'go': case 'yes': return proceed()
    }
    think()
    const same = () => now.current.s.file?.id === file.id
    try {
      // A reading for another test than the one asked for: "the 3.3 volt rail reads zero".
      if (test && !test.again && /\d|\bol\b/i.test(digits(text)) && !/^(what|why|how|is|does|do|can|should|where|which)\b/i.test(text)) {
        const got = await api.parse(file.id, digits(text))
        if (got.ok) return same() ? take(got.label, got.display, got.test_id, got.value, false) : undefined
      }
      const got = await api.ask(file.id, cmd === 'why' ? 'Why this test?' : text.slice(0, 300))
      if (same()) say(got.text)
    } catch {
      say('I could not get an answer to that. Try once more.')
    }
  }, [confirm, proceed])

  const flip = () => {
    if (on) return end()
    if (!canSpeak()) return dispatch({ type: 'notice', text: 'This browser cannot read aloud, so hands-free does not work here.' })
    begin((text) => void hear(text))
    let told = true
    try { told = localStorage.getItem(TOLD) !== null; localStorage.setItem(TOLD, '1') } catch { /* it is only told again */ }
    if (!told && canListen()) dispatch({ type: 'notice', text: 'Hands-free listens for next, keep it, undo, repeat, why and stop. Some browsers send what you say to their maker to understand it.' })
  }
  const status = voice.phase === 'speaking' ? 'Speaking' : voice.phase === 'thinking' ? 'Thinking' : voice.deaf || 'Listening. Say next, why or stop'
  return (
    <>
      {on && (
        <p className={css.window} data-phase={voice.deaf && voice.phase === 'idle' ? 'deaf' : voice.phase}>
          <i aria-hidden="true" />
          <span>{voice.heard && voice.phase !== 'idle' ? <>Heard: <b>{voice.heard}</b></> : status}</span>
        </p>
      )}
      <button onClick={flip} aria-pressed={on} aria-label="Hands-free" title="Reads the next step aloud and listens">
        <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7.200" y="2.500" width="5.600" height="9.500" rx="2.800" /><path d="M4 9.500a6 6 0 0 0 12 0M10 15.500V18M7 18h6" /></svg><span>Hands-free</span>
      </button>
    </>
  )
}
