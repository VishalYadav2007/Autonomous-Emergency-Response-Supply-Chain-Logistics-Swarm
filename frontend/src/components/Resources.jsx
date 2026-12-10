import { useState } from 'react'
import { api } from '../api'

function back(u) {
  if (u.status !== 'dispatched') return 'Available'
  const m = Math.ceil(u.free_in_s / 60)
  return `Out to ${u.target}, back in ${m} min`
}

function UnitTable({ caption, units }) {
  return (
    <table className="table">
      <caption>{caption}</caption>
      <thead><tr><th scope="col">Unit</th><th scope="col">Base</th><th scope="col">Status</th></tr></thead>
      <tbody>
        {units.map((u) => (
          <tr key={u.id} className={u.status === 'dispatched' ? 'is-out' : ''}>
            <td className="code">{u.id}{u.grade && <span className="sub">{u.grade}</span>}</td>
            <td>{u.base}</td>
            <td>{back(u)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function Resources({ world }) {
  const [road, setRoad] = useState('')
  const [error, setError] = useState('')
  if (!world) return null

  const ambulances = world.units.filter((u) => u.kind === 'ambulance')
  const rescue = world.units.filter((u) => u.kind !== 'ambulance')
  const closed = world.roads.filter((r) => r.blocked)
  const open = world.roads.filter((r) => !r.blocked)
  const names = Object.fromEntries(world.districts.map((d) => [d.code, d.name]))

  const toggle = async (id, closedNow) => {
    setError('')
    try {
      await api.setRoad(id, closedNow)
      setRoad('')
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="resources">
      <h2 className="sr-only">Regional roads, shelters, and response units</h2>
      <section>
        <h3>Road closures</h3>
        {closed.length === 0 && <p className="muted">All monitored highways are open.</p>}
        <ul className="closed-roads">
          {closed.map((r) => (
            <li key={r.id}>
              <span><strong>{names[r.a]} to {names[r.b]}</strong><span className="sub">{r.reason}</span></span>
              <button type="button" className="btn btn-quiet" aria-label={`Reopen road ${r.id}`} onClick={() => toggle(r.id, false)}>Reopen</button>
            </li>
          ))}
        </ul>
        <form className="inline-form" onSubmit={(e) => { e.preventDefault(); if (road) toggle(road, true) }}>
          <label htmlFor="road-select">Close a road</label>
          <select id="road-select" value={road} onChange={(e) => setRoad(e.target.value)}>
            <option value="">Choose a road</option>
            {open.map((r) => <option key={r.id} value={r.id}>{names[r.a]} to {names[r.b]} ({r.km} km)</option>)}
          </select>
          <button className="btn" disabled={!road}>Close road</button>
        </form>
        {error && <p className="error">{error}</p>}
      </section>

      <section>
        <h3>Relief camps</h3>
        <ul className="camps">
          {world.shelters.map((s) => {
            const pct = Math.round((s.occupied / s.capacity) * 100)
            return (
              <li key={s.id}>
                <div className="camp-row">
                  <span>{s.name}<span className="sub">{s.district}</span></span>
                  <span className="num">{s.occupied} / {s.capacity}</span>
                </div>
                <div className="bar" role="img" aria-label={`${pct}% full`}>
                  <span style={{ width: `${pct}%` }} className={pct >= 90 ? 'full' : pct >= 70 ? 'high' : ''} />
                </div>
              </li>
            )
          })}
        </ul>
      </section>

      <section>
        <UnitTable caption="Ambulances" units={ambulances} />
        <UnitTable caption="Rescue boats and Fire and Rescue teams" units={rescue} />
      </section>
    </div>
  )
}
