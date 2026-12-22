import { clamp, rush, type Settings, type Twin } from './scenarios.ts'
import { power } from './airEngine.ts'
type Sample = { time: number, pm: number, rh: number, temp: number, wind: number, volume: number }
const cyclic = (t: number) => Math.PI * (t / 43200 - .75)
function features(t: number, c: Settings) {
  const hour = t / 3600, volume = rush(hour) * c.density / 100
  const temp = 27 + 4 * Math.sin(cyclic(t))
  const rh = 78 - 2 * (temp - 27) + volume * 4
  return { time: t, temp, rh, volume, wind: c.wind, pm: c.ambient + volume * 46 / (1 + .36 * c.wind) + .16 * (rh - 75) }
}
function response(s: Sample) {
  return s.volume * 48 / (1 + .42 * s.wind) + .21 * (s.rh - 72) - .26 * (s.temp - 27) +
    2 * Math.cos(cyclic(s.time)) - .7 * Math.sin(cyclic(s.time))
}
export class Forecast {
  window: Sample[] = []
  curve: { min: number, gru: number, xgb: number }[] = []
  rmse = [0, 0]
  last = -Infinity
  constructor(now: number, c: Settings) {
    for (let i = 144; i >= 1; i--)this.window.push(features(now - 600 * i, c))
  }
  predict(n: Twin, now: number, c: Settings) {
    const h = this.window
    if (now - h[143].time >= 600) {
      h.shift(); h.push({ ...features(now, c), pm: n.pm, rh: n.rh, temp: n.temp })
    }
    let memory = 0, error = 0, treeError = 0
    for (let i = 0; i < h.length; i++) {
      const s = h[i], r = s.pm - response(s)
      // Gated residual state. Validate +30 min on prior observations only.
      const gate = 1 / (1 + Math.exp(2.7 - .55 * s.wind - .016 * (s.rh - 76)))
      memory = i ? memory * (1 - gate) + r * gate : r
      if (i + 3 < h.length) {
        const truth = h[i + 3], future = response(truth)
        error += (memory + future - truth.pm) ** 2
        treeError += (s.pm + Math.round((future - response(s)) / 6) * 6 - truth.pm) ** 2
      }
    }
    this.rmse = [Math.sqrt(error / 141), Math.sqrt(treeError / 141)]
    const start = response(features(now, c))
    const dir = Math.cos((c.heading + c.north) * Math.PI / 180) * c.wind
    this.curve = Array.from({ length: 29 }, (_, i) => {
      const min = i < 6 ? (i + 1) * 10 : (i - 4) * 60
      const f = features(now + 60 * min, c), w = Math.exp(-min / 76)
      const local = n.pm - start + clamp(n.trend * 2, -12, 12) + dir * 1.6
      const gru = Math.max(1, w * local + (1 - w) * (.6 * memory + .4 * c.ambient) + response(f))
      const xgb = Math.max(1, w * n.pm + (1 - w) * (c.ambient + start) + 6 * Math.round((response(f) - start) / 6))
      return { min, gru, xgb }
    })
    const expected = Math.max(...this.curve.slice(0, 6).map(x => x.gru))
    let minCost = Infinity
    for (let pwm = 0; pwm <= 100; pwm += 2) {
      const f = pwm / 100
      const residual = expected * Math.exp(-2.5 * f * (1 - .3 * n.dust))
      const cost = c.w1 * residual + c.w2 * power(f * 3600) + c.w3 * (26 + 29 * Math.log10(1 + 9 * f))
      if (cost < minCost) { minCost = cost; n.cloud = pwm }
    }
  }
  control(n: Twin, now: number, c: Settings, elapsed: number) {
    const dt = now - this.last
    if (dt < .999) return
    n.trend = (n.pm - n.prev) / Math.max(1, dt) * 60; n.prev = n.pm; this.last = now
    this.predict(n, now, c)
    const err = n.pm - 35
    if (Math.abs(err) > 3) n.integral = clamp(n.integral + err * .012 * Math.min(5, dt), -18, 16)
    const pi = clamp(29 + .86 * err + n.integral, 0, 100)
    n.branch = n.pm > 75 && n.trend > 4 ? 0 : n.pm > 75 ? 1 : n.pm > 45 ? 2 : n.pm > 25 ? 3 : 4
    const cart = [82, 74, 58, 38, 12][n.branch]
    n.fallback = (n.mode === 'Hybrid' || n.mode === 'Cloud') && (n.status === 'jam' || elapsed - n.lastOK > Math.max(12, 3 * c.interval))
    const edge = clamp(.74 * cart + .26 * pi, 0, 100)
    if (n.mode === 'Fixed') n.target = n.fixed
    else if (n.mode === 'PI') { if (Math.abs(n.target - pi) > 3) n.target = pi }
    else if (n.fallback) n.target = Math.max(32, edge)
    else if (n.mode === 'Cloud') n.target = n.command
    else n.target = Math.max(edge, .55 * edge + .45 * n.command)
  }
}
