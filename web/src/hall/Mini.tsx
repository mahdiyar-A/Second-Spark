import { memo, useMemo } from 'react'
import { joinOutline } from '../board/geometry'
import { partPaths, type Lot, type Paint } from './shelf'

const FILL: Record<Paint, string> = { metal: '#c9d1d3', chip: '#1b2023', tan: '#c08f5c', dark: '#3a4146', light: '#f3e6b8' }

/** A board the size of a stamp: its edge, its colour and where the parts sit. */
export const Mini = memo(function Mini({ lot }: { lot: Lot }) {
  const outline = useMemo(() => joinOutline(lot.art.outline), [lot])
  const parts = useMemo(() => partPaths(lot.art.parts), [lot])
  const m = 0.6
  return (
    <svg viewBox={`${-m} ${-m} ${lot.width + 2 * m} ${lot.height + 2 * m}`} aria-hidden="true">
      <path d={outline} fill="#a89a63" transform="translate(0.25 0.5)" fillRule="evenodd" />
      <path d={outline} fill={`url(#mask-${lot.mask})`} stroke="#ffffff66" strokeWidth="0.3" fillRule="evenodd" />
      {parts.map(([paint, d]) => <path key={paint} d={d} fill={FILL[paint]} stroke="#0b1317" strokeOpacity="0.45" strokeWidth="0.2" />)}
    </svg>
  )
})
