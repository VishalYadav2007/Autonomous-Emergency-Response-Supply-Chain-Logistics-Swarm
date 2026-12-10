import { useEffect, useReducer, useRef } from 'react'
import { wsUrl } from './api'

const initial = {
  connected: false,
  world: null,
  sensors: [],
  incidents: [],
  stats: null,
  llm: null,
  services: null,
  simulation: null,
  thoughts: [],
}

function upsert(list, incident) {
  const rest = list.filter((i) => i.id !== incident.id)
  return [incident, ...rest].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 80)
}

function upsertThought(list, thought) {
  const rest = list.filter((t) => t.id !== thought.id)
  return [thought, ...rest].slice(0, 80)
}

function upsertRequest(supply, req) {
  if (!supply) return supply
  const rest = (supply.requests || []).filter((r) => r.id !== req.id)
  return { ...supply, requests: [req, ...rest].slice(0, 40) }
}

function upsertDispatch(supply, disp) {
  if (!supply) return supply
  const rest = (supply.dispatches || []).filter((d) => d.id !== disp.id)
  return { ...supply, dispatches: [disp, ...rest].slice(0, 50) }
}

function reducer(state, msg) {
  switch (msg.type) {
    case 'connected':
      return { ...state, connected: msg.value }
    case 'snapshot':
      return {
        ...state,
        world: msg.world,
        sensors: msg.sensors,
        incidents: msg.incidents,
        stats: msg.stats,
        llm: msg.llm,
        services: msg.services || null,
        simulation: msg.simulation,
        thoughts: msg.world?.supply?.agent_thoughts || [],
      }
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
      return {
        ...state,
        world: msg.world,
        thoughts: msg.world?.supply?.agent_thoughts || state.thoughts,
      }
    case 'agent.thought':
      return { ...state, thoughts: upsertThought(state.thoughts, msg.thought) }
    case 'supply.request.started':
    case 'supply.request.completed':
      return {
        ...state,
        world: state.world ? { ...state.world, supply: upsertRequest(state.world.supply, msg.request) } : state.world,
      }
    case 'supply.dispatch.rerouted':
      return {
        ...state,
        world: state.world ? { ...state.world, supply: upsertDispatch(state.world.supply, msg.dispatch) } : state.world,
      }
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
