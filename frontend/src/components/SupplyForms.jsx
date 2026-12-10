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

export function ReliefFields({ relief, setRelief, districts }) {
  return (
    <div className="fields">
      <label>Target Karnataka district
        <select value={relief.district} onChange={(e) => setRelief({ ...relief, district: e.target.value })}>
          {districts.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
        </select>
      </label>
      <label>Relief item type
        <select value={relief.item_type} onChange={(e) => setRelief({ ...relief, item_type: e.target.value })}>
          {ITEMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <label>Quantity (units)
        <input type="number" min="1" max="5000" required value={relief.quantity}
          onChange={(e) => setRelief({ ...relief, quantity: e.target.value })} />
      </label>
      <fieldset>
        <legend>Priority</legend>
        <div className="choice">
          {PRIORITIES.map(([v, l]) => (
            <label key={v}>
              <input type="radio" name="priority" value={v} checked={relief.priority === v}
                onChange={(e) => setRelief({ ...relief, priority: e.target.value })} />
              {l}
            </label>
          ))}
        </div>
      </fieldset>
      <label>Delivery note
        <textarea rows={2} maxLength={300} value={relief.note}
          onChange={(e) => setRelief({ ...relief, note: e.target.value })}
          placeholder="Urgent water & purification kits for flooded relief camp" />
      </label>
      <label>Requested by
        <input maxLength={80} value={relief.requester}
          onChange={(e) => setRelief({ ...relief, requester: e.target.value })}
          placeholder="Kodagu District EOC" />
      </label>
    </div>
  )
}

export function HazardFields({ hazard, setHazard, districts, openRoads, names }) {
  return (
    <div className="fields">
      <label>Affected district
        <select value={hazard.district} onChange={(e) => setHazard({ ...hazard, district: e.target.value })}>
          {districts.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
        </select>
      </label>
      <fieldset>
        <legend>Hazard type</legend>
        <div className="choice">
          {HAZARDS.map(([v, l]) => (
            <label key={v}>
              <input type="radio" name="sim-hazard" value={v} checked={hazard.hazard === v}
                onChange={(e) => setHazard({ ...hazard, hazard: e.target.value })} />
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
              <input type="radio" name="sim-level" value={v} checked={hazard.level === v}
                onChange={(e) => setHazard({ ...hazard, level: e.target.value })} />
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
        <textarea rows={2} maxLength={300} value={hazard.note}
          onChange={(e) => setHazard({ ...hazard, note: e.target.value })}
          placeholder="Flash flood blocking ghat highway mid-convoy" />
      </label>
    </div>
  )
}
