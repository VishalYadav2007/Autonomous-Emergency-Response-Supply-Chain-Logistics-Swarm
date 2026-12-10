import { HAZARD_LABEL, minutes, time } from '../format'
import IncidentTrace from './IncidentTrace'

function Observation({ incident }) {
  const s = incident.sensor
  if (s) {
    return (
      <dl className="facts">
        <dt>Station</dt><dd>{s.station} ({s.type === 'river_gauge' ? 'river gauge' : 'rain gauge'})</dd>
        <dt>Reading</dt><dd className="num">{s.reading} {s.unit}</dd>
        {s.danger != null && <><dt>Marks</dt><dd className="num">warning {s.warning} m, danger {s.danger} m</dd></>}
        <dt>Rule check</dt><dd>{incident.assessment.basis}</dd>
      </dl>
    )
  }
  return (
    <dl className="facts">
      <dt>Reported by</dt><dd>{incident.report?.reporter}</dd>
      <dt>Note</dt><dd>{incident.report?.note || 'None given'}</dd>
      <dt>Level given</dt><dd>{incident.report?.level}</dd>
    </dl>
  )
}

function Assignments({ plan }) {
  const units = [
    ...plan.ambulances.map((u) => ({ ...u, role: `Ambulance ${u.grade || ''}`.trim() })),
    ...plan.rescue_units.map((u) => ({ ...u, role: u.id.startsWith('BOAT') ? 'Rescue boat' : 'Fire and Rescue team' })),
  ]
  return (
    <>
      {units.length > 0 && (
        <table className="table">
          <caption>Units sent</caption>
          <thead><tr><th scope="col">Unit</th><th scope="col">Type</th><th scope="col">From</th><th scope="col" className="num">ETA</th></tr></thead>
          <tbody>
            {units.map((u) => (
              <tr key={u.id}>
                <td className="code">{u.id}</td><td>{u.role}</td><td>{u.district}</td>
                <td className="num">{minutes(u.eta_min)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {plan.shelters.length > 0 && (
        <table className="table">
          <caption>Relief camps</caption>
          <thead><tr><th scope="col">Camp</th><th scope="col" className="num">People</th><th scope="col" className="num">Travel</th></tr></thead>
          <tbody>
            {plan.shelters.map((s) => (
              <tr key={s.id}>
                <td>{s.name}<span className="sub">{s.id}</span></td>
                <td className="num">{s.people}</td>
                <td className="num">{minutes(s.eta_min)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {plan.road_closures.length > 0 && (
        <p className="closures">Roads closed by this incident: {plan.road_closures.join(', ')}</p>
      )}
    </>
  )
}

export default function IncidentDetail({ incident }) {
  if (!incident) {
    return (
      <div className="detail-empty">
        <h2>No incident selected</h2>
        <p>Pick one from the list, or use Report incident to send a field report through the response team.</p>
      </div>
    )
  }
  const processing = incident.status === 'processing'
  return (
    <article className="detail">
      <header className={`detail-head lvl-${incident.level}`}>
        <div className="detail-title">
          <h2>{HAZARD_LABEL[incident.assessment.hazard]} in {incident.district_name}</h2>
          <span className={`level-tag lvl-${incident.level}`}>{incident.level} alert</span>
        </div>
        <p className="detail-sub">
          {incident.id}, {incident.source === 'sensor' ? 'gauge network' : 'field report'}, {time(incident.created_at)}
          {incident.total_ms != null && `, decided in ${incident.total_ms < 1000 ? `${incident.total_ms} ms` : `${(incident.total_ms / 1000).toFixed(1)} s`}`}
        </p>
      </header>
      <section><h3>Observation</h3><Observation incident={incident} /></section>
      <section>
        <h3>Dispatch order</h3>
        {processing
          ? <p className="order order-pending" aria-live="polite">The response team is working on this incident.</p>
          : <blockquote className="order">{incident.order}</blockquote>}
        {!processing && incident.plan && <Assignments plan={incident.plan} />}
      </section>
      <section><h3>How the decision was made</h3><IncidentTrace incident={incident} /></section>
    </article>
  )
}
