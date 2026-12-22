import { GW, clamp, piers, type Twin, type Settings } from './scenarios.ts'
import type { Vehicle } from './trafficEngine.ts'
import { encode } from './packetCodec.ts'
export function airtime(c: Settings) {
  const sym = 2 ** c.sf / (1000 * c.bw)
  const payload = 8 + Math.max(0, Math.ceil((8 * c.bytes - 4 * c.sf + 28 + 16) / (4 * (c.sf - (sym > .016 ? 2 : 0)))) * 5)
  return (8 + 4.25 + payload) * sym
}
export function rf(n: Twin, c: Settings, cars: Vehicle[]) {
  const dx = GW[0] - n.x, dz = GW[2] - n.z
  const d = Math.hypot(dx, dz, .84)
  function nearby(x: number, z: number, r: number) {
    const t = clamp(((x - n.x) * dx + (z - n.z) * dz) / (dx * dx + dz * dz + .0001))
    return Math.hypot(n.x + dx * t - x, n.z + dz * t - z) < r
  }
  const pier = piers.some(x => nearby(x, 0, 1.98))
  const bus = cars.some(v => v.kind === 2 && [-3, 0, 3].some(off => nearby(v.x + off, v.z, 1.7)))
  n.nlos = [pier ? 'Metro' : '', bus ? 'Bus' : ''].filter(Boolean).join(' + ')
  n.loss = 25.2 + 31 * Math.log10(Math.max(d, 1)) + 8 + (pier ? 24 : 0) + (bus ? 17 : 0)
  n.rssi = c.tx - n.loss
  n.snr = clamp(n.rssi + 117 - 10 * Math.log10(c.bw / 125), -35, 11) - .013 * d
}
type Transmission = { node: Twin, start: number, end: number, collision: boolean, loss: boolean, frame: Uint8Array, command: number }
export class Radio {
  active: Transmission[] = []
  frames = new Map<number, Uint8Array>()
  history: { id: number, t: number, result: string, seq: number }[] = []
  since = 0; sent = 0; received = 0; collisions = 0; busy = 0; lastEnd = 0
  step(now: number, nodes: Twin[], cfg: Settings, cars: Vehicle[]) {
    const duration = airtime(cfg)
    const due: Transmission[] = []
    for (const n of nodes) {
      rf(n, cfg, cars)
      if (n.status === 'fault') { n.next = now + cfg.interval; continue }
      while (n.next <= now) {
        const start = n.next
        n.seq++
        // Deterministic asynchronous oscillator jitter, no slotted time quantization.
        n.next += Math.max(duration, cfg.interval * (1 + .3 * Math.sin(n.id * 17.4 + n.seq * 2.399 + n.seq * n.id * .13)))
        due.push({
          node: n, start, end: start + duration, collision: false, frame: encode(n, cfg.bytes, start), command: n.cloud,
          loss: n.status === 'jam' || cfg.sync !== 0x12 || n.snr < -7.5 - (cfg.sf - 7) * 2.5
        })
      }
    }
    for (const msg of due.sort((a, b) => a.start - b.start)) {
      this.busy += Math.max(0, msg.end - Math.max(msg.start, this.lastEnd)); this.lastEnd = Math.max(this.lastEnd, msg.end)
      // Sorted start times make overlap checks independent of the animation frame rate.
      for (let i = this.active.length - 1; i >= 0; i--) {
        const other = this.active[i]
        if (other.start + 3.4 < msg.start) break
        if (msg.start < other.end) msg.collision = other.collision = true
      }
      this.active.push(msg)
    }
    this.active = this.active.filter(m => {
      if (m.end > now) return true
      const n = m.node; this.sent++; n.lastTX = m.end
      n.result = m.collision ? 'ALOHA' : m.loss ? 'DROP' : 'OK'
      if (m.collision) { n.collisions++; this.collisions++ }
      if (n.result === 'OK') {
        n.ok++; this.received++; n.lastOK = m.end
        if (n.mode === 'Cloud' || n.mode === 'Hybrid') { n.command = m.command; n.lastDown = m.end }
      }
      this.frames.set(n.id, m.frame)
      this.history.unshift({ id: n.id, t: m.end, result: n.result, seq: m.frame[2] + 256 * m.frame[3] })
      if (this.history.length > 100) this.history.pop()
      return false
    })
  }
}
