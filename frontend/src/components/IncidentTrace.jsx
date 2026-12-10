import { AGENT_LABEL, providerLabel, seconds } from '../format'

const SEQUENCE = ['Hazard analyst', 'Logistics planner', 'Medical officer', 'Incident commander']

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

export default function IncidentTrace({ incident }) {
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
