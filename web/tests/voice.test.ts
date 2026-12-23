import { expect, test } from 'vitest'
import { aloud, command, digits, spokenAnswer, spokenReading } from '../src/voice/words'

test.each([
  ['Next.', 'go'], ['do it', 'go'], ['Okay, next please', 'go'], ['Yes!', 'yes'], ["That's right.", 'yes'], ['no', 'no'], ['Keep it.', 'keep'],
  ['say that again', 'repeat'], ['Undo that', 'undo'], ['Why?', 'why'], ['stop', 'stop'], ['OK', 'go'],
  ['Why would C2 be shorted?', 'say'], ['do not stop the supply yet', 'say'], ['yes but what is a rail', 'say'], ['', 'say'],
])('%s is heard as %s', (said, want) => expect(command(said)).toBe(want))

test.each([
  ['three point three volts', '3.3 volts'], ['four point seven k', '4.7 k'], ['four hundred and seventy ohms', '470 ohms'], ['zero point zero five', '0.05'],
  ['point oh five', '0.05'], ['twenty two', '22'], ['two thousand two hundred', '2200'], ['three point twenty five', '3.25'], ['5 point 1', '5.1'], ['nothing at all', 'nothing at all'],
])('%s is written %s', (said, want) => expect(digits(said)).toBe(want))

test.each<[string, string, number | null | undefined]>([
  ['three point three volts', 'V', 3.3], ['It reads four point seven k', 'Ω', 4700], ['my meter shows 3.28 volts', 'V', 3.28], ['five hundred millivolts', 'V', 0.5],
  ['minus zero point two', 'V', -0.2], ['ten kilo ohms', 'Ω', 10000], ['one point five mega ohms', 'Ω', 1.5e6], ['O L', 'Ω', null], ['it says overload', 'Ω', null], ['4.7kΩ', 'Ω', 4700],
  ['three volts', 'Ω', undefined], ['what is a rail', 'V', undefined], ['zero', 'V', 0],
])('%s in %s', (said, unit, want) => {
  const got = spokenReading(said, unit)
  if (typeof want === 'number') expect(got).toBeCloseTo(want, 6)
  else expect(got).toBe(want)
})

test('a spoken choice is matched to its answer', () => {
  const choice = { input: 'choice' as const, unit: '', choices: [{ value: 'yes', label: 'Yes' }, { value: 'C2', label: 'C2' }, { value: 'none', label: 'None of them' }] }
  expect(spokenAnswer('Yeah', choice)).toBe('yes')
  expect(spokenAnswer('C 2', choice)).toBe('C2')
  expect(spokenAnswer('none of them', choice)).toBe('none')
  expect(spokenAnswer('maybe', choice)).toBeUndefined()
})

test('symbols are read as words', () => {
  expect(aloud('Ohms across R1: 4.70 kΩ. Healthy is 5.10 kΩ.')).toBe('Ohms across R1: 4.7 kilo ohms. Healthy is 5.1 kilo ohms.')
  expect(aloud('The 3.3 V rail shows OL')).toBe('The 3.3 volts rail shows O L')
  expect(aloud('It reads 0.00 V now')).toBe('It reads 0 volts now')
})
