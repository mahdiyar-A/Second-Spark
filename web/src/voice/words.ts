import type { Test, Value } from '../api/types'
import { readEntry } from '../meter/entry'

export type Command = 'go' | 'yes' | 'no' | 'keep' | 'repeat' | 'undo' | 'why' | 'stop' | 'help' | 'say'

const SETS: [Exclude<Command, 'say'>, string[]][] = [
  ['stop', ['stop', 'stop listening', 'stop talking', 'be quiet', 'quiet', 'hands free off', 'turn off', 'switch off']],
  ['undo', ['undo', 'undo that', 'undo it', 'take it back', 'take that back', 'throw it away', 'throw that away', 'discard', 'discard it']],
  ['keep', ['keep', 'keep it', 'keep that', 'keep this', 'keep this clue', 'keep the clue', 'save it']],
  ['repeat', ['repeat', 'repeat that', 'again', 'say again', 'say that again', 'pardon', 'what did you say', 'read it again']],
  ['why', ['why', 'why this', 'why that', 'why this one', 'why this test', 'but why', 'how come']],
  ['yes', ['yes', 'yes it is', 'yes please', 'yeah', 'yep', 'correct', 'that is right', 'thats right', 'right', 'sure']],
  ['no', ['no', 'nope', 'no it is not', 'wrong', 'not right', 'that is wrong', 'thats wrong', 'cancel', 'never mind']],
  ['go', ['next', 'next step', 'next one', 'next test', 'do it', 'go', 'go on', 'go ahead', 'continue', 'carry on', 'measure', 'measure it', 'measure it again', 'ok', 'okay', 'start']],
  ['help', ['help', 'what can i say', 'commands']],
]

const plain = (text: string) => text.toLowerCase().replace(/[’']/g, '').replace(/[-,.?!;:]+(\s|$)/g, ' ').replace(/(\p{L})-(?=\p{L})/gu, '$1 ').replace(/\s+/g, ' ').trim()

/** Only a whole phrase counts as a command. Anything longer is a question for the coach. */
export function command(text: string): Command {
  const said = plain(text)
  const bare = said.replace(/^(hey |ok |okay |please |coach )+/, '').replace(/( please| now| coach)+$/, '')
  for (const [name, words] of SETS) if (words.includes(said) || words.includes(bare)) return name
  return 'say'
}

const SMALL = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ')
const TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split(' ')
const ALSO: Record<string, number> = { oh: 0, nought: 0, for: 4, to: 2, too: 2, won: 1, ate: 8 }

/** "four point seven k" becomes "4.7 k". Words that are not numbers are left as they are. */
export function digits(text: string): string {
  const words = plain(text).replace(/(\d),(\d)/g, '$1.$2').split(' ')
  const out: string[] = []
  let whole: number | null = null
  let part: string | null = null // the digits after the point
  const flush = () => {
    if (whole !== null || part) out.push(`${whole ?? 0}${part ? `.${part}` : ''}`)
    whole = part = null
  }
  words.forEach((w, i) => {
    const near = whole !== null || part !== null
    const n = SMALL.indexOf(w) >= 0 ? SMALL.indexOf(w) : near && w in ALSO ? ALSO[w] : /^\d+$/.test(w) ? Number(w) : -1
    const ten = TENS.indexOf(w)
    if (w === 'point' || w === 'dot') part = ''
    else if (part !== null && (n >= 0 || ten >= 0)) part += n >= 0 ? String(n) : /^[1-9]$|^(one|two|three|four|five|six|seven|eight|nine)$/.test(words[i + 1] ?? '') ? String(ten + 2) : String((ten + 2) * 10)
    else if (ten >= 0) whole = (whole ?? 0) + (ten + 2) * 10
    else if (w === 'hundred') whole = Math.floor((whole ?? 0) / 1000) * 1000 + ((whole ?? 0) % 1000 || 1) * 100
    else if (w === 'thousand') whole = (whole ?? 1) * 1000
    else if (n >= 0) whole = (whole ?? 0) + n
    else if (w === 'and' && whole !== null && part === null && whole % 100 === 0) return
    else {
      flush()
      out.push(w)
    }
  })
  flush()
  return out.join(' ')
}

const LEAD = /^.*?\b(?:reads?|shows?|says?|see|get|got|is|its|about|around|exactly|measured?)\b (?:about |around |exactly )?/

/** A spoken meter reading in the test's unit. null is OL, undefined means it was not a plain reading. */
export function spokenReading(text: string, unit: string): number | null | undefined {
  const said = digits(text)
  const units = (t: string) => t
    .replace(/\b(minus|negative) (?=\d)/, '-').replace(/\b(o l|oh l|oh el|over load|overload|open line|open loop|over limit)\b/, 'ol')
    .replace(/\b(milli ?volts?|mv)\b/, 'mV').replace(/\b(kilo ?ohms?|k ohms?|kay|kilo|kω)\b/, 'k').replace(/\b(mega? ?ohms?|megs?|m ohms?|mega|mω)\b/, 'M')
    .replace(/(\d)k\b/, '$1 k').replace(/ω/, 'ohm').trim()
  for (const t of [units(said), units(said.replace(LEAD, ''))]) {
    const got = readEntry(t, unit)
    if (got !== undefined) return got
  }
  return undefined
}

/** What was heard, as an answer to one test. */
export function spokenAnswer(text: string, test: Pick<Test, 'input' | 'unit' | 'choices'>): Value | undefined {
  if (test.input === 'number') return spokenReading(text, test.unit)
  const cmd = command(text)
  const said = plain(text).replace(/^(it is|its|i see|the|it was) /, '')
  return test.choices.find((c) => plain(c.label) === said || c.value.toLowerCase() === said.replace(/ (?=\d)/g, '') || c.value === cmd)?.value
}

/** The same sentence, written the way it should be spoken. */
export const aloud = (text: string) => text
  .replace(/kΩ/g, ' kilo ohms').replace(/MΩ/g, ' mega ohms').replace(/mΩ/g, ' milli ohms').replace(/Ω/g, ' ohms')
  .replace(/(\d)\s?mV\b/g, '$1 millivolts').replace(/(\d)\s?V\b/g, '$1 volts').replace(/(\d)\s?mA\b/g, '$1 milliamps').replace(/(\d)\s?k\b/g, '$1 k')
  .replace(/\bOL\b/g, 'O L').replace(/(\d+)\.0+(?=\s)/g, '$1').replace(/(\d+\.\d*?[1-9])0+(?=\s)/g, '$1').replace(/[“”"]/g, '').replace(/\s+/g, ' ').trim()
