import { all, drop, put } from '../ui/keep'
import type { OwnBoard, Pack } from './types'

const known = new Map<string, OwnBoard>()
let current: string | null = null

export const isOwn = (id: string) => id.startsWith('own-')

/** The board on the bench now. A case link does not say which board it is about, so requests look here. */
export const onBench = (id: string | null) => { current = id }
export const inUse = () => current

export async function packOf(id: string | null): Promise<Pack | null> {
  if (!id || !isOwn(id)) return null
  if (!known.has(id)) await ownBoards()
  return known.get(id)?.pack ?? null
}

export const keptBoard = async (id: string): Promise<OwnBoard | null> => ((await packOf(id)) ? known.get(id) ?? null : null)

export async function ownBoards(): Promise<OwnBoard[]> {
  for (const b of await all<OwnBoard>('boards')) known.set(b.card.id, b)
  return [...known.values()]
}

export async function keepBoard(b: OwnBoard): Promise<void> {
  known.set(b.card.id, b)
  await put('boards', b.card.id, b)
}

export async function forgetBoard(id: string): Promise<void> {
  known.delete(id)
  await drop('boards', id)
}
