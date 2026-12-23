import type { BoardView } from '../api/types'

export function Tinker({ board }: { board: BoardView }) {
  return <p>{board.name}</p>
}
