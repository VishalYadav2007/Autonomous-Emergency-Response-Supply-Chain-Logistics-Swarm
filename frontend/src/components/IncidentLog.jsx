import { memo, useMemo, useState } from 'react'
import { HAZARD_LABEL, time } from '../format'

const FILTERS = ['All', 'Red', 'Orange', 'Yellow']
const STATUS = { processing: 'In progress', dispatched: 'Dispatched', monitoring: 'Monitoring', failed: 'Failed' }

function observation(i) {
  if (i.sensor) return `${i.sensor.station}: ${i.sensor.reading} ${i.sensor.unit}`
  return i.report?.note || 'Field report'
}

export default memo(function IncidentLog({ incidents, selectedId, follow, onSelect, onFollow }) {
  const [filter, setFilter] = useState('All')
  const shown = useMemo(
    () => (filter === 'All' ? incidents : incidents.filter((i) => i.level === filter)),
    [incidents, filter],
  )

  return (
    <div className="log">
      <div className="log-head">
        <h2>Incidents</h2>
        <label className="follow">
          <input type="checkbox" checked={follow} onChange={(e) => onFollow(e.target.checked)} />
          Follow new
        </label>
      </div>
      <div className="segmented" role="group" aria-label="Filter by alert level">
        {FILTERS.map((f) => (
          <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>
        ))}
      </div>
      <ol className="log-list">
        {shown.length === 0 && (
          <li className="log-empty">
            No incidents yet. Gauge readings above the warning mark appear here, or report one from the field.
          </li>
        )}
        {shown.map((i) => (
          <li key={i.id}>
            <button
              type="button"
              className={`log-item lvl-${i.level}${i.id === selectedId ? ' is-selected' : ''}`}
              onClick={() => onSelect(i.id)}
            >
              <span className="log-row">
                <span className="log-id">{i.id}</span>
                <span className="log-time">{time(i.created_at)}</span>
              </span>
              <span className="log-title">
                {HAZARD_LABEL[i.assessment.hazard]}, {i.district_name}
              </span>
              <span className="log-obs">{observation(i)}</span>
              <span className="log-row">
                <span className={`level-tag lvl-${i.level}`}>{i.level}</span>
                <span className={`status status-${i.status}`}>{STATUS[i.status]}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
})
