import { clamp, modes, type Twin } from './scenarios.ts'
export function crc16(bytes: Uint8Array) {
  let crc = 0xffff
  for (const byte of bytes) {
    crc ^= byte << 8
    for (let i = 0; i < 8; i++)crc = ((crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1) & 65535
  }
  return crc
}
// Demonstration schema, little endian. The physical firmware uses its own packet.h.
export function encode(n: Twin, size: number, t: number) {
  if (size !== 24 && size !== 30) throw Error('24/30 B')
  const a = new Uint8Array(size), v = new DataView(a.buffer)
  const put = (i: number, num: number) => v.setUint16(i, Math.round(num), true)
  const full = size === 30
  a[0] = 1; a[1] = n.id; put(2, n.seq); v.setUint32(4, Math.floor(t), true); a[8] = size
  put(9, n.pm * 10); put(11, n.out * 10)
  if (full) {
    put(13, n.co * 100); put(15, n.temp * 100); put(17, n.rh * 100); put(19, clamp(n.eta, -327, 327) * 100)
    put(21, n.rpm); a[23] = Math.round(n.pwm); put(24, n.power * 100); a[26] = modes.indexOf(n.mode); a[27] = ['online', 'fault', 'jam', 'drift'].indexOf(n.status)
  } else {
    a[13] = clamp(Math.round(n.co * 10), 0, 255); v.setInt8(14, Math.round(n.temp)); a[15] = Math.round(n.rh)
    v.setInt8(16, clamp(Math.round(n.eta), -128, 100)); put(17, n.rpm); a[19] = Math.round(n.pwm); a[20] = clamp(Math.round(n.power * 5), 0, 255); a[21] = modes.indexOf(n.mode)
  }
  put(size - 2, crc16(a.subarray(0, -2)))
  return a
}
export function decode(a: Uint8Array) {
  const v = new DataView(a.buffer, a.byteOffset, a.length), size = a.length, full = size === 30
  const u = (i: number) => v.getUint16(i, true)
  if ((!full && size !== 24) || size !== a[8] || u(size - 2) !== crc16(a.subarray(0, -2))) throw Error('CRC / length')
  return {
    node_id: a[1], seq: u(2), time_s: v.getUint32(4, true), pm25_in: u(9) / 10, pm25_out: u(11) / 10,
    co_ppm: full ? u(13) / 100 : a[13] / 10, temp_c: full ? v.getInt16(15, true) / 100 : v.getInt8(14), rh_pct: full ? u(17) / 100 : a[15],
    eta_pct: full ? v.getInt16(19, true) / 100 : v.getInt8(16), rpm: u(full ? 21 : 17), pwm_duty: a[full ? 23 : 19],
    power_w: full ? u(24) / 100 : a[20] / 5, mode: modes[a[full ? 26 : 21]], crc: u(size - 2)
  }
}
export const hex = (a: Uint8Array) => Array.from(a, v => v.toString(16).padStart(2, '0')).join(' ').toUpperCase()
