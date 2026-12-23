import type { BoardView, Test, TestType } from '../api/types'
import { findPad, type PadRef } from '../board/geometry'

export type Dial = 'off' | 'voltage' | 'resistance' | 'continuity' | 'diode'
export const DIALS: Dial[] = ['off', 'voltage', 'resistance', 'continuity', 'diode']

export const isProbed = (type: TestType): type is Exclude<Dial, 'off'> => (DIALS as string[]).includes(type)

export type Match = { test: Test; swapped: boolean }

/**
 * Finds the listed test that a dial position and two pads amount to. Pads on one net read the same,
 * so nets are compared; when several tests share a pair of nets the one on the exact pads wins.
 */
export function matchTest(tests: Test[], board: BoardView, dial: Dial, red: PadRef, black: PadRef): Match | null {
  const redNet = findPad(board, red)?.net
  const blackNet = findPad(board, black)?.net
  if (redNet == null || blackNet == null) return null
  let best: Match | null = null
  let score = 0
  for (const test of tests) {
    if (test.type !== dial) continue
    const r = test.points.find((p) => p.lead === 'red')
    const b = test.points.find((p) => p.lead === 'black')
    if (!r || !b) continue
    for (const swapped of [false, true]) {
      const [x, y] = swapped ? [b, r] : [r, b]
      const onNets = x.net === redNet && y.net === blackNet
      const sameNet = r.net === b.net
      const exact = Number(x.part === red.part && x.pad === red.pad) + Number(y.part === black.part && y.pad === black.pad)
      // Across one net only the exact two pads mean anything: that is a test of the joint between them.
      if (!onNets || (sameNet && exact < 2)) continue
      const s = 1 + exact * 2 + (swapped ? 0 : 1)
      if (s > score) {
        score = s
        best = { test, swapped }
      }
    }
  }
  return best
}
