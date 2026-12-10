import { memo } from 'react'
import { seconds } from '../format'

export default memo(function Figures({ world, incidents, stats }) {
  const s = world?.summary
  const open = incidents.filter((i) => i.status === 'dispatched' || i.status === 'processing')
  const count = (lvl) => open.filter((i) => i.level === lvl).length
  const pct = s ? Math.round((s.shelter_occupied / s.shelter_capacity) * 100) : 0

  return (
    <dl className="figures" aria-label="Operational summary figures">
      <div><dt>Red</dt><dd className="fig-red">{count('Red')}</dd></div>
      <div><dt>Orange</dt><dd className="fig-orange">{count('Orange')}</dd></div>
      <div><dt>Ambulances free</dt><dd>{s ? `${s.ambulances_available} of ${s.ambulances_total}` : '–'}</dd></div>
      <div><dt>Rescue free</dt><dd>{s ? `${s.rescue_available} of ${s.rescue_total}` : '–'}</dd></div>
      <div><dt>Supply convoys</dt><dd className="fig-supply">{s ? `${s.dispatches_active} active` : '–'}</dd></div>
      <div><dt>Rerouted</dt><dd className={s?.dispatches_rerouted ? 'fig-reroute' : ''}>{s ? s.dispatches_rerouted : '–'}</dd></div>
      <div><dt>Stock free</dt><dd>{s ? s.stock_available : '–'}</dd></div>
      <div><dt>Camp places</dt><dd>{s ? `${pct}%` : '–'}</dd></div>
      <div><dt>Roads closed</dt><dd>{s ? s.roads_closed : '–'}</dd></div>
      <div><dt>Avg decision</dt><dd>{stats ? seconds(stats.avg_ms) : '–'}</dd></div>
    </dl>
  )
})
