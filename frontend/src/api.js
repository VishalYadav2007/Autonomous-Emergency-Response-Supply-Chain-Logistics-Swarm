const API = (import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || '').replace(/\/+$/, '')

export function wsUrl() {
  const base = API || window.location.origin
  return base.replace(/^http/, 'ws') + '/ws/live'
}

async function request(path, options = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join('; ') : body.detail
    throw new Error(detail || `Request failed (${res.status})`)
  }
  return body
}

export const api = {
  reportIncident: (data) => request('/api/incidents', { method: 'POST', body: JSON.stringify(data) }),
  submitReading: (data) => request('/api/readings', { method: 'POST', body: JSON.stringify(data) }),
  setSimulation: (running) => request('/api/simulation', { method: 'POST', body: JSON.stringify({ running }) }),
  setRoad: (id, closed) => request(`/api/roads/${id}`, { method: 'POST', body: JSON.stringify({ closed }) }),
  createReliefRequest: (data) => request('/api/supply/requests', { method: 'POST', body: JSON.stringify(data) }),
  triggerHazard: (data) => request('/api/hazards/trigger', { method: 'POST', body: JSON.stringify(data) }),
  runWatchdog: () => request('/api/supply/watchdog/check', { method: 'POST' }),
  reset: () => request('/api/reset', { method: 'POST' }),
}
