import { memo, useMemo, useState } from 'react'
import { providerLabel, time } from '../format'

const AGENT_FILTERS = [
  ['All', 'All agents'],
  ['Dispatch & Coordinator Agent', 'Supervisor'],
  ['Hazard & Weather Agent', 'Hazard'],
  ['Inventory & Supplier Agent', 'Inventory'],
  ['Routing & Fleet Agent', 'Routing'],
  ['Re-Routing Watchdog Agent', 'Watchdog'],
]

export default memo(function AgentFeed({ thoughts }) {
  const [filter, setFilter] = useState('All')

  const shown = useMemo(
    () => (filter === 'All' ? thoughts : thoughts.filter((t) => t.agent === filter)),
    [thoughts, filter],
  )

  return (
    <div className="agent-feed-wrap">
      <div className="feed-head">
        <h2>Agent Thinking Feed</h2>
        <p className="muted">Live multi-agent coordination, stock matching, and watchdog rerouting</p>
      </div>
      <div className="segmented feed-filters" role="group" aria-label="Filter agent thoughts by role">
        {AGENT_FILTERS.map(([val, label]) => (
          <button
            key={val}
            type="button"
            aria-pressed={filter === val}
            onClick={() => setFilter(val)}
          >
            {label}
          </button>
        ))}
      </div>

      <ol className="thought-feed" aria-live="polite" aria-relevant="additions">
        {shown.length === 0 && (
          <li className="log-empty">
            No multi-agent messages yet. Submit a relief request or trigger a hazard to watch all 5 agents coordinate.
          </li>
        )}
        {shown.map((t) => (
          <li key={t.id} className={`thought-card phase-${t.phase}`}>
            <div className="thought-head">
              <span className="thought-agent">{t.agent}</span>
              <span className="thought-time num">{time(t.timestamp)}</span>
            </div>
            <div className="thought-meta">
              <span className="thought-role">{t.role}</span>
              <span className="thought-prov">{providerLabel({ status: 'done', provider: t.provider, model: t.model })}</span>
            </div>
            <p className="thought-summary">{t.summary}</p>
            {t.reasoning && t.reasoning !== t.summary && (
              <p className="thought-reason">{t.reasoning}</p>
            )}
          </li>
        ))}
      </ol>
    </div>
  )
})
