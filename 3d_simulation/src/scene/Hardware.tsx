import * as T from 'three'
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { Batch, dispose, texture, tau } from './shapes'
import { sim, useSim, patch } from '../store/useSimStore'
import { buildColumn, drawTft } from './DustColumnNode'
import pcbURL from '../../modules/pcb.png?url'
import { GW, isInspection, type Twin, type Point } from '../sim/scenarios.ts'

function glass(b: Batch, p: Point, s: Point) {
  const pane = new T.Mesh(new T.BoxGeometry(...s), new T.MeshStandardMaterial({ color: '#c6f3fe', roughness: .2, transparent: true, opacity: .2, depthWrite: false }))
  pane.position.set(...p); b.root.add(pane)
}
function board(b: Batch, x: number, y: number, z: number) {
  b.box([x, y, z], [.035, .067, .004], '#102235')
  b.box([x, y + .011, z + .003], [.023, .027, .004], '#a6b4bc')
  b.box([x, y - .032, z + .005], [.012, .009, .008], '#d9dfde')
  for (const s of [-1, 1]) for (let j = 0; j < 18; j++)b.box([x + s * .015, y - .027 + j * .0031, z + .003], [.003, .0018, .003], '#d6ad59')
}
function buildServer() {
  const b = new Batch(), fan = new Batch(), screen = texture(512, 288, () => { })
  const led = new T.MeshBasicMaterial({ color: '#ff1423' })
  const light = new T.Mesh(new T.SphereGeometry(.004), led)
  b.root.add(light)
  // Coordinates relative to the sill
  b.box([0, -.076, 0], [.62, .08, .35], '#d6c9a6')
  glass(b, [0, 0, 0], [.2, .072, .132])
  board(b, -.039, 0, .016); light.position.set(-.03, -.014, .023)
  b.box([.035, 0, .019], [.045, .052, .01], '#125ddb')
  b.label([.035, 0, .025], .042, .012, 'SX1278', '#184fab', '#fff')
  for (let j = 0; j < 4; j++)b.wire([[-.024, j * .006, .02], [0, .043 - j * .01, .045], [.021, -j * .006, .03]], .0012, ['red', 'black', 'orange', 'green'][j])
  b.wire([[.05, 0, .02], [.12, -.024, 0], [.128, .03, 0]], .003, '#131822')
  b.cyl([.128, .115, 0], .009, .17, '#121722')
  b.wire([[-.039, -.034, .02], [-.04, -.05, .19], [-.13, -.35, .22], [-.18, -.52, .36]], .004, '#f4f3e2')
  b.box([0, -.57, .36], [.69, .06, .46], '#826146')
  for (const x of [-.27, .27]) b.box([x, -.85, .35], [.05, .56, .06], '#3d4051')
  b.box([0, -.524, .36], [.376, .024, .25], '#121423')
  b.box([0, -.392, .24], [.376, .242, .017], '#0b111e')
  b.plane([0, -.39, .25], .351, .21, screen)
  for (let j = 0; j < 5; j++)for (let k = -7; k <= 7; k++)b.box([k * .021, -.51, .28 + j * .022], [.018, .004, .019], '#ed3448', undefined, true)
  b.box([0, -.51, .431], [.124, .002, .064], '#3d4654')
  b.cyl([.56, -.68, .24], .019, .92, '#373f4e')
  b.cyl([.56, -1.08, .24], .18, .035, '#1c222c')
  fan.root.position.set(.56, -.21, .24)
  for (let j = 0; j < 3; j++)fan.box([.081 * Math.sin(j * tau / 3), .081 * Math.cos(j * tau / 3), 0], [.068, .165, .02], '#8993a6', [0, 0, -j * tau / 3])
  for (let j = 1; j <= 6; j++) { const rim = new T.Mesh(new T.TorusGeometry(j * .032, .002, 4, 40), new T.MeshBasicMaterial({ color: '#464958' })); rim.position.set(.56, -.21, .266); b.root.add(rim) }
  b.root.add(fan.finish())
  return { root: b.finish(), screen, led, fan: fan.root }
}
function Hardware({ node }: { node?: Twin }) {
  const cfg = useSim(s => s.cfg)
  const active = !node || node.id === cfg.selected, cut = !!node && active && cfg.cam === 5
  const detail = active || node?.id === 1
  const unit = useMemo(() => {
    if (!node) return buildServer()
    const pcb = cut ? new T.TextureLoader().load(pcbURL) : undefined
    if (pcb) { pcb.colorSpace = T.SRGBColorSpace; pcb.anisotropy = 4 }
    return buildColumn(cut, detail, cfg.dht11, pcb)
  }, [node, cut, detail, cfg.dht11])
  useEffect(() => () => dispose(unit.root), [unit])
  useFrame(() => {
    const n = node ?? sim.nodes[0]
    unit.led.color.set(node && n.status === 'fault' || sim.t % 1 > .8 ? '#65131b' : '#ff1536')
    unit.fan.rotation[node ? 'y' : 'z'] = node ? (n.phase + n.rpm / 3600 * sim.fraction) * 13 : (sim.t + sim.fraction) * 5
    const t = unit.screen
    if (!t) return
    if (t.userData.frame === Math.floor(sim.t * 4)) return
    t.userData.frame = Math.floor(sim.t * 4)
    const c = (t.image as HTMLCanvasElement).getContext('2d')!
    if (node) {
      drawTft(c, n, sim.time)
      t.needsUpdate = true
      return
    }
    c.fillStyle = '#021424'; c.fillRect(0, 0, 512, 288); c.font = 'bold 35px monospace'
    const lines = ['AirTwin • USB / MQTT', 'PM2.5 ' + n.pm.toFixed(1) + ' → ' + n.out.toFixed(1),
    Math.round(n.rpm) + ' RPM  ' + Math.round(n.pwm) + '% PWM', 'η ' + n.eta.toFixed(1) + '%  ' + n.power.toFixed(1) + ' W', 'RX #' + n.seq + '  ' + Math.round(n.rssi) + ' dBm']
    lines.forEach((l, i) => { c.fillStyle = ['#48ddfe', '#ffe392', '#fff', '#34ffc7', '#ff6573'][i]; c.fillText(l, 12, 48 + 54 * i) })
    t.needsUpdate = true
  })
  return <primitive object={unit.root} position={node ? [node.x, base(node), node.z] : GW} scale={node && cfg.zoom && active && !isInspection(cfg.cam) ? 1.5 : 1}
    rotation-y={node && node.z > 2 ? Math.PI : 0} onClick={() => node && patch({ selected: node.id })} />
}
export const base = (n: Twin) => Math.abs(n.z) < 2 ? .62 : .165
export function HardwareSet() {
  useSim(s => s.revision)
  return <><Hardware />{sim.nodes.map(n => <Hardware key={n.id} node={n} />)}</>
}
