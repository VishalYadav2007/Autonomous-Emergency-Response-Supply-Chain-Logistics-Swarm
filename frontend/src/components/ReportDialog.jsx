import { useEffect, useRef, useState } from 'react'
import { api } from '../api'

const HAZARDS = [['flood', 'Flood'], ['landslide', 'Landslide'], ['heavy_rain', 'Heavy rain']]
const LEVELS = ['Yellow', 'Orange', 'Red']

export default function ReportDialog({ open, onClose, world, sensors, onSubmitted }) {
  const ref = useRef(null)
  const [mode, setMode] = useState('report')
  const [form, setForm] = useState({ district: 'BLR', hazard: 'flood', level: 'Red', note: '', reporter: '' })
  const [reading, setReading] = useState({ sensor_id: 'RG-MYR', value: '' })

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

  const sensor = sensors.find((s) => s.id === reading.sensor_id)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = (e) => {
    e.preventDefault()
    setFormError('')
    if (mode === 'reading') {
      const val = Number(reading.value)
      if (!Number.isFinite(val) || val < 0 || val > 1000) {
        setFormError('Reading must be between 0 and 1000.')
        return
      }
    }
    const pending = mode === 'report'
      ? api.reportIncident({ ...form, note: form.note.trim(), reporter: form.reporter.trim() }).then((inc) => ({ incident: inc }))
      : api.submitReading({ sensor_id: reading.sensor_id, value: Number(reading.value) }).then((res) => (
        res.incident
          ? { incident: res.incident }
          : { notice: `Logged ${res.reading.value} ${res.reading.unit} at ${sensor.station}. Below the warning mark, so no incident was opened.` }
      ))
    onSubmitted(pending)
    setForm({ ...form, note: '' })
    setReading({ ...reading, value: '' })
    onClose()
  }
  return (
    <dialog ref={ref} className="dialog" onClose={handleClose} aria-labelledby="report-title">
      <form onSubmit={submit}>
        <header className="dialog-head">
          <h2 id="report-title">Report incident</h2>
          <button type="button" className="btn btn-quiet" onClick={handleClose}>Cancel</button>
        </header>

        <div className="segmented" role="group" aria-label="Report type">
          <button type="button" aria-pressed={mode === 'report'} onClick={() => { setMode('report'); setFormError('') }}>Field report</button>
          <button type="button" aria-pressed={mode === 'reading'} onClick={() => { setMode('reading'); setFormError('') }}>Gauge reading</button>
        </div>

        {mode === 'report' ? (
          <div className="fields">
            <label>District
              <select value={form.district} onChange={set('district')}>
                {world?.districts.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
              </select>
            </label>
            <fieldset>
              <legend>Hazard</legend>
              <div className="choice">
                {HAZARDS.map(([v, l]) => (
                  <label key={v}><input type="radio" name="hazard" value={v} checked={form.hazard === v}
                    onChange={set('hazard')} />{l}</label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend>Alert level</legend>
              <div className="choice">
                {LEVELS.map((v) => (
                  <label key={v} className={`lvl-choice lvl-${v}`}>
                    <input type="radio" name="level" value={v} checked={form.level === v} onChange={set('level')} />{v}
                  </label>
                ))}
              </div>
            </fieldset>
            <label>What is happening
              <textarea rows={3} maxLength={400} value={form.note} onChange={set('note')}
                placeholder="Water entering houses near the market road, about 60 families stranded" />
            </label>
            <label>Reported by
              <input value={form.reporter} onChange={set('reporter')} maxLength={80} placeholder="Village officer, Mysuru" />
            </label>
          </div>
        ) : (
          <div className="fields">
            <label>Gauge station
              <select value={reading.sensor_id} onChange={(e) => setReading({ ...reading, sensor_id: e.target.value })}>
                {sensors.map((s) => (
                  <option key={s.id} value={s.id}>{s.station}, {s.type === 'river_gauge' ? 'river' : 'rain'}</option>
                ))}
              </select>
            </label>
            <label>{sensor?.type === 'river_gauge' ? 'Water level (m)' : 'Rainfall in last 24 hours (mm)'}
              <input type="number" step="0.01" min="0" required value={reading.value}
                onChange={(e) => setReading({ ...reading, value: e.target.value })} />
            </label>
            <p className="hint">
              {sensor?.type === 'river_gauge'
                ? `Warning mark ${sensor.warning} m, danger mark ${sensor.danger} m.`
                : 'IMD bands: heavy from 64.5 mm, very heavy from 115.6 mm, extremely heavy from 204.5 mm.'}
            </p>
          </div>
        )}

        {formError && <p className="error" role="alert">{formError}</p>}

        <footer className="dialog-foot">
          <button className="btn btn-primary">
            {mode === 'report' ? 'Send report' : 'Submit reading'}
          </button>
        </footer>
      </form>
    </dialog>
  )
}
