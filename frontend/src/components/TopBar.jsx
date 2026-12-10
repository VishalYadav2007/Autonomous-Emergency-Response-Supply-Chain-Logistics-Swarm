import { memo } from 'react'
import { modelLabel } from '../format'

export default memo(function TopBar({
  connected,
  llm,
  services,
  simulation,
  onToggleFeed,
  onOpenHazard,
  onOpenRelief,
  onOpenReport,
}) {
  const running = simulation?.running
  const llmFallback = llm && llm.active === 'rules'
  const mapsFallback = services?.google_maps?.mode !== 'google_maps'
  const mapsLabel = mapsFallback ? 'Dijkstra fallback' : 'Google Routes'

  return (
    <header className="topbar">
      <div className="brand">
        <img src="/favicon.svg" alt="" width="28" height="28" />
        <div>
          <h1>Karnataka flood & supply response</h1>
          <p>State emergency operations & autonomous supply swarm</p>
        </div>
      </div>
      <nav className="topbar-status" aria-label="Operations controls">
        <span className={`conn ${connected ? 'is-on' : ''}`} role="status">
          {connected ? 'Live' : 'Reconnecting'}
        </span>
        <span className="model" title="Reasoning provider and routing engine">
          {modelLabel(llm)} · {mapsLabel}
        </span>
        {(llmFallback || mapsFallback) && (
          <span
            className="fallback-pill"
            role="status"
            title="Running with deterministic local fallback where external Google API keys are absent"
          >
            {llmFallback && mapsFallback ? 'Fallback mode' : 'Routing fallback'}
          </span>
        )}
        <button type="button" className="btn" onClick={onToggleFeed} disabled={!simulation}>
          {running ? 'Pause gauge feed' : 'Resume gauge feed'}
        </button>
        <button type="button" className="btn" onClick={onOpenHazard}>
          Simulate hazard
        </button>
        <button type="button" className="btn" onClick={onOpenRelief}>
          Request relief
        </button>
        <button type="button" className="btn btn-primary" onClick={onOpenReport}>
          Report incident
        </button>
      </nav>
    </header>
  )
})
