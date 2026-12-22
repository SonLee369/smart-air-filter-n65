import * as T from 'three'
import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { fleet } from './Vehicles'
import { sim } from '../store/useSimStore'
import { dispose, halo } from './shapes'
import { H, W } from '../sim/airEngine.ts'
import { sideSignal } from '../sim/trafficEngine.ts'
import { clamp, isInspection } from '../sim/scenarios.ts'
function systems() {
  const root = new T.Group(), dummy = new T.Object3D()
  const models = Array.from({ length: 12 }, (_, i) => fleet(Math.floor(i / 5), i % 5))
  const minibus = models.length
  models.push(fleet(3, 0))
  const beams = new T.InstancedMesh(new T.PlaneGeometry(), new T.MeshBasicMaterial({ map: halo(), transparent: true, blending: T.AdditiveBlending, depthWrite: false }), sim.traffic.vehicles.length * 5 + 4)
  beams.frustumCulled = false
  const shade = new T.InstancedMesh(new T.PlaneGeometry(), new T.MeshBasicMaterial({ map: halo(), color: '#090805', transparent: true, opacity: .87, depthWrite: false }), sim.traffic.vehicles.length)
  shade.frustumCulled = false
  root.add(...models, shade, beams)
  const attr = new T.BufferAttribute(new Float32Array(5400 * 3), 3)
  const color = new T.BufferAttribute(new Float32Array(5400 * 3), 3)
  const points = new T.Points(new T.BufferGeometry().setAttribute('position', attr).setAttribute('color', color),
    new T.PointsMaterial({ size: .143, map: halo(), transparent: true, depthWrite: false, vertexColors: true, opacity: .93, blending: T.AdditiveBlending }))
  points.frustumCulled = false; root.add(points)
  const red = new T.Color('#ff3322'), green = new T.Color('#18ff99'), orange = new T.Color('#ffc028'), warm = new T.Color('#ffdd97')
  const lamps: T.Mesh<T.SphereGeometry, T.MeshBasicMaterial>[] = []
  for (const side of [false, true]) for (const s of [-1, 1]) for (let j = 0; j < 3; j++) {
    const lamp = new T.Mesh(new T.SphereGeometry(.192, 10, 8), new T.MeshBasicMaterial())
    lamp.position.set((side ? 2.6 : 6.25) * s, 5.30 - j * .46, s * (side ? 12.75 : -7.6))
    lamps.push(lamp); root.add(lamp)
  }
  function update(camera: T.Camera) {
    let k = 0
    const t = sim.t + sim.fraction
    function point(x: number, y: number, z: number, r: number, g: number, b: number) {
      attr.setXYZ(k, x, y, z); color.setXYZ(k++, r, g, b)
    }
    models.forEach(m => m.count = 0); shade.count = beams.count = 0
    const glow = (x: number, y: number, z: number, w: number, h: number, c: T.Color, groundYaw?: number) => {
      dummy.position.set(x, y, z); dummy.scale.set(w, h, 1)
      if (groundYaw !== undefined) dummy.rotation.set(-Math.PI / 2, groundYaw, 0, 'YXZ')
      else dummy.quaternion.copy(camera.quaternion)
      dummy.updateMatrix(); beams.setMatrixAt(beams.count, dummy.matrix); beams.setColorAt(beams.count++, c)
    }
    for (const v of sim.traffic.vehicles) {
      if (!v.active) continue
      const dx = Math.cos(v.yaw), dz = -Math.sin(v.yaw)
      const x = v.x + v.v * dx * (t - sim.t), z = v.z + v.v * dz * (t - sim.t)
      const style = (v.index + v.lane * 2) % (v.kind === 2 ? 2 : 5)
      const m = models[v.van ? minibus : 5 * v.kind + style]
      dummy.position.set(x, 0, z); dummy.rotation.set(0, v.yaw, 0); dummy.scale.setScalar(1); dummy.updateMatrix()
      m.setMatrixAt(m.count++, dummy.matrix)
      dummy.position.set(x, .034, z); dummy.rotation.set(-Math.PI / 2, v.yaw, 0, 'YXZ')
      dummy.scale.set(v.length * 1.94, v.kind ? 4.8 : 1.68, 1); dummy.updateMatrix()
      shade.setMatrixAt(shade.count++, dummy.matrix)
      const front = x + v.length * .5 * dx, back = x - v.length * .5 * dx, frontZ = z + v.length * .5 * dz, backZ = z - v.length * .5 * dz
      if (sim.cfg.sky === 0) {
        for (const side of v.kind ? [-.64, .64] : [0]) {
          const lampX = v.kind ? .1 : -.2
          glow(front + lampX * dx - dz * side, v.kind ? .82 : 1.04, frontZ + lampX * dz + dx * side, 1.45, 1.26, warm)
          glow(back - .1 * dx - dz * side, .77, backZ - .1 * dz + dx * side, v.accel < -.1 || v.v < 1 ? 1.6 : .94, 1, red)
        }
        glow(front + dx * 1.52, .055, frontZ + dz * 1.52, 5.24, v.kind ? 2.85 : 1.43, warm, v.yaw)
      }
      for (let i = 0; i < (v.kind + 1) * (v.v < 1 || v.accel > 1 ? 6 : 3); i++) {
        const u = (t * .64 + i * .372 + v.index * .612) % 1
        point(back + u * (sim.air.windX - dx * 1.6), .39 + u * (.9 + .64 * Math.sin(i)), backZ + u * (sim.air.windZ - dz * 1.6 + Math.cos(i * 7)), .53 * (1 - u), .28 * (1 - u), .08)
      }
    }
    for (const n of sim.nodes) {
      const f = n.rpm / 3600
      if (f < .02) continue
      const inspect = isInspection(sim.cfg.cam)
      if (inspect && n.id === sim.cfg.selected) continue
      const y = Math.abs(n.z) < 2 ? .62 : .165, h = (n.id === sim.cfg.selected && sim.cfg.zoom ? .75 : .5)
      for (let i = 0; i < 60; i++) {
        const u = ((n.phase + sim.fraction * f) * 1.24 + i * .618) % 1, a = i * 31 + u * 2
        if (i % 2 === 0) {
          const r = .04 + u * .26
          point(n.x + Math.cos(a) * r, y + h + u * f * 3.8, n.z + Math.sin(a) * r, 0, 1 - u * .8, .85)
        } else {
          const r = (1 - u) ** 2 * 1.45
          point(n.x + Math.cos(a) * (r + .08 * h), y + h * .32 + (1 - u) * .63, n.z + (n.z > 2 ? -1 : 1) * (.16 * h + r * (1 + .22 * Math.sin(a))), .94, .46, .12)
        }
      }
    }
    if (sim.cfg.sky === 2) {
      // Depth-tested, camera-facing mist volumes, sampled from the local field.
      for (let i = 0; i < 95; i++) {
        const x = ((i * 19.1 + 95 + (t * sim.air.windX * .14) % 95) % 95) - 47.5
        const z = (i * 13.12 % 62) - 31
        const a = clamp(sim.air.sample(x, z) / 220) * .15
        glow(x, 1 + i % 6, z, 18, 9, new T.Color(a, a * .92, a * .81))
      }
    }
    lamps.forEach((l, i) => {
      const c = [red, orange, green][i % 3]
      if (i % 3 === (i < 6 ? sim.light : sideSignal(sim.time))) { l.material.color.copy(c); glow(l.position.x, l.position.y, l.position.z, 2.5, 2.5, c) }
      else l.material.color.set('#2b3033')
    })
    for (const m of [...models, shade, beams]) m.instanceMatrix.needsUpdate = true
    if (beams.instanceColor) beams.instanceColor.needsUpdate = true
    attr.needsUpdate = color.needsUpdate = true; points.geometry.setDrawRange(0, k)
  }
  return { root, update, points }
}
export function TrafficSystem() {
  const sys = useMemo(systems, [])
  useEffect(() => () => { dispose(sys.root); sys.points.geometry.dispose(); sys.points.material.dispose() }, [sys])
  useFrame(({ camera }) => sys.update(camera))
  return <primitive object={sys.root} />
}
export function HeatmapPlane() {
  const tex = useMemo(() => {
    const t = new T.DataTexture(new Uint8Array(W * H * 4), W, H)
    t.magFilter = t.minFilter = T.LinearFilter; t.colorSpace = T.SRGBColorSpace
    return t
  }, [])
  useEffect(() => () => tex.dispose(), [tex])
  const frame = useRef(-1)
  useFrame(() => {
    if (frame.current === Math.floor(sim.t * 5)) return
    frame.current = Math.floor(sim.t * 5)
    const arr = tex.image.data as Uint8Array
    sim.air.grid.forEach((v, i) => {
      const p = clamp(v / 140)
      arr[i * 4] = 255 * clamp((p - .31) * 3)
      arr[i * 4 + 1] = 255 * clamp(1.6 - Math.abs(p - .36) * 2.5, .09, 1)
      arr[i * 4 + 2] = 255 * clamp(1.76 - p * 3.7, .09, 1)
      arr[i * 4 + 3] = 152
    })
    tex.needsUpdate = true
  })
  return <mesh rotation-x={Math.PI / 2} position-y={1.12}><planeGeometry args={[W, H]} /><meshBasicMaterial map={tex} transparent depthWrite={false} side={T.DoubleSide} /></mesh>
}
