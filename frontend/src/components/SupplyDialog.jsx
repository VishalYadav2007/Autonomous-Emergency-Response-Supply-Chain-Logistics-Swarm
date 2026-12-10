import { useState } from 'react'
import { api } from '../api'
import { useDialogA11y } from '../useDialogA11y'
import { HazardFields, ReliefFields } from './SupplyForms'

export default function SupplyDialog({ open, mode = 'relief', onModeChange, onClose, world, onSubmitted }) {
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

  const handleClose = () => {
    setFormError('')
    onClose()
  }

  const ref = useDialogA11y(open, handleClose)
  const districts = world?.districts || []
  const openRoads = (world?.roads || []).filter((r) => !r.blocked)
  const names = Object.fromEntries(districts.map((d) => [d.code, d.name]))

  const switchMode = (next) => {
    setFormError('')
    onModeChange?.(next)
  }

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
      const pending = api.triggerHazard({
        ...hazard,
        road_id: hazard.road_id || null,
        note: hazard.note.trim(),
      }).then((res) => {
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
    handleClose()
  }

  return (
    <dialog ref={ref} role="dialog" aria-modal="true" className="dialog" onClose={handleClose} aria-labelledby="supply-dialog-title">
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

        {mode === 'relief'
          ? <ReliefFields relief={relief} setRelief={setRelief} districts={districts} />
          : <HazardFields hazard={hazard} setHazard={setHazard} districts={districts} openRoads={openRoads} names={names} />}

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
