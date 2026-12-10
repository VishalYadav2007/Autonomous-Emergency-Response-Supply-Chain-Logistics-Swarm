import { useEffect, useMemo, useState } from 'react'
import { useLive } from './useLive'
import { api } from './api'
import TopBar from './components/TopBar'
import Figures from './components/Figures'
import MapLegend from './components/MapLegend'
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
      .then((res) => { if (res.notice) setToast({ kind: 'info', text: res.notice }) })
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

  const toggleFeed = () => api.setSimulation(!live.simulation?.running).catch((e) => setToast({ kind: 'error', text: e.message }))

  return (
    <div className="shell">
      <TopBar
        connected={live.connected}
        llm={live.llm}
        services={live.services}
        simulation={live.simulation}
        onToggleFeed={toggleFeed}
        onOpenHazard={() => setSupplyDialog({ open: true, mode: 'hazard' })}
        onOpenRelief={() => setSupplyDialog({ open: true, mode: 'relief' })}
        onOpenReport={() => setDialog(true)}
      />

      <Figures world={live.world} incidents={live.incidents} stats={live.stats} />

      <main className="workspace">
        <aside className="pane pane-log" aria-label="Incident queue">
          <IncidentLog incidents={live.incidents} selectedId={selected?.id} follow={follow} onSelect={select} onFollow={setFollow} />
        </aside>

        <section className="pane pane-map" aria-label="Interactive operations map of Karnataka">
          <OpsMap world={live.world} sensors={live.sensors} incidents={live.incidents} selected={selected} onSelect={select} />
          <MapLegend />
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
                {key === 'feed' && live.thoughts.length > 0 && <span className="tab-badge">{live.thoughts.length}</span>}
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
