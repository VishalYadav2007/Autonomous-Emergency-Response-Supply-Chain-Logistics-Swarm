import { useState } from 'react'
import { useMap } from 'react-leaflet'

export default function MapControls({ bounds, zones, closedRoads, activeDispatches }) {
  const map = useMap()
  const [showSummary, setShowSummary] = useState(false)

  return (
    <>
      <div className="map-controls" role="group" aria-label="Map zoom and summary controls">
        <button
          type="button"
          className="map-btn"
          aria-label="Zoom in on Karnataka map"
          onClick={() => map.zoomIn()}
        >
          +
        </button>
        <button
          type="button"
          className="map-btn"
          aria-label="Zoom out on Karnataka map"
          onClick={() => map.zoomOut()}
        >
          −
        </button>
        <button
          type="button"
          className="map-btn"
          aria-label="Reset map view to Karnataka"
          onClick={() => map.fitBounds(bounds)}
        >
          Reset
        </button>
        <button
          type="button"
          className="map-btn"
          aria-expanded={showSummary}
          aria-controls="map-text-summary"
          aria-label="Toggle text summary of map hazards and routes"
          onClick={() => setShowSummary((v) => !v)}
        >
          {showSummary ? 'Hide list' : 'Map list'}
        </button>
      </div>

      {showSummary && (
        <div id="map-text-summary" className="map-text-summary" role="region" aria-label="Text alternative for map markers">
          <h3>Active map summary</h3>
          <p>{zones.length} active hazard zone(s), {closedRoads.length} closed highway(s), {activeDispatches.length} active supply convoy(s).</p>
          {zones.length > 0 && (
            <ul>
              {zones.slice(0, 5).map((z) => (
                <li key={z.id}>{z.district_name}: {z.level} {z.assessment.hazard.replace('_', ' ')}</li>
              ))}
            </ul>
          )}
          {closedRoads.length > 0 && (
            <ul>
              {closedRoads.map((r) => <li key={r.id}>Closed road {r.id}: {r.reason || 'blocked'}</li>)}
            </ul>
          )}
        </div>
      )}
    </>
  )
}
