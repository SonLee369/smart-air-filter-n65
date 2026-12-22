import * as T from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { Batch, halo, tau, texture } from './shapes.ts'
import { clock, type Point, type Twin } from '../sim/scenarios.ts'

// Local dimensions in mm. +Z faces the street. See modules/3d_node.png and 2d_node.png.
const steel = '#b6b9bb', dark = '#18191e', blue = '#166eb0', pvc = '#585459'
const front: Point = [Math.PI / 2, 0, 0]
const harness = ['#f3b51c', '#251c26', '#b5262d', '#3669cb', '#f7ecb2']
function collar(b: Batch, y: number, inner: number, outer: number, color: string) {
  const ring = new T.Mesh(new T.RingGeometry(inner, outer, 64), new T.MeshStandardMaterial({ color, side: T.DoubleSide }))
  ring.position.y = y
  ring.rotation.x = -Math.PI / 2
  b.root.add(ring)
}

function housing(b: Batch, cut: boolean, detail: boolean) {
  // Split the tube into bands so there is a real opening through to the filter.
  const parts: T.BufferGeometry[] = []
  function arc(bottom: number, top: number, start: number, length: number) {
    parts.push(new T.CylinderGeometry(100, 100, top - bottom, detail ? 80 : 28, 1, true, start, length)
      .translate(0, (top + bottom) / 2, 0))
  }
  if (cut) {
    arc(4, 98, Math.PI / 2, Math.PI)
    arc(230, 494, Math.PI / 2, Math.PI)
    arc(98, 230, Math.PI / 2, Math.PI / 2 - .54)
    arc(98, 230, Math.PI + .54, Math.PI / 2 - .54)
  } else {
    arc(4, 98, 0, tau)
    arc(230, 494, 0, tau)
    for (const offset of [0, Math.PI]) {
      arc(98, 230, offset + .54, Math.PI - 1.08)
      for (const sign of [-1, 1]) {
        const a = offset + sign * .54
        b.box([98 * Math.sin(a), 164, 98 * Math.cos(a)], [2, 133, 5], '#827c7a', [0, a, 0])
      }
    }
  }
  const shell = new T.Mesh(mergeGeometries(parts), new T.MeshStandardMaterial({ color: pvc, roughness: .56, side: T.DoubleSide }))
  shell.name = 'PVC Ø200'
  shell.castShadow = shell.receiveShadow = true
  b.root.add(shell)
  b.cyl([0, 2, 0], 100, 4, '#29252a')
  b.cyl([0, 100, 0], 82, 8, steel)
  if (cut) {
    // Hollow outlet and reducer feed the eye of the centrifugal impeller.
    const outlet = new T.LatheGeometry([[74, 103], [74, 253], [82, 253], [82, 263], [64, 263], [54, 292], [54, 317], [48, 317], [48, 292], [56, 260], [56, 103]]
      .map(([r, y]) => new T.Vector2(r, y)), 64)
    b.root.add(new T.Mesh(outlet, new T.MeshStandardMaterial({ color: '#a9a699', side: T.DoubleSide })))
  } else {
    b.cyl([0, 258, 0], 82, 10, '#c4c0b6')
    b.cyl([0, 179, 0], 74, 153, '#56463b')
  }
  const pleats = detail ? 124 : 52
  for (let i = 0; i < pleats; i++) {
    const a = tau * i / pleats
    b.box([76 * Math.sin(a), 179, 76 * Math.cos(a)], [detail ? 2.1 : 4, 151, 8],
      cut ? '#e3d2aa' : '#a18d71', [0, a + .17, 0])
  }
  if (detail) {
    for (const y of [132, 184, 236]) b.cyl([0, y, 0], 80.4, 1.6, '#827568')
    if (!cut) {
      collar(b, 98, 82, 100, steel)
      collar(b, 230, 82, 100, '#353137')
      // Riveted access hinge at the left of the opening.
      b.box([-82, 184, 59], [22, 52, 2], '#877d76', [0, -.95, 0])
      b.cyl([-84, 184, 61], 2.6, 53, steel)
      for (const h of [166, 184, 202]) for (const s of [-1, 1])
        b.orb([-83 + s * 4, h, 60 + s * 6], [2.5, 2.5, 2.5], '#d9d7ce')
      b.orb([62, 401, 79], [5, 5, 5], '#9e754d')
    }
    collar(b, 494, 95, 100, '#959796')
    // Welded diamond wire guard folded over the rim, open in between strands.
    for (const s of [-1, 1]) for (let j = -10; j <= 10; j++) {
      const d = j * 10, len = Math.sqrt(104 ** 2 - d ** 2)
      b.box([d * Math.SQRT1_2, 497 + s * .7, d * Math.SQRT1_2 * s], [2 * len, 1.45, 1.45], '#138455', [0, s * Math.PI / 4, 0])
    }
    for (let j = 0; j < 60; j++) {
      const a = j * tau / 60
      b.box([102 * Math.sin(a), 491, 102 * Math.cos(a)], [1.3, 14, 1.3], '#117346', [0, a, .38])
    }
    collar(b, 485, 101, 103, '#146240')
    if (!cut) b.box([0, 344, 102], [64, 15, 2], '#d9d7d1', [-.12, 0, 0])
  } else {
    b.cyl([0, 493, 0], 102, 12, '#176e4a')
    b.cyl([0, 499, 0], 89, 1, '#103e34')
  }
}

function conduit(b: Batch, detail: boolean) {
  b.cyl([120, 489, 32], 14, 22, '#343337')
  if (!detail) {
    b.cyl([120, 273, 32], 14, 420, '#28272d')
    b.box([103, 65, 32], [44, 26, 26], '#28272d')
    return
  }
  const path = new T.CatmullRomCurve3([[78, 50, 54], [99, 51, 57], [114, 78, 51],
    [124, 163, 37], [123, 320, 32], [120, 480, 32]].map(p => new T.Vector3(...p)))
  b.root.add(new T.Mesh(new T.TubeGeometry(path, 56, 11.7, 14), new T.MeshStandardMaterial({ color: '#17161b' })))
  const axis = new T.Vector3(0, 1, 0)
  for (let i = 1; i < 99; i++) {
    const u = i / 99
    const rot = new T.Euler().setFromQuaternion(new T.Quaternion().setFromUnitVectors(axis, path.getTangentAt(u)))
    b.cyl(path.getPointAt(u).toArray(), 13.8, 2.95, '#37363b', [rot.x, rot.y, rot.z])
  }
  for (const s of [-1, 1]) {
    b.wire([[74 + 4 * s, 47, 50], [84 + 4 * s, 35, 82], [87 + 4 * s, 9, 114], [104 + s * 4, 4, 193]], 3.7, s < 0 ? dark : '#e3e0cf')
  }
}

// Plantower metal case, black inlet ports, fan opening and three protective spokes.
function pms(b: Batch, x: number, y: number, z: number) {
  b.box([x, y, z], [50, 21, 38], steel)
  b.box([x, y, z + 19], [48, 19, 1], '#42789c')
  b.box([x, y + 10.6, z], [46, .6, 34], '#277dbd')
  b.cyl([x + 12, y, z + 20], 8.8, 1, dark, front)
  b.cyl([x + 12, y, z + 21], 4.3, 1, steel, front)
  for (let i = 0; i < 3; i++) {
    const a = tau * i / 3
    b.box([x + 12 + 6 * Math.cos(a), y + 6 * Math.sin(a), z + 21], [6, 1.3, 1], steel, [0, 0, a])
  }
  for (let i = 0; i < 5; i++) b.cyl([x - 19 + i * 4, y + 5, z + 20], 1.35, 1, dark, front)
  b.box([x, y - 2, z + 20], [48, .9, 1], dark)
}

function instrumentPack(b: Batch, cut: boolean, dht: boolean, screen: T.Texture, light: T.Mesh) {
  // In section view the whole pack swings clear of the HEPA cartridge on its harness.
  const x = cut ? -159 : 0, z = cut ? 30 : 101
  const pane = new T.Mesh(new T.BoxGeometry(92, 103, 52), new T.MeshStandardMaterial({
    color: '#dfecff', roughness: .16, opacity: .16, transparent: true, depthWrite: false
  }))
  pane.position.set(x, 290, z + 24)
  b.root.add(pane)
  for (const s of [-1, 1]) {
    b.box([x + s * 45, 290, z + 50], [1.6, 103, 2], '#d2dce5')
    b.box([x, 290 + s * 51, z + 50], [91, 1.6, 2], '#d2dce5')
    b.box([x, 290 + s * 51, z + 23], [90, 1.4, 51], '#b9c4ce')
    for (const h of [245, 334]) b.cyl([x + s * 40, h, z + 50], 2, 3, steel, front)
  }
  b.box([x, 301, z + 5], [84, 70, 4], '#bbc4cf')
  b.box([x, 268, z + 26], [91, 2, 50], '#dee4ed')
  b.box([x + 6, 296, z + 37], [56, 40, 3], '#193d69')
  b.box([x + 6, 296, z + 41], [50, 37, 5], '#10141b')
  b.plane([x + 6, 296, z + 44], 42, 33.6, screen).name = 'TFT ST7735'
  for (const s of [-1, 1]) for (const h of [279, 313]) b.cyl([x + 6 + 26 * s, h, z + 40], 1.35, 2, steel, front)
  light.position.set(x + 39, 297, z + 47)
  pms(b, x + 18, 254, z + 33)
  // MQ-7 on a horizontal breakout, ambient temperature sensor at right edge.
  b.box([x - 27, 254, z + 26], [23, 2, 36], blue)
  b.cyl([x - 27, 261, z + 35], 9.5, 11, steel)
  b.cyl([x - 27, 267, z + 35], 7.7, 1.5, '#555864')
  b.box([x + 49, 315, z + 14], [13, 18, 7], dht ? '#209dc8' : '#167774')
  if (dht) {
    for (let i = 0; i < 4; i++) for (let j = 0; j < 6; j++)
      b.box([x + 45.25 + i * 2.5, 309 + j * 2.5, z + 18], [1.55, 1.4, 1], '#104968')
  } else b.box([x + 49, 315, z + 18], [5, 5, 2], '#252932')
  for (let i = 0; i < harness.length; i++) {
    b.wire([[x + 30, 276 + i * 6, z + 32], [x + 59, 274 + i * 7, z + 24],
      [cut ? -90 : 91, 264 + i * 14, 76], [cut ? -86 : 97, 178 + i * 5, 39],
      [cut ? -53 : 82, 57, 21 + i * 4]], 1.2, harness[i])
  }
}

function electronics(b: Batch, pcb: T.Texture) {
  // Power supply behind the board, with perforated metal cover and terminal block.
  b.box([0, 45, -38], [119, 64, 60], '#a4a8ac')
  for (let i = -7; i <= 7; i++) for (let j = 0; j < 6; j++)
    b.cyl([i * 7 + (j % 2) * 3, 77, -56 + j * 7], 2.3, .8, '#313034')
  b.box([0, 39, 15], [101, 9, 45], '#423c36')
  b.box([0, 51, 43], [100, 80, 2], '#20482b')
  b.plane([0, 51, 44.2], 100, 80, pcb).name = 'Smart air filter node v2'
  for (const s of [-1, 1]) for (const y of [17, 85]) b.cyl([44 * s, y, 45], 2, 2, steel, front)
  // ESP32-S3 DevKitC-1, dual USB-C, castellated module and pin headers.
  b.box([-14, 49, 49], [66, 28, 3], '#191d24')
  b.box([3, 49, 52], [20, 18, 3], steel)
  b.box([-22, 49, 52], [9, 9, 3], '#34353b')
  b.label([3, 49, 54], 19, 6, 'ESP32-S3', '#acb3b6', '#232c39')
  for (const s of [-1, 1]) {
    b.box([-44, 49 + s * 6, 53], [9, 8, 5], '#c9ced2')
    for (let j = 0; j < 22; j++) b.box([-43 + j * 2.58, 49 + s * 12, 52], [1.6, 1.6, 3], '#f1ca7e')
  }
  b.box([-28, 75, 47], [31, 21, 3], blue)
  b.box([-31, 75, 51], [21, 17, 5], '#a9a59d')
  b.label([-31, 75, 54], 18, 5, 'Ra-02', '#716b68', '#fffae3')
  b.box([33, 71, 48], [24, 26, 3], '#23498f')
  b.cyl([33, 71, 52], 10, 4, steel, front)
  b.label([33, 71, 54.3], 16, 5, 'CR2032', '#bbc1c6', '#5f666f')
  b.box([29, 28, 49], [36, 19, 3], '#19539a')
  b.cyl([31, 28, 54], 7, 8, '#33323a', front)
  for (const x of [16, 42]) b.cyl([x, 28, 54], 4, 9, steel, front)
}

function blower(b: Batch, fan: Batch, cut: boolean) {
  b.box([0, 426, -16], [191, 6, 16], '#626770')
  b.box([57, 451, 15], [65, 4, 40], '#5a5e64')
  b.cyl([0, 414, 0], 33, 43, steel)
  b.cyl([0, 436, 0], 28, 3, dark)
  b.cyl([0, 381, 0], 9, 68, '#bbb9b6')
  fan.root.name = 'BLDC 24V'
  fan.root.position.y = 352
  fan.cyl([0, 35, 0], 78, 4, '#4c5155')
  fan.cyl([0, 0, 0], 21, 67, '#929a9f')
  for (let i = 0; i < 32; i++) {
    const a = tau * i / 32
    fan.box([68 * Math.sin(a), 0, 68 * Math.cos(a)], [3, 66, 17], i === 0 ? '#ffc355' : '#858c93', [0, a + .42, 0])
  }
  collar(fan, -33, 56, 78, '#b9c0bf')
  b.box([39, 406, 1], [14, 17, 6], '#256a4e')
  b.box([35, 406, 6], [5, 6, 5], dark)
  pms(b, 39, 465, 27)
  for (const [i, color] of harness.slice(0, 3).entries()) {
    b.wire([[59, 462, 13 + i * 4], [78, 452, 17 + i * 5], [96, 449, 30 + i * 4], [119, 438, 32]], 1.7, color)
  }
  if (!cut) return
  b.label([0, 414, 34], 61, 12, 'BLDC 24V • Hall', '#27313c', '#e7f4ff')
  b.label([0, 184, 82], 76, 16, 'HEPA', '#39434b', '#fff9df')
  b.label([38, 444, 48], 60, 10, 'PMS5003 OUT', '#115087', '#fff')
  b.label([-141, 231, 86], 49, 9, 'PMS5003 IN', '#115087', '#fff')
}

export function buildColumn(cut: boolean, detail: boolean, dht: boolean, pcb?: T.Texture) {
  const b = new Batch(), fan = new Batch()
  const led = new T.MeshBasicMaterial({ color: '#ff1423' })
  const light = new T.Mesh(new T.SphereGeometry(2.1, 10, 8), led)
  b.root.add(light)
  housing(b, cut, detail)
  conduit(b, detail)
  let screen: T.CanvasTexture | undefined
  if (detail) {
    const shadow = b.plane([0, -3, 0], 346, 346, halo(), [-Math.PI / 2, 0, 0], .93)
    shadow.material.color.set('#080710')
    screen = texture(480, 384, () => {})
    instrumentPack(b, cut, dht, screen, light)
    blower(b, fan, cut)
    if (cut && pcb) electronics(b, pcb)
    b.root.add(fan.finish())
  } else {
    b.box([0, 290, 121], [92, 103, 50], '#a3adb9')
    b.box([6, 296, 147], [54, 40, 3], dark)
    b.box([6, 296, 149], [42, 30, 1], '#62c775', undefined, true)
    b.box([18, 254, 151], [50, 21, 8], blue)
    light.position.set(39, 297, 148)
  }
  const root = new T.Group()
  root.name = 'Dust column'
  root.add(b.finish())
  b.root.scale.setScalar(.001)
  return { root, fan: fan.root, led, screen }
}

// Mirror the ST7735 layout and instantaneous thresholds in firmware/node_idf/main/main.cpp.
const bands = ['TOT', 'TRUNG BINH', 'KEM', 'XAU', 'RAT XAU', 'NGUY HAI']
const colors = ['#00e400', '#ffff00', '#ff7e00', '#ff0000', '#8f3f97', '#7e0023']
export function drawTft(c: CanvasRenderingContext2D, n: Twin, time: number) {
  const put = (text: string, x: number, y: number, size = 22, color = 'white') => {
    c.fillStyle = color
    c.font = 'bold ' + size + 'px monospace'
    c.fillText(text, x, y)
  }
  c.fillStyle = '#081625'
  c.fillRect(0, 0, 480, 384)
  put(clock(time), 8, 28)
  put(n.mode.toUpperCase(), 212, 28, 23, '#76dcff')
  for (let i = 0; i < 4; i++) {
    c.fillStyle = n.status !== 'jam' && n.rssi > [-150, -100, -85, -70][i] ? 'white' : '#435266'
    c.fillRect(408 + 18 * i, 27 - i * 6, 12, 6 + i * 6)
  }
  for (const [i, v] of [n.pm, n.out].entries()) {
    const band = [25, 50, 80, 150, 250].filter(threshold => v >= threshold).length
    const unavailable = i === 1 && (n.rpm < 1 || n.status === 'drift')
    const fg = unavailable || band > 2 ? 'white' : '#081625', x = i * 240 + 12
    c.fillStyle = unavailable ? '#566171' : colors[band]
    c.fillRect(i * 240 + 2, 37, 236, 170)
    put(i ? 'SAU LOC' : 'TRUOC LOC', x, 66, 24, fg)
    put(String(Math.round(v)), x, 164, 108, fg)
    put(unavailable ? n.status === 'drift' ? 'LECH' : 'QUAT TAT' : bands[band], x, 198, 22, fg)
  }
  put('PM2.5 ug/m3', 8, 236)
  put('Loc ' + Math.round(n.eta) + '%', 308, 236, 22, '#76dcff')
  put('Quat', 8, 268)
  c.fillStyle = '#16c786'
  c.fillRect(80, 249, n.pwm * 1.5, 19)
  put(Math.round(n.pwm) + '% ' + Math.round(n.rpm) + ' rpm', 260, 268)
  put(n.temp.toFixed(1) + 'C  ' + Math.round(n.rh) + '%RH  CO ' + n.co.toFixed(1) + 'ppm', 8, 302)
  put('LoRa ' + n.ok + '/' + n.seq + '   ' + Math.round(n.rssi) + ' dBm', 8, 336)
  put(n.status === 'fault' ? 'KET QUAT' : n.status === 'jam' ? 'MAT KET NOI LoRa' : n.status === 'drift' ? 'LECH CAM BIEN' : n.power.toFixed(1) + ' W', 8, 370, 23, n.status === 'online' ? '#53eac4' : '#ff614e')
}
