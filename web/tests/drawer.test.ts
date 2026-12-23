import { expect, test } from 'vitest'
import type { ClosedCase } from '../src/api/types'
import { drawer } from '../src/case/drawer'

const closed = (id: string, closed_at: string): ClosedCase =>
  ({ id, closed_at, board: 'b', board_name: 'B', mode: 'practice', simulated: true, label: 'U1 is dead', part: 'U1', tests: 3 })

test('server and browser cases are joined, newest first, each once', () => {
  const [old, mid, late] = [closed('a', '2026-01-01T00:00:00'), closed('b', '2026-01-02T00:00:00'), closed('c', '2026-01-03T00:00:00')]
  expect(drawer([mid, old], [late, mid]).map((c) => c.id)).toEqual(['c', 'b', 'a'])
  expect(drawer([], [])).toEqual([])
})
