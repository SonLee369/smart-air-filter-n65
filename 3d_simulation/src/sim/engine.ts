import { defaults, locations, newNode, rush, clamp } from './scenarios.ts'
import { Air, motor, W } from './airEngine.ts'
import { Traffic, signal } from './trafficEngine.ts'
import { Forecast } from './aiControllers.ts'
import { Radio } from './loraModel.ts'
import { apply, record, type RecordRow, type Replay } from './logs.ts'
export class Engine {
  logs: RecordRow[] = []
  traces: RecordRow[][] = []
  replay?: Replay
  lastRecord = -Infinity
  radio = new Radio()
  forecasts: Forecast[] = []
  cfg = { ...defaults }
  nodes = locations.map(([x, z], i) => newNode(i + 1, x, z))
  time = 18 * 3600 + 15 * 60
  performance = { fps: 0, calls: 0, triangles: 0 }
  get fraction() { return this.cfg.speed <= 60 ? Math.min(.1, this.pending) : 0 }
  t = 0; light = 0; pending = 0
  air = new Air()
  traffic = new Traffic()
  constructor() {
    this.time -= 80
    for (let j = 0; j < 400; j++)this.step(.2)
  }
  startReplay(replay: Replay) {
    this.replay = replay
    const stamp = replay.rows[0].ts
    this.time = (stamp + (stamp > 1e9 ? 7 * 3600 : 0)) % 86400
    this.forecasts = this.nodes.map(n => {
      const f = new Forecast(this.time, this.cfg)
      f.predict(n, this.time, this.cfg)
      return f
    })
    this.traces = []
    this.lastRecord = -Infinity
    this.step(0.001)
  }
  advance(seconds: number) {
    if (this.cfg.paused) return
    this.pending += Math.min(seconds, .25) * this.cfg.speed
    const preview = this.cfg.speed > 60
    const h = preview ? 10 : .1
    while (this.pending + 1e-8 >= h) { this.pending -= h; this.step(h) }
  }
  step(dt: number) {
    this.t += dt; this.time += dt; this.light = signal(this.time)
    // Daily time lapse samples the streets at coarser intervals.
    const sceneDt = Math.min(dt, .25)
    this.traffic.step(sceneDt, this.time, this.cfg)
    this.air.step(sceneDt, this.cfg, this.traffic, this.nodes)
    for (const n of this.nodes) {
      n.temp = 27 + 4 * Math.sin((this.time / 3600 - 9) * Math.PI / 12)
      n.rh = clamp(78 - 2 * (n.temp - 27) + rush(this.time / 3600) * 4, 35, 98)
      const row = n.id === 1 ? this.replay?.at(this.t) : undefined
      if (row) {
        n.pm = row.pm25_in
        this.air.grid[Math.round(n.x + 48) + W * Math.round(n.z + 32)] = n.pm
      }
      const f = this.forecasts[n.id - 1] ??= new Forecast(this.time, this.cfg)
      f.control(n, this.time, this.cfg, this.t)
      motor(n, dt)
      if (row) apply(n, row, dt)
    }
    this.radio.step(this.t, this.nodes, this.cfg, this.traffic.vehicles)
    if (this.t - this.lastRecord >= .999) {
      this.lastRecord = this.t
      for (const n of this.nodes) {
        const curve = this.forecasts[n.id - 1].curve
        const sample = record(n, this.time, curve[2].gru, curve[5].gru)
        const trace = this.traces[n.id - 1] ??= []
        trace.push(sample); if (trace.length > 90) trace.shift()
        this.logs.push(sample)
      }
      if (this.logs.length > 120000) this.logs.splice(0, 6000)
    }
  }
}
