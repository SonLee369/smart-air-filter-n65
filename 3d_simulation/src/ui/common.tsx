import { patch, sim, useSim } from '../store/useSimStore'
import type { Settings } from '../sim/scenarios.ts'
import type { ReactNode } from 'react'
export const fmt = (v: number, d = 1) => Number.isFinite(v) ? v.toFixed(d) : '—'
export function useText() {
  const en = useSim(s => s.cfg.en)
  return (vi: string, eng: string) => en ? eng : vi
}
export function useLive() {
  useSim(s => s.tick)
  useSim(s => s.revision)
  return useSim(s => s.cfg)
}
type NumericKey = { [K in keyof Settings]: Settings[K] extends number ? K : never }[keyof Settings]
export function Slider({ name, label, min, max, step = 1, unit = '', value, change }: { name?: NumericKey, label: ReactNode, min: number, max: number, step?: number, unit?: string, value?: number, change?: (n: number) => void }) {
  const v = value ?? (name ? sim.cfg[name] : 0)
  return <label className="slider"><span>{label}<b>{v}{unit}</b></span>
    <input type="range" min={min} max={max} step={step} value={v} style={{ background: 'linear-gradient(90deg,var(--cyan) ' + (100 * (v - min) / (max - min)) + '%,#314054 0)' }}
      onChange={e => { const n = +e.target.value; if (change) change(n); else if (name) patch({ [name]: n }) }} /></label>
}
export function Toggle({ on, change, children }: { on: boolean, change: () => void, children: ReactNode }) {
  return <button className="toggle" role="switch" aria-checked={on} onClick={change}>{children}<i /></button>
}
export function KPIs() {
  const nodes = sim.nodes.filter(n => n.status !== 'fault'), count = nodes.length || 1
  const avg = (key: 'pm' | 'out' | 'eta') => nodes.reduce((s, n) => s + n[key], 0) / count
  const sum = (key: 'power' | 'energy' | 'baseline') => sim.nodes.reduce((s, n) => s + n[key], 0)
  const baseline = sum('baseline'), saved = baseline - sum('energy')
  return { pm: avg('pm'), out: avg('out'), eta: avg('eta'), watts: sum('power'), saved, percent: 100 * saved / (baseline || 1), pdr: 100 * sim.radio.received / (sim.radio.sent || 1) }
}
