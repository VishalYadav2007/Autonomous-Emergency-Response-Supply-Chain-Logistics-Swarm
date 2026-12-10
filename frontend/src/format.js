export const LEVEL_COLOR = {
  Green: '#2E7D4F',
  Yellow: '#D4A900',
  Orange: '#E26A0C',
  Red: '#C42B2B',
}

export const HAZARD_LABEL = {
  flood: 'Flood',
  landslide: 'Landslide',
  heavy_rain: 'Heavy rain',
}

export const ITEM_LABEL = {
  water_kits: 'Water Kits',
  food_mres: 'Food / MREs',
  medical_supplies: 'Medical Kits',
}

export const PRIORITY_LABEL = {
  critical: 'Critical',
  high: 'High',
  normal: 'Normal',
}

export const AGENT_LABEL = {
  'Hazard analyst': 'Assess the hazard',
  'Logistics planner': 'Plan camps and rescue',
  'Medical officer': 'Assign ambulances',
  'Incident commander': 'Commit and issue order',
}

export function time(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function minutes(m) {
  if (m == null) return '–'
  if (m < 1) return 'on site'
  if (m < 60) return `${Math.round(m)} min`
  return `${Math.floor(m / 60)} h ${String(Math.round(m % 60)).padStart(2, '0')} min`
}

export function seconds(ms) {
  if (ms == null) return '–'
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

export function providerLabel(step) {
  if (!step || step.status === 'running') return 'Working'
  if (step.provider === 'gemini') return `Gemini (${step.model})`
  if (step.provider === 'ollama') return `Ollama (${step.model})`
  return 'Rule engine'
}

export function modelLabel(llm) {
  if (!llm) return '–'
  const p = llm.providers.find((x) => x.name === llm.active)
  if (llm.active === 'gemini') return `Gemini ${p?.model.replace('gemini-', '')}`
  if (llm.active === 'ollama') return `Ollama ${p?.model}`
  return 'Rule engine only'
}
