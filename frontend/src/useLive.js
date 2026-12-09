import { useEffect, useReducer, useRef } from 'react'
import { wsUrl } from './api'

const initial = {
  connected: false,
  world: null,
  sensors: [],
  incidents: [],
  stats: null,
  llm: null,
  simulation: null,
}

function upsert(list, incident) {
  const rest = list.filter((i) => i.id !== incident.id)
  return [incident, ...rest].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 80)
}

function reducer(state, msg) {
  switch (msg.type) {
    case 'connected':
      return { ...state, connected: msg.value }
    case 'snapshot':
      return { ...state, world: msg.world, sensors: msg.sensors, incidents: msg.incidents,
        stats: msg.stats, llm: msg.llm, simulation: msg.simulation }
    case 'incident.started':
      return { ...state, incidents: upsert(state.incidents, msg.incident) }
    case 'incident.completed': {
      const stats = state.stats && {
        ...state.stats,
        total: state.stats.total + 1,
        avg_ms: Math.round((state.stats.avg_ms * state.stats.total + (msg.incident.total_ms || 0)) / (state.stats.total + 1)),
      }
      return { ...state, stats, incidents: upsert(state.incidents, msg.incident) }
    }
    case 'incident.step':
      return {
        ...state,
        incidents: state.incidents.map((i) => {
          if (i.id !== msg.incident_id) return i
          const trace = i.trace.filter((s) => s.agent !== msg.step.agent).concat(msg.step)
          return { ...i, trace }
        }),
      }
    case 'world':
      return { ...state, world: msg.world }
    case 'reading':
      return {
        ...state,
        sensors: state.sensors.map((s) => (s.id === msg.reading.sensor ? { ...s, latest: msg.reading } : s)),
      }
    case 'llm':
      return { ...state, llm: msg.llm }
    case 'simulation':
      return { ...state, simulation: msg.simulation }
    default:
      return state
  }
}

export function useLive() {
  const [state, dispatch] = useReducer(reducer, initial)
  const retry = useRef(0)

  useEffect(() => {
    let ws
    let timer
    let closed = false

    const connect = () => {
      ws = new WebSocket(wsUrl())
      ws.onopen = () => {
        retry.current = 0
        dispatch({ type: 'connected', value: true })
      }
      ws.onmessage = (e) => {
        try {
          dispatch(JSON.parse(e.data))
        } catch {
          /* ignore malformed frames */
        }
      }
      ws.onclose = () => {
        dispatch({ type: 'connected', value: false })
        if (closed) return
        const delay = Math.min(1000 * 2 ** retry.current, 15000)
        retry.current += 1
        timer = setTimeout(connect, delay)
      }
    }
    connect()
    return () => {
      closed = true
      clearTimeout(timer)
      ws?.close()
    }
  }, [])

  return state
}
