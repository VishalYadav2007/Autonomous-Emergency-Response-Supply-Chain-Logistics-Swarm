import { useEffect, useMemo, useState } from 'react'
import { useLive } from './useLive'
import { api } from './api'
import { modelLabel, seconds } from './format'
import OpsMap from './components/OpsMap'
import IncidentLog from './components/IncidentLog'
import IncidentDetail from './components/IncidentDetail'
import Resources from './components/Resources'
import ReportDialog from './components/ReportDialog'
import SupplyPanel from './components/SupplyPanel'
import AgentFeed from './components/AgentFeed'
import SupplyDialog from './components/SupplyDialog'

const TABS = [
  ['incident', 'Incident'],
  ['supply', 'Supply & Fleet'],
  ['feed', 'Agent Feed'],
  ['resources', 'Resources'],
]

function Figures({ world, incidents, stats }) {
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
}

export default function App() {
  const live = useLive()
  const [selectedId, setSelectedId] = useState(null)
  const [follow, setFollow] = useState(true)
  const [tab, setTab] = useState('incident')
  const [dialog, setDialog] = useState(false)
  const [supplyDialog, setSupplyDialog] = useState({ open: false, mode: 'relief' })
  const [toast, setToast] = useState(null)

  const latest = live.incidents[0]
  const selected = useMemo(() => {
    if (follow) return latest
    return live.incidents.find((i) => i.id === selectedId) || latest
  }, [follow, latest, selectedId, live.incidents])

  useEffect(() => {
    if (!toast) return undefined
    const t = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(t)
  }, [toast])

  const select = (id) => {
    setSelectedId(id)
    setFollow(false)
    setTab('incident')
  }

  const onSubmitted = (pending, nextTab = 'incident') => {
    if (nextTab === 'incident') setFollow(true)
    setTab(nextTab)
    pending
      .then((res) => {
        if (res.notice) setToast({ kind: 'info', text: res.notice })
      })
      .catch((err) => setToast({ kind: 'error', text: err.message }))
  }

  const onTabKeyDown = (e, idx) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    e.preventDefault()
    const nextIdx = e.key === 'ArrowRight' ? (idx + 1) % TABS.length : (idx - 1 + TABS.length) % TABS.length
    const nextKey = TABS[nextIdx][0]
    setTab(nextKey)
    document.getElementById(`tab-${nextKey}`)?.focus()
  }

  const running = live.simulation?.running
  const toggleFeed = () => api.setSimulation(!running).catch((e) => setToast({ kind: 'error', text: e.message }))
  const mapsMode = live.services?.google_maps?.mode === 'google_maps' ? 'Google Routes' : 'Dijkstra'

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width="28" height="28" />
          <div>
            <h1>Karnataka flood & supply response</h1>
            <p>State emergency operations & autonomous supply swarm</p>
          </div>
        </div>
        <nav className="topbar-status" aria-label="Operations controls">
          <span className={`conn ${live.connected ? 'is-on' : ''}`} role="status">
            {live.connected ? 'Live' : 'Reconnecting'}
          </span>
          <span className="model" title="Reasoning provider and routing engine">
            {modelLabel(live.llm)} · {mapsMode}
          </span>
          <button type="button" className="btn" onClick={toggleFeed} disabled={!live.simulation}>
            {running ? 'Pause gauge feed' : 'Resume gauge feed'}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => setSupplyDialog({ open: true, mode: 'hazard' })}
          >
            Simulate hazard
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => setSupplyDialog({ open: true, mode: 'relief' })}
          >
            Request relief
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setDialog(true)}>
            Report incident
          </button>
        </nav>
      </header>

      <Figures world={live.world} incidents={live.incidents} stats={live.stats} />

      <main className="workspace">
        <aside className="pane pane-log" aria-label="Incident queue">
          <IncidentLog
            incidents={live.incidents}
            selectedId={selected?.id}
            follow={follow}
            onSelect={select}
            onFollow={setFollow}
          />
        </aside>

        <section className="pane pane-map" aria-label="Interactive operations map of Karnataka">
          <OpsMap world={live.world} sensors={live.sensors} incidents={live.incidents}
            selected={selected} onSelect={select} />
          <div className="legend" aria-label="Map legend">
            <span><i className="lg-road" />Open road</span>
            <span><i className="lg-closed" />Closed road</span>
            <span><i className="lg-unit" />Unit route</span>
            <span><i className="lg-evac" />Evacuation</span>
            <span><i className="lg-supply" />Supply convoy</span>
            <span><i className="lg-reroute" />Rerouted</span>
            <span><i className="lg-hub" />Warehouse</span>
          </div>
        </section>

        <aside className="pane pane-side" aria-label="Operations detail panels">
          <div className="tabs" role="tablist" aria-label="Detail views">
            {TABS.map(([key, label], idx) => (
              <button
                key={key}
                id={`tab-${key}`}
                type="button"
                role="tab"
                aria-selected={tab === key}
                aria-controls={`panel-${key}`}
                tabIndex={tab === key ? 0 : -1}
                onKeyDown={(e) => onTabKeyDown(e, idx)}
                onClick={() => setTab(key)}
              >
                {label}
                {key === 'feed' && live.thoughts.length > 0 && (
                  <span className="tab-badge">{live.thoughts.length}</span>
                )}
              </button>
            ))}
          </div>
          <div className="side-body" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
            {tab === 'incident' && <IncidentDetail incident={selected} />}
            {tab === 'supply' && (
              <SupplyPanel
                world={live.world}
                onOpenRequest={() => setSupplyDialog({ open: true, mode: 'relief' })}
                onOpenHazard={() => setSupplyDialog({ open: true, mode: 'hazard' })}
                onToast={setToast}
              />
            )}
            {tab === 'feed' && <AgentFeed thoughts={live.thoughts} />}
            {tab === 'resources' && <Resources world={live.world} />}
          </div>
        </aside>
      </main>

      <ReportDialog open={dialog} onClose={() => setDialog(false)} world={live.world}
        sensors={live.sensors} onSubmitted={(p) => onSubmitted(p, 'incident')} />

      <SupplyDialog
        open={supplyDialog.open}
        mode={supplyDialog.mode}
        onModeChange={(mode) => setSupplyDialog((s) => ({ ...s, mode }))}
        onClose={() => setSupplyDialog((s) => ({ ...s, open: false }))}
        world={live.world}
        onSubmitted={onSubmitted}
      />

      {toast && (
        <div
          className={`toast toast-${toast.kind}`}
          role={toast.kind === 'error' ? 'alert' : 'status'}
          aria-live={toast.kind === 'error' ? 'assertive' : 'polite'}
        >
          {toast.text}
        </div>
      )}
    </div>
  )
}
