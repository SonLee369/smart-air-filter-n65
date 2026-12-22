import { clamp, type Twin } from './scenarios.ts'
import { efficiency, power } from './airEngine.ts'
export interface Reading {
  ts: number; pm25_in: number; pm25_out?: number; pwm?: number; rpm?: number; power_w?: number; temp?: number; rh?: number; co_ppm?: number
}
export function parseCSV(text: string): Reading[] {
  const [head, ...lines] = text.trim().replace(/^\uFEFF/, '').split(/\r?\n/)
  const sep = head.includes(';') ? ';' : head.includes('\t') ? '\t' : ','
  const split = (row: string) => row.split(sep).map(s => s.trim().replace(/^"|"$/g, '').toLowerCase())
  const keys = split(head), result: Reading[] = []
  for (const line of lines) {
    const cols = split(line)
    function raw(...names: string[]) { return cols[keys.findIndex(s => names.includes(s))] }
    function val(...names: string[]) {
      const s = raw(...names)
      if (!s) return
      const v = Number(s.replace(',', '.'))
      return Number.isFinite(v) ? v : undefined
    }
    const node = raw('node', 'node_id', 'id')
    if (node && Number(node.replace('node-', '')) !== 1) continue
    const pm = val('pm25', 'pm2.5', 'pm25_in', 'pm2.5_in', 'pm_in')
    if (pm === undefined || pm < 0 || pm > 5000) continue
    const str = raw('time', 'ts', 'timestamp', 'time_s', 'datetime', 'seconds')
    let ts = str ? Number(str) : result.length
    if (str && /^\d\d?:\d\d(:\d\d)?$/.test(str)) {
      const [h, m, s = 0] = str.split(':').map(Number); ts = h * 3600 + m * 60 + s
      if (result.length && ts < result[result.length - 1].ts % 86400 - 43200) ts += 86400
      else if (result.length && result[result.length - 1].ts >= 86400) ts += 86400
    } else if (str && !Number.isFinite(ts)) ts = Date.parse(str) / 1000
    if (ts > 1e11) ts /= 1000
    if (!Number.isFinite(ts)) continue
    result.push({ ts, pm25_in: pm, pm25_out: val('pm25_out', 'pm2.5_out', 'pm_out'), rpm: val('rpm'), pwm: val('pwm', 'pwm_duty', 'pwm_pct'), power_w: val('power_w', 'power'), temp: val('temp', 'temp_c'), rh: val('rh', 'rh_pct'), co_ppm: val('co_ppm') })
  }
  result.sort((a, b) => a.ts - b.ts)
  if (!result.length) throw Error('CSV • NODE-01 / pm25_in / ts')
  return result
}
export class Replay {
  rows: Reading[]
  name: string
  start: number
  index = 0
  constructor(rows: Reading[], name: string, now: number) { this.rows = rows; this.name = name; this.start = now }
  at(now: number) {
    const first = this.rows[0].ts, last = this.rows[this.rows.length - 1].ts
    const period = last - first + Math.max(1, last - (this.rows[this.rows.length - 2]?.ts ?? last))
    const cursor = first + (now - this.start) % period
    if (cursor < this.rows[this.index].ts) this.index = 0
    while (this.index < this.rows.length - 1 && this.rows[this.index + 1].ts <= cursor) this.index++
    return this.rows[this.index]
  }
}
export function apply(n: Twin, row: Reading, dt: number) {
  const old = n.power
  n.pm = row.pm25_in
  n.pwm = clamp(row.pwm ?? (row.rpm !== undefined ? row.rpm / 36 : n.pwm), 0, 100)
  n.rpm = clamp(row.rpm ?? n.pwm * 36, 0, 12000)
  n.power = clamp(row.power_w ?? power(n.rpm), 0, 500)
  n.energy += (n.power - old) * dt / 3600
  n.out = Math.max(0, row.pm25_out ?? n.pm * (1 - n.eta / 100)); n.eta = efficiency(n.pm, n.out)
  n.temp = row.temp ?? n.temp; n.rh = row.rh ?? n.rh; n.co = row.co_ppm ?? n.co
  n.noise = 26 + 29 * Math.log10(1 + .09 * n.pwm)
}
export function record(n: Twin, time: number, m30: number, h1: number) {
  const r = (x: number) => Math.round(x * 100) / 100
  return { ts: r(time), node: n.id, pm25_in: r(n.pm), pm25_out: r(n.out), forecast30: r(m30), forecast60: r(h1), pwm: r(n.pwm), rpm: r(n.rpm), power_w: r(n.power), eta: r(n.eta), co_ppm: r(n.co), rh: r(n.rh), temp: r(n.temp), mode: n.mode, status: n.status, rssi: r(n.rssi), snr: r(n.snr), seq: n.seq, packet: n.result }
}
export type RecordRow = ReturnType<typeof record>
export function serialize(rows: RecordRow[], json: boolean) {
  if (json) return JSON.stringify(rows, null, 2)
  if (!rows.length) return ''
  return [Object.keys(rows[0]).join(','), ...rows.map(r => Object.values(r).join(','))].join('\n')
}
