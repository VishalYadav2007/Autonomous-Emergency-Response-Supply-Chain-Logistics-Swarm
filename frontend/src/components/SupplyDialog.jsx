import { useEffect, useRef, useState } from 'react'
import { api } from '../api'

const ITEMS = [
  ['water_kits', 'Water & Purification Kits'],
  ['food_mres', 'Food / MRE Rations'],
  ['medical_supplies', 'Emergency Medical Kits'],
]
const PRIORITIES = [
  ['critical', 'Critical'],
  ['high', 'High'],
  ['normal', 'Normal'],
]
const HAZARDS = [
  ['flood', 'Flood'],
  ['landslide', 'Landslide'],
  ['heavy_rain', 'Heavy rain'],
]
const LEVELS = ['Yellow', 'Orange', 'Red']

export default function SupplyDialog({ open, mode = 'relief', onModeChange, onClose, world, onSubmitted }) {
  const ref = useRef(null)
  const [relief, setRelief] = useState({
    district: 'MGK',
    item_type: 'water_kits',
    quantity: 120,
    priority: 'critical',
    note: '',
    requester: '',
  })
  const [hazard, setHazard] = useState({
    district: 'MGK',
    hazard: 'landslide',
    level: 'Red',
    road_id: '',
    note: '',
  })
  const [formError, setFormError] = useState('')

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])

  const handleClose = () => {
    setFormError('')
    onClose()
  }

  const switchMode = (next) => {
    setFormError('')
    onModeChange?.(next)
  }

  const openRoads = (world?.roads || []).filter((r) => !r.blocked)
  const names = Object.fromEntries((world?.districts || []).map((d) => [d.code, d.name]))

  const submit = (e) => {
    e.preventDefault()
    setFormError('')
    if (mode === 'relief') {
      const qty = Number(relief.quantity)
      if (!Number.isInteger(qty) || qty < 1 || qty > 5000) {
        setFormError('Quantity must be a whole number between 1 and 5000.')
        return
      }
      const pending = api.createReliefRequest({
        ...relief,
        quantity: qty,
        note: relief.note.trim(),
        requester: relief.requester.trim(),
      }).then((req) => ({
        notice: `Relief request ${req.id}: ${req.allocated_qty}/${req.quantity} allocated (${req.status}).`,
      }))
      onSubmitted(pending, 'supply')
      setRelief({ ...relief, note: '' })
    } else {
      const payload = {
        ...hazard,
        road_id: hazard.road_id || null,
        note: hazard.note.trim(),
      }
      const pending = api.triggerHazard(payload).then((res) => {
        const rr = res.rerouted?.length || 0
        return {
          incident: res.incident,
          notice: rr > 0
            ? `Hazard triggered (${res.closed_roads.join(', ') || hazard.district}). Watchdog rerouted ${rr} supply dispatch(es).`
            : `Hazard triggered in ${names[hazard.district] || hazard.district}.`,
        }
      })
      onSubmitted(pending, hazard.road_id ? 'supply' : 'feed')
      setHazard({ ...hazard, note: '' })
    }
    onClose()
  }

  return (
    <dialog ref={ref} className="dialog" onClose={handleClose} aria-labelledby="supply-dialog-title">
      <form onSubmit={submit}>
        <header className="dialog-head">
          <h2 id="supply-dialog-title">
            {mode === 'relief' ? 'Request emergency relief' : 'Simulate hazard / roadblock'}
          </h2>
          <button type="button" className="btn btn-quiet" onClick={handleClose}>Cancel</button>
        </header>

        <div className="segmented" role="group" aria-label="Action mode">
          <button type="button" aria-pressed={mode === 'relief'} onClick={() => switchMode('relief')}>
            Relief request
          </button>
          <button type="button" aria-pressed={mode === 'hazard'} onClick={() => switchMode('hazard')}>
            Hazard / roadblock
          </button>
        </div>

        {mode === 'relief' ? (
          <div className="fields">
            <label>Target Karnataka district
              <select value={relief.district} onChange={(e) => setRelief({ ...relief, district: e.target.value })}>
                {world?.districts.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
              </select>
            </label>
            <label>Relief item type
              <select value={relief.item_type} onChange={(e) => setRelief({ ...relief, item_type: e.target.value })}>
                {ITEMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
            <label>Quantity (units)
              <input
                type="number"
                min="1"
                max="5000"
                required
                value={relief.quantity}
                onChange={(e) => setRelief({ ...relief, quantity: e.target.value })}
              />
            </label>
            <fieldset>
              <legend>Priority</legend>
              <div className="choice">
                {PRIORITIES.map(([v, l]) => (
                  <label key={v}>
                    <input
                      type="radio"
                      name="priority"
                      value={v}
                      checked={relief.priority === v}
                      onChange={(e) => setRelief({ ...relief, priority: e.target.value })}
                    />
                    {l}
                  </label>
                ))}
              </div>
            </fieldset>
            <label>Delivery note
              <textarea
                rows={2}
                maxLength={300}
                value={relief.note}
                onChange={(e) => setRelief({ ...relief, note: e.target.value })}
                placeholder="Urgent water & purification kits for flooded relief camp"
              />
            </label>
            <label>Requested by
              <input
                maxLength={80}
                value={relief.requester}
                onChange={(e) => setRelief({ ...relief, requester: e.target.value })}
                placeholder="Kodagu District EOC"
              />
            </label>
          </div>
        ) : (
          <div className="fields">
            <label>Affected district
              <select value={hazard.district} onChange={(e) => setHazard({ ...hazard, district: e.target.value })}>
                {world?.districts.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
              </select>
            </label>
            <fieldset>
              <legend>Hazard type</legend>
              <div className="choice">
                {HAZARDS.map(([v, l]) => (
                  <label key={v}>
                    <input
                      type="radio"
                      name="sim-hazard"
                      value={v}
                      checked={hazard.hazard === v}
                      onChange={(e) => setHazard({ ...hazard, hazard: e.target.value })}
                    />
                    {l}
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend>Severity level</legend>
              <div className="choice">
                {LEVELS.map((v) => (
                  <label key={v} className={`lvl-choice lvl-${v}`}>
                    <input
                      type="radio"
                      name="sim-level"
                      value={v}
                      checked={hazard.level === v}
                      onChange={(e) => setHazard({ ...hazard, level: e.target.value })}
                    />
                    {v}
                  </label>
                ))}
              </div>
            </fieldset>
            <label>Block specific highway (optional, triggers Watchdog reroute)
              <select value={hazard.road_id} onChange={(e) => setHazard({ ...hazard, road_id: e.target.value })}>
                <option value="">Auto-select corridor near district</option>
                {openRoads.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id}: {names[r.a] || r.a} to {names[r.b] || r.b} ({r.km} km)
                  </option>
                ))}
              </select>
            </label>
            <label>Event description
              <textarea
                rows={2}
                maxLength={300}
                value={hazard.note}
                onChange={(e) => setHazard({ ...hazard, note: e.target.value })}
                placeholder="Flash flood blocking ghat highway mid-convoy"
              />
            </label>
          </div>
        )}

        {formError && <p className="error" role="alert">{formError}</p>}

        <footer className="dialog-foot">
          <button type="submit" className="btn btn-primary">
            {mode === 'relief' ? 'Dispatch relief swarm' : 'Trigger hazard event'}
          </button>
        </footer>
      </form>
    </dialog>
  )
}
