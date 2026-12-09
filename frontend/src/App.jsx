import { useEffect, useMemo, useState } from 'react'
import { useLive } from './useLive'
import { api } from './api'
import { modelLabel, seconds } from './format'
import OpsMap from './components/OpsMap'
import IncidentLog from './components/IncidentLog'
import IncidentDetail from './components/IncidentDetail'
import Resources from './components/Resources'
import ReportDialog from './components/ReportDialog'

function Figures({ world, incidents, stats }) {
  const s = world?.summary
  const open = incidents.filter((i) => i.status === 'dispatched' || i.status === 'processing')
  const count = (lvl) => open.filter((i) => i.level === lvl).length
  const pct = s ? Math.round((s.shelter_occupied / s.shelter_capacity) * 100) : 0
  return (
    <dl className="figures">
      <div><dt>Red</dt><dd className="fig-red">{count('Red')}</dd></div>
      <div><dt>Orange</dt><dd className="fig-orange">{count('Orange')}</dd></div>
      <div><dt>Ambulances free</dt><dd>{s ? `${s.ambulances_available} of ${s.ambulances_total}` : '–'}</dd></div>
      <div><dt>Rescue units free</dt><dd>{s ? `${s.rescue_available} of ${s.rescue_total}` : '–'}</dd></div>
      <div><dt>Camp places used</dt><dd>{s ? `${pct}%` : '–'}</dd></div>
      <div><dt>Roads closed</dt><dd>{s ? s.roads_closed : '–'}</dd></div>
      <div><dt>Incidents handled</dt><dd>{stats?.total ?? '–'}</dd></div>
      <div><dt>Average decision time</dt><dd>{stats ? seconds(stats.avg_ms) : '–'}</dd></div>
    </dl>
  )
}

export default function App() {
  const live = useLive()
  const [selectedId, setSelectedId] = useState(null)
  const [follow, setFollow] = useState(true)
  const [tab, setTab] = useState('incident')
  const [dialog, setDialog] = useState(false)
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

  const onSubmitted = (pending) => {
    setFollow(true)
    setTab('incident')
    pending
      .then((res) => {
        if (res.notice) setToast({ kind: 'info', text: res.notice })
      })
      .catch((err) => setToast({ kind: 'error', text: err.message }))
  }

  const running = live.simulation?.running
  const toggleFeed = () => api.setSimulation(!running).catch((e) => setToast({ kind: 'error', text: e.message }))

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width="28" height="28" />
          <div>
            <h1>Kerala flood response</h1>
            <p>State emergency operations, monsoon desk</p>
          </div>
        </div>
        <div className="topbar-status">
          <span className={`conn ${live.connected ? 'is-on' : ''}`}>
            {live.connected ? 'Live' : 'Reconnecting'}
          </span>
          <span className="model" title="Model used by the response team">
            Decisions by {modelLabel(live.llm)}
          </span>
          <button className="btn" onClick={toggleFeed} disabled={!live.simulation}>
            {running ? 'Pause gauge feed' : 'Resume gauge feed'}
          </button>
          <button className="btn btn-primary" onClick={() => setDialog(true)}>Report incident</button>
        </div>
      </header>

      <Figures world={live.world} incidents={live.incidents} stats={live.stats} />

      <main className="workspace">
        <aside className="pane pane-log">
          <IncidentLog
            incidents={live.incidents}
            selectedId={selected?.id}
            follow={follow}
            onSelect={select}
            onFollow={setFollow}
          />
        </aside>

        <section className="pane pane-map" aria-label="Map of Kerala">
          <OpsMap world={live.world} sensors={live.sensors} incidents={live.incidents}
            selected={selected} onSelect={select} />
          <div className="legend" aria-hidden="true">
            <span><i className="lg-road" />Open road</span>
            <span><i className="lg-closed" />Closed road</span>
            <span><i className="lg-unit" />Unit route</span>
            <span><i className="lg-evac" />Evacuation route</span>
          </div>
        </section>

        <aside className="pane pane-side">
          <div className="tabs" role="tablist">
            <button role="tab" aria-selected={tab === 'incident'} onClick={() => setTab('incident')}>Incident</button>
            <button role="tab" aria-selected={tab === 'resources'} onClick={() => setTab('resources')}>Resources</button>
          </div>
          <div className="side-body">
            {tab === 'incident' ? <IncidentDetail incident={selected} /> : <Resources world={live.world} />}
          </div>
        </aside>
      </main>

      <ReportDialog open={dialog} onClose={() => setDialog(false)} world={live.world}
        sensors={live.sensors} onSubmitted={onSubmitted} />

      {toast && <div className={`toast toast-${toast.kind}`} role="status">{toast.text}</div>}
    </div>
  )
}
