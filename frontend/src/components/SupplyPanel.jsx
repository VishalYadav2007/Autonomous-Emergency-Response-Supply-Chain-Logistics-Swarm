import { memo, useState } from 'react'
import { api } from '../api'
import { ITEM_LABEL, PRIORITY_LABEL, minutes } from '../format'
import WarehouseList from './WarehouseList'

const DISPATCH_STATUS = {
  en_route: 'En route',
  rerouted: 'Rerouted',
  blocked_no_route: 'Blocked',
  delivered: 'Delivered',
}

function fleetStatus(v) {
  if (v.status === 'available') return 'Available'
  if (v.status === 'blocked') return `Blocked near ${v.target}`
  const m = Math.ceil((v.free_in_s || 0) / 60)
  return `${v.status === 'rerouted' ? 'Rerouted to' : 'En route to'} ${v.target}${m > 0 ? ` (${m} min)` : ''}`
}

export default memo(function SupplyPanel({ world, onOpenRequest, onOpenHazard, onToast }) {
  const [sweeping, setSweeping] = useState(false)
  const supply = world?.supply
  if (!supply) return <p className="detail-empty">Loading supply chain state...</p>

  const warehouses = supply.warehouses || []
  const fleet = supply.fleet || []
  const dispatches = supply.dispatches || []
  const requests = supply.requests || []

  const runWatchdog = async () => {
    setSweeping(true)
    try {
      const res = await api.runWatchdog()
      const n = res.events?.length || 0
      onToast?.({
        kind: 'info',
        text: n > 0 ? `Watchdog updated ${n} active dispatch(es).` : 'Watchdog check complete: all active convoys on clear corridors.',
      })
    } catch (e) {
      onToast?.({ kind: 'error', text: e.message })
    } finally {
      setSweeping(false)
    }
  }

  return (
    <div className="supply-panel">
      <h2 className="sr-only">Supply chain and fleet coordination</h2>
      <section aria-label="Supply chain actions">
        <div className="supply-actions">
          <button type="button" className="btn btn-primary" onClick={onOpenRequest}>Request relief</button>
          <button type="button" className="btn" onClick={onOpenHazard}>Simulate hazard</button>
          <button type="button" className="btn btn-quiet" onClick={runWatchdog} disabled={sweeping}
            aria-label="Run Re-Routing Watchdog check on active dispatches">
            {sweeping ? 'Checking...' : 'Watchdog check'}
          </button>
        </div>
      </section>

      <section aria-labelledby="dispatches-heading">
        <h3 id="dispatches-heading">Active & recent dispatches ({dispatches.length})</h3>
        {dispatches.length === 0 ? (
          <p className="muted">No relief dispatches yet. Use Request relief to launch the 5-agent supply swarm.</p>
        ) : (
          <table className="table">
            <caption>Supply convoy dispatches</caption>
            <thead>
              <tr><th scope="col">Convoy</th><th scope="col">Cargo</th><th scope="col">Safe Route</th><th scope="col" className="num">ETA</th></tr>
            </thead>
            <tbody>
              {dispatches.slice(0, 12).map((d) => (
                <tr key={d.id} className={d.status === 'rerouted' ? 'is-rerouted' : d.status === 'blocked_no_route' ? 'is-blocked' : ''}>
                  <td>
                    <span className="code">{d.vehicle_id}</span>
                    <span className={`disp-tag disp-${d.status}`}>{DISPATCH_STATUS[d.status] || d.status}{d.reroute_count > 0 ? ` (x${d.reroute_count})` : ''}</span>
                  </td>
                  <td>{d.quantity} {ITEM_LABEL[d.item_type] || d.item_type}<span className="sub">{d.warehouse_id} → {d.target_district}</span></td>
                  <td>
                    <span className="route-path">{d.route_path.join(' → ')}</span>
                    {d.reroute_history?.length > 0 && <span className="sub reroute-note">{d.reroute_history[d.reroute_history.length - 1].reason}</span>}
                  </td>
                  <td className="num">{d.status === 'delivered' ? 'Done' : d.status === 'blocked_no_route' ? 'Halted' : minutes(d.eta_min)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {requests.length > 0 && (
        <section aria-labelledby="requests-heading">
          <h3 id="requests-heading">Relief requests</h3>
          <ul className="req-list">
            {requests.slice(0, 8).map((r) => (
              <li key={r.id} className="req-item">
                <div className="req-head">
                  <span className="code">{r.id}</span>
                  <span className={`prio-tag prio-${r.priority}`}>{PRIORITY_LABEL[r.priority] || r.priority}</span>
                  <span className={`disp-tag disp-${r.status === 'dispatched' ? 'en_route' : r.status}`}>{r.status}</span>
                </div>
                <p><strong>{r.quantity} {ITEM_LABEL[r.item_type] || r.item_type}</strong> to {r.district_name} ({r.allocated_qty}/{r.quantity} allocated)</p>
                {r.summary_note && <p className="muted">{r.summary_note}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <WarehouseList warehouses={warehouses} />

      <section aria-labelledby="fleet-heading">
        <h3 id="fleet-heading">Supply fleet ({fleet.filter((v) => v.status === 'available').length}/{fleet.length} ready)</h3>
        <table className="table">
          <caption>Supply fleet vehicles</caption>
          <thead><tr><th scope="col">Vehicle</th><th scope="col">Hub</th><th scope="col" className="num">Cap</th><th scope="col">Status</th></tr></thead>
          <tbody>
            {fleet.map((v) => (
              <tr key={v.id} className={v.status !== 'available' ? 'is-out' : ''}>
                <td className="code">{v.id}<span className="sub">{v.kind.replace('_', ' ')}</span></td>
                <td>{v.base}</td>
                <td className="num">{v.capacity}</td>
                <td>{fleetStatus(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
})
