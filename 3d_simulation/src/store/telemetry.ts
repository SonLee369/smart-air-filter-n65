import { sim, refresh } from './useSimStore'
import { parseCSV, Replay } from '../sim/logs.ts'

// Optional, read-only NODE-01 mirror. Only consume the telemetry topic payload.
export function connectTelemetry(url: string) {
  const socket = new WebSocket(url)
  let current: Replay | undefined
  let expire: number | undefined
  function release() {
    if (current && sim.replay === current) { sim.replay = undefined; refresh() }
    current = undefined
  }
  socket.onmessage = event => {
    if (typeof event.data !== 'string' || (sim.replay && sim.replay !== current)) return
    try {
      const obj = JSON.parse(event.data)
      const msg = obj.last ?? obj
      const fields = ['ts', 'node', 'pm25_in', 'pm25_out', 'pwm', 'rpm', 'temp', 'rh', 'power_w', 'co_ppm']
      const data = { ...msg, node: msg.node ?? msg.node_id, pm25_in: msg.pm25_in ?? msg.pm25 }
      if (Number(data.node) !== 1) return
      const csv = fields.join(',') + '\n' + fields.map(k => Number.isFinite(Number(data[k])) && data[k] != null ? Number(data[k]) : '').join(',')
      const rows = parseCSV(csv)
      current = new Replay(rows, 'WebSocket • NODE-01', sim.t)
      sim.replay = current
      refresh()
      clearTimeout(expire)
      expire = window.setTimeout(release, 90000)
    } catch { /* Ignore gateway status and non-telemetry messages. */ }
  }
  socket.onclose = release
  return () => { clearTimeout(expire); release(); socket.close() }
}
