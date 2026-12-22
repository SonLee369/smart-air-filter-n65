export type Point = [number, number, number]
export type Mode = 'Fixed' | 'PI' | 'Cloud' | 'Hybrid'
export type Status = 'online' | 'fault' | 'jam' | 'drift'
export const modes: Mode[] = ['Fixed', 'PI', 'Cloud', 'Hybrid']
export const clamp = (n: number, min = 0, max = 1) => Math.max(min, Math.min(max, n))
export const idText = (id: number) => 'NODE-' + String(id).padStart(2, '0')
export const locations: [number, number][] = [[-5.52, -15.86], [5.65, -17], [-9, 12.7], [18.5, 12.6], [-26, -12.7], [11, 1.65]]
export const GW: Point = [-12, 1.32, -17.52]
export const piers = [-77, -55, -33, -11, 11, 33, 55, 77]
export function newNode(id: number, x: number, z: number) {
  return {
    id, x, z, status: 'online' as Status, mode: 'Hybrid' as Mode, fixed: 60, locked: id === 1,
    pm: 68, out: 14, pwm: 60, rpm: 2160, eta: 79, power: 12, noise: 48, temp: 29, rh: 72, co: 2.4, target: 60,
    dust: 0, energy: 0, baseline: 0, integral: 0, prev: 68, trend: 0, branch: 0, cloud: 60, fallback: false,
    rssi: -72, snr: 9, loss: 89, nlos: '', seq: 0, ok: 0, collisions: 0, next: id * .54, lastOK: 0, lastTX: -10, result: '',
    phase: 0, command: 60, lastDown: -10
  }
}
export type Twin = ReturnType<typeof newNode>
export const defaults = {
  sky: 0, cam: 0, selected: 1, zoom: false, dht11: true, heat: false, arcs: true, labels: true, placing: false,
  paused: false, speed: 1, ambient: 52, wind: 1.6, heading: 45, density: 100, mode: 'Hybrid' as Mode, fixed: 60,
  sf: 9, bw: 125, tx: 17, sync: 18, interval: 8, bytes: 30, w1: 80, w2: 35, w3: 15, tls: true, db: 'SQLite', en: false, north: 135
}
export type Settings = typeof defaults
export const clock = (s: number) => new Date(s * 1000).toISOString().slice(11, 19)
export function rush(hour: number) {
  const h = (hour % 24 + 24) % 24
  return .19 + .77 * Math.exp(-(((h - 7.5) / 1.35) ** 2)) + .85 * Math.exp(-(((h - 18.5) / 1.65) ** 2)) + .16 * Math.exp(-(((h - 12) / 3) ** 2))
}
// Map north is measured clockwise from the screen's vertical. Wind is FROM.
export const bearing = (degrees: number, north = defaults.north) => (degrees + north) * Math.PI / 180

export const isInspection = (cam: number) => cam === 5 || cam === 7
