import type { PhotoRead } from '../api/types'
import type { Draft } from './sketch'

const LONGEST = 1500

/** A smaller copy as JPEG. Drawing it again also takes off the place and time a phone writes into its photos. */
export async function shrink(file: Blob): Promise<string> {
  let picture: ImageBitmap
  try {
    picture = await createImageBitmap(file, { imageOrientation: 'from-image' })
  } catch {
    throw new Error('This browser cannot open that picture. Use a JPEG or PNG photo.')
  }
  const scale = Math.min(1, LONGEST / Math.max(picture.width, picture.height))
  const sheet = document.createElement('canvas')
  sheet.width = Math.max(1, Math.round(picture.width * scale))
  sheet.height = Math.max(1, Math.round(picture.height * scale))
  const pen = sheet.getContext('2d')
  if (!pen) throw new Error('This browser cannot make the photo smaller.')
  pen.fillStyle = '#fff'
  pen.fillRect(0, 0, sheet.width, sheet.height)
  pen.drawImage(picture, 0, 0, sheet.width, sheet.height)
  picture.close()
  return sheet.toDataURL('image/jpeg', 0.86)
}

let made = 0
const key = () => -100 - ++made

/** The first page of the map, filled in with what the photo showed. Gaps stay for the person. */
export function draftFrom({ draft }: PhotoRead): Draft {
  const makers = draft.makers.map((m) => ({ key: key(), marking: m.marking, into: String(m.into), out: m.out ? String(m.out) : '' }))
  const line = makers.length
  return {
    name: draft.name, plug: draft.plug || 'USB-C', volts: '5', fuse: false, makers,
    chips: draft.chips.map((name) => ({ key: key(), name, line })),
    lights: Array.from({ length: Math.min(draft.lights, 1) }, () => ({ key: key(), name: 'Power light', line })),
  }
}
