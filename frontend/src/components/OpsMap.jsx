import { useEffect, useMemo } from 'react'
import { MapContainer, TileLayer, Polyline, CircleMarker, Circle, Tooltip, useMap } from 'react-leaflet'
import { LEVEL_COLOR, HAZARD_LABEL } from '../format'

const KERALA_BOUNDS = [[8.35, 74.95], [12.6, 77.1]]
const ZONE_RADIUS = { Yellow: 7000, Orange: 11000, Red: 16000 }
const ROUTE = '#0B5C7A'
const EVAC = '#5B3F8C'

function FlyTo({ target }) {
  const map = useMap()
  useEffect(() => {
    if (target && !map.getBounds().pad(-0.1).contains(target)) map.panTo(target, { duration: 0.6 })
  }, [target, map])
  return null
}

function FitKerala() {
  const map = useMap()
  useEffect(() => {
    map.fitBounds(KERALA_BOUNDS, { padding: [8, 8] })
  }, [map])
  return null
}

export default function OpsMap({ world, sensors, incidents, selected, onSelect }) {
  const pos = useMemo(() => {
    const p = {}
    world?.districts.forEach((d) => { p[d.code] = [d.lat, d.lon] })
    return p
  }, [world])

  // Spread gauges around their district HQ so they don't overlap the district marker.
  const sensorPos = useMemo(() => {
    const count = {}
    return sensors.map((s) => {
      const n = (count[s.district] = (count[s.district] || 0) + 1)
      const angle = (n * 2.4) % (2 * Math.PI)
      const base = pos[s.district] || [0, 0]
      return [base[0] + 0.09 * Math.sin(angle), base[1] + 0.11 * Math.cos(angle)]
    })
  }, [sensors, pos])

  const target = selected && pos[selected.district]
  const zones = incidents.filter((i) => i.level !== 'Green' && i.status !== 'monitoring').slice(0, 10)
  const unitRoutes = selected?.plan ? [...selected.plan.ambulances, ...selected.plan.rescue_units] : []
  const evacRoutes = selected?.plan ? selected.plan.shelters : []

  if (!world) return <div className="map-empty">Loading map</div>

  return (
    <MapContainer bounds={KERALA_BOUNDS} zoomSnap={0.25} zoomControl={false} className="map">
      <FitKerala />
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
        attribution='Basemap &copy; Esri, HERE, Garmin, OpenStreetMap contributors'
        maxZoom={16}
      />
      {world.roads.map((r) => (
        <Polyline
          key={r.id}
          positions={[pos[r.a], pos[r.b]]}
          pathOptions={r.blocked
            ? { color: LEVEL_COLOR.Red, weight: 4, dashArray: '2 7', lineCap: 'round' }
            : { color: '#7D8A96', weight: 2.5, opacity: 0.7 }}
        >
          <Tooltip sticky>
            {r.id}: {r.km} km{r.ghat ? ', ghat road' : ''}
            {r.blocked && <><br /><strong>Closed:</strong> {r.reason}</>}
          </Tooltip>
        </Polyline>
      ))}

      {evacRoutes.map((s) => s.path?.length > 1 && (
        <Polyline key={`e-${s.id}`} positions={s.path.map((c) => pos[c])}
          pathOptions={{ color: EVAC, weight: 4, dashArray: '8 6', opacity: 0.9 }} />
      ))}
      {unitRoutes.map((u) => u.path?.length > 1 && (
        <Polyline key={`u-${u.id}`} positions={u.path.map((c) => pos[c])}
          pathOptions={{ color: ROUTE, weight: 5, opacity: 0.85 }}>
          <Tooltip sticky>{u.id} from {u.district}, {Math.round(u.eta_min)} min</Tooltip>
        </Polyline>
      ))}

      {zones.map((i) => (
        <Circle
          key={i.id}
          center={pos[i.district]}
          radius={ZONE_RADIUS[i.level] || 6000}
          eventHandlers={{ click: () => onSelect(i.id) }}
          pathOptions={{
            color: LEVEL_COLOR[i.level],
            fillColor: LEVEL_COLOR[i.level],
            fillOpacity: selected?.id === i.id ? 0.28 : 0.12,
            weight: selected?.id === i.id ? 3 : 1,
          }}
        >
          <Tooltip>{i.id}: {i.level} {HAZARD_LABEL[i.assessment.hazard]?.toLowerCase()}, {i.district_name}</Tooltip>
        </Circle>
      ))}

      {sensors.map((s, idx) => (
        <CircleMarker
          key={s.id}
          center={sensorPos[idx]}
          radius={4.5}
          pathOptions={{
            color: '#fff', weight: 1.5, fillOpacity: 1,
            fillColor: s.latest ? LEVEL_COLOR[s.latest.level] : '#A9B4BD',
          }}
        >
          <Tooltip>
            <strong>{s.station}</strong><br />
            {s.type === 'river_gauge' ? 'River gauge' : 'Rain gauge'}
            {s.latest ? `: ${s.latest.value} ${s.latest.unit}` : ': no reading yet'}
          </Tooltip>
        </CircleMarker>
      ))}

      {world.districts.map((d) => (
        <CircleMarker key={d.code} center={[d.lat, d.lon]} radius={3.5}
          pathOptions={{ color: '#16212B', weight: 1.5, fillColor: '#fff', fillOpacity: 1 }}>
          <Tooltip permanent direction="right" offset={[6, 0]} className="district-label">{d.name}</Tooltip>
        </CircleMarker>
      ))}

      <FlyTo target={target} />
    </MapContainer>
  )
}
