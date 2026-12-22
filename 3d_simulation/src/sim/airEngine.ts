import { bearing, clamp, type Settings, type Twin } from './scenarios.ts'
import { Traffic } from './trafficEngine.ts'
export const W = 97, H = 65
export const power = (rpm: number) => 1.8 + 48 * (rpm / 3600) ** 3
export const efficiency = (pm: number, out: number) => 100 * (pm - out) / Math.max(pm, 1)
export function motor(n: Twin, dt: number) {
  const broken = n.status === 'fault'
  n.pwm += clamp((broken ? 0 : n.target) - n.pwm, -12 * dt, 10 * dt)
  n.rpm += (n.pwm * 36 - n.rpm) * (1 - Math.exp(-dt / 1.45))
  const f = n.rpm / 3600
  n.phase = (n.phase + f * dt) % 10000
  n.dust = clamp(n.dust + dt * n.pm * f / 1.4e8)
  n.out = n.pm * (1 - (1 - Math.exp(-4.3 * f)) * (.965 - .104 * f - .23 * n.dust))
  n.eta = efficiency(n.pm, n.out)
  n.power = power(n.rpm); n.noise = 26 + 29 * Math.log10(1 + 9 * f)
  n.energy += dt * n.power / 3600; n.baseline += dt * power(3600) / 3600
}
export class Air {
  grid = new Float32Array(W * H).fill(52)
  next = new Float32Array(W * H).fill(52)
  windX = 0; windZ = 0
  sample(x: number, z: number) {
    const u = clamp(x + 48, 0, W - 1.001), v = clamp(z + 32, 0, H - 1.001)
    const i = Math.floor(u) + W * Math.floor(v), a = u % 1, b = v % 1, g = this.grid
    return (g[i] * (1 - a) + g[i + 1] * a) * (1 - b) + (g[i + W] * (1 - a) + g[i + W + 1] * a) * b
  }
  step(dt: number, c: Settings, traffic: Traffic, nodes: Twin[]) {
    const a = bearing(c.heading, c.north)
    this.windX = -Math.sin(a) * c.wind; this.windZ = Math.cos(a) * c.wind
    const g = this.grid, r = this.next
    r.fill(c.ambient)
    for (let y = 1; y < H - 1; y++) {
      const under = Math.abs(y - 32) < 5
      const v = dt * (under ? .31 : .72)
      for (let x = 1; x < W - 1; x++) {
        const i = x + W * y
        const adv = this.sample(x - 48 - v * this.windX, y - 32 - v * this.windZ)
        const mix = (g[i - 1] + g[i + 1] + g[i - W] + g[i + W]) * .25
        const bg = c.ambient + (under ? 9 : 2) * traffic.volume
        r[i] = adv + clamp(.84 * dt) * (mix - adv) + clamp(dt * (under ? .08 : .21)) * (bg - adv)
      }
    }
    for (const car of traffic.vehicles) {
      const x = Math.round(car.x - Math.cos(car.yaw) * car.length * .5) + 48
      if (x < 2 || x > W - 3) continue
      const y = Math.round(32 + car.z + Math.sin(car.yaw) * car.length * .5)
      if (y < 2 || y > H - 3) continue
      const idx = x + W * y
      const amount = (car.van ? 19 : [6, 13, 29][car.kind]) * (car.v < .6 ? 3 : car.accel > 1 ? 3.5 : 1) * dt
      for (let j = -2; j <= 2; j++)for (let k = -1; k <= 1; k++)r[idx + j * W + k] += amount / (1 + j * j + k * k)
    }
    for (const n of nodes) {
      const i = Math.round(n.x + 48) + W * Math.round(n.z + 32)
      const f = n.rpm / 3600
      for (let j = -3; j <= 3; j++)for (let k = -3; k <= 3; k++) {
        const idx = i + j * W + k
        r[idx] *= Math.exp(-dt * f * 1.6 / (1 + j * j + k * k))
      }
    }
    this.next = g; this.grid = r
    for (const n of nodes) {
      const sideCurb = Math.abs(n.x) < 8 && Math.abs(n.z) > 14
      const env = sideCurb ? this.sample(n.x - Math.sign(n.x) * 1.9, n.z)
        : this.sample(n.x, n.z - Math.sign(n.z) * 1.9)
      n.pm += (env * (n.status === 'drift' ? 1.38 : 1) - n.pm) * (1 - Math.exp(-dt / 2))
      n.co = .45 + n.pm * .021 + traffic.volume * .73
    }
  }
}
