import { create } from 'zustand'
import { newNode, clamp, type Settings } from '../sim/scenarios.ts'
import { Forecast } from '../sim/aiControllers.ts'
import { Engine } from '../sim/engine.ts'
export const sim = new Engine()
export const useSim = create(() => ({ cfg: sim.cfg, revision: 0, tick: 0, focus: 0 }))
export function patch(p: Partial<Settings>) {
  sim.cfg = { ...sim.cfg, ...p }
  useSim.setState(s => ({ cfg: sim.cfg, focus: s.focus + (p.cam !== undefined ? 1 : 0) }))
}
export function refresh() { useSim.setState(s => ({ revision: s.revision + 1 })) }
export function pulse() { useSim.setState(s => ({ tick: s.tick + 1 })) }
export const selected = () => sim.nodes[sim.cfg.selected - 1]

export const legal = (x: number, z: number) => Math.abs(x) < 44 && Math.abs(z) < 28 && (
  (Math.abs(x) > 5.35 && Math.abs(z) > 12.28 && (Math.abs(z) < 16.7 || Math.abs(x) < 7.6)) ||
  (Math.abs(x) > 8.7 && Math.abs(z) < 1.94 && Math.abs(z) > 1.12))
export function deploy(x: number, z: number) {
  if (!legal(x, z) || sim.nodes.length >= 40) return
  const n = newNode(sim.nodes.length + 1, x, z)
  n.next = sim.t + .12 + n.id * .08; n.lastOK = sim.t; n.mode = sim.cfg.mode; n.fixed = sim.cfg.fixed
  sim.nodes.push(n)
  const f = new Forecast(sim.time, sim.cfg); f.predict(n, sim.time, sim.cfg)
  sim.forecasts.push(f)
  patch({ placing: false, selected: n.id }); refresh()
}
export function resizeNetwork(size: number) {
  const count = clamp(Math.round(size), 6, 40), selectedId = sim.cfg.selected
  if (count < sim.nodes.length) {
    sim.nodes.length = sim.forecasts.length = count
    sim.traces.length = Math.min(count, sim.traces.length)
    sim.radio.active = sim.radio.active.filter(p => p.node.id <= count)
    for (const i of sim.radio.frames.keys()) if (i > count) sim.radio.frames.delete(i)
    patch({ selected: Math.min(count, sim.cfg.selected) }); refresh()
  }
  while (sim.nodes.length < count) {
    const i = sim.nodes.length - 6
    deploy((i % 2 ? -1 : 1) * (10 + Math.floor(i / 4) * 3.86), (i % 4 < 2 ? -1 : 1) * 14.45)
  }
  if (selectedId <= count) patch({ selected: selectedId })
}
