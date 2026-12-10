import { AGENT_LABEL, HAZARD_LABEL, minutes, providerLabel, seconds, time } from '../format'

const SEQUENCE = ['Hazard analyst', 'Logistics planner', 'Medical officer', 'Incident commander']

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

function StepBody({ step }) {
  const o = step.output || {}
  if (step.agent === 'Hazard analyst') {
    return (
      <>
        <p>{o.summary}</p>
        <p className="muted">
          Level {o.level}, {o.evacuees} people to move
          {o.road_closures?.length ? `, closing ${o.road_closures.join(' and ')}` : ''}.
        </p>
      </>
    )
  }
  if (step.agent === 'Incident commander') {
    return <p className="muted">Units reserved and camp places booked before the order was issued.</p>
  }
  return <p>{o.reasoning}</p>
}

function Trace({ incident }) {
  const byAgent = Object.fromEntries(incident.trace.map((s) => [s.agent, s]))
  const skipped = incident.status !== 'processing' && !byAgent['Logistics planner']
  return (
    <ol className="trace">
      {SEQUENCE.map((agent, idx) => {
        const step = byAgent[agent]
        const isSkipped = skipped && (agent === 'Logistics planner' || agent === 'Medical officer')
        const state = isSkipped ? 'skipped' : step?.status === 'done' ? 'done' : step ? 'running' : 'waiting'
        return (
          <li key={agent} className={`step step-${state}`}>
            <span className="step-no" aria-hidden="true">{idx + 1}</span>
            <div className="step-main">
              <div className="step-head">
                <h4>{AGENT_LABEL[agent]}</h4>
                <span className="step-meta">
                  {state === 'done' && <>{providerLabel(step)}, {seconds(step.latency_ms)}</>}
                  {state === 'running' && 'Working'}
                  {state === 'waiting' && 'Waiting'}
                  {state === 'skipped' && 'Not needed'}
                </span>
              </div>
              <p className="step-role">{agent}</p>
              {state === 'done' && <StepBody step={step} />}
              {state === 'skipped' && <p className="muted">No dispatch below Orange alert.</p>}
              {state === 'done' && step.notes?.length > 0 && (
                <ul className="checks" aria-label="Corrections">
                  {step.notes.map((n, k) => <li key={k}>{n}</li>)}
                </ul>
              )}
              {state === 'done' && step.errors?.length > 0 && (
                <p className="fallback">Model unavailable, rule engine answered: {step.errors[0]}</p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function Assignments({ plan }) {
  const units = [...plan.ambulances.map((u) => ({ ...u, role: `Ambulance ${u.grade || ''}`.trim() })),
    ...plan.rescue_units.map((u) => ({ ...u, role: u.id.startsWith('BOAT') ? 'Rescue boat' : 'Fire and Rescue team' }))]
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
          {incident.total_ms != null && `, decided in ${seconds(incident.total_ms)}`}
        </p>
      </header>

      <section>
        <h3>Observation</h3>
        <Observation incident={incident} />
      </section>

      <section>
        <h3>Dispatch order</h3>
        {processing
          ? <p className="order order-pending">The response team is working on this incident.</p>
          : <blockquote className="order">{incident.order}</blockquote>}
        {!processing && incident.plan && <Assignments plan={incident.plan} />}
      </section>

      <section>
        <h3>How the decision was made</h3>
        <Trace incident={incident} />
      </section>
    </article>
  )
}
