import { Network } from './Network'
import { TrafficSystem, HeatmapPlane } from './TrafficSystem'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import { useEffect, useMemo, useRef, type ComponentRef } from 'react'
import * as T from 'three'
import { district } from './Buildings'
import { HardwareSet, base } from './Hardware'
import { dispose } from './shapes'
import { sim, useSim, selected, pulse } from '../store/useSimStore'
import { isInspection } from '../sim/scenarios.ts'

import { overview, views } from './views'
function CameraRig() {
  const ref = useRef<ComponentRef<typeof OrbitControls>>(null)
  const focus = useSim(s => s.focus), { cam, selected: id, zoom } = useSim(s => s.cfg)
  const aspect = useThree(s => s.size.width / s.size.height)
  const transition = useRef(true)
  const [eye, look] = useMemo(() => {
    const n = selected(), y = base(n) + (zoom ? .29 : .27)
    const side = n.z > 2 ? -1 : 1
    const x = n.x + side * (cam === 5 ? -.033 : .014)
    const distance = (zoom ? .55 : .81) * Math.max(1, .67 / aspect)
    const [p, q] = views[cam].pose ?? [[x - .027 * side, y + .19, n.z + side * distance], [x, y, n.z + .038 * side]]
    const a = new T.Vector3(...p), b = new T.Vector3(...q)
    if (cam === 0) a.sub(b).multiplyScalar(Math.max(1, 1.28 / aspect)).add(b)
    return [a, b]
  }, [cam, isInspection(cam) ? id : 0, zoom, aspect, focus])
  useEffect(() => { transition.current = true }, [eye])
  useFrame(({ camera }, dt) => {
    const c = ref.current
    const alpha = 1 - Math.exp(-Math.min(dt, .1) * 6)
    const fov = views[cam].photo ? 66 : cam === 1 || cam === 3 ? 55 : 48
    if (camera instanceof T.PerspectiveCamera && camera.fov !== fov) {
      camera.fov = Math.abs(camera.fov - fov) < .025 ? fov : T.MathUtils.lerp(camera.fov, fov, alpha)
      camera.updateProjectionMatrix()
    }
    if (!c || !transition.current) return
    camera.position.lerp(eye, alpha); c.target.lerp(look, alpha)
    c.update()
    if (camera.position.distanceTo(eye) < .002) transition.current = false
  })
  return <OrbitControls ref={ref} makeDefault onStart={() => { transition.current = false }} enableDamping minDistance={.25} maxDistance={185} maxPolarAngle={Math.PI * (cam === 0 ? .498 : .62)} />
}
function InspectionLight() {
  const { cam, selected: id, sky } = useSim(s => s.cfg)
  if (!isInspection(cam)) return null
  const n = sim.nodes[id - 1], side = n.z > 2 ? -1 : 1
  return <pointLight position={[n.x - .31 * side, base(n) + .71, n.z + .55 * side]}
    intensity={sky === 0 ? 1.35 : .65} distance={1.8} color="#fff5e9" />
}
function Sky({ sky, horizon }: { sky: number, horizon: string }) {
  const geometry = useMemo(() => {
    const g = new T.SphereGeometry(290, 32, 32), pos = g.getAttribute('position')
    const colors = new Float32Array(pos.count * 3)
    const low = new T.Color(horizon), high = new T.Color(['#03071a', '#5398de', '#898d95'][sky])
    for (let j = 0; j < pos.count; j++) {
      low.clone().lerp(high, Math.min(1, Math.max(0, pos.getY(j) / 210)) ** .62).toArray(colors, j * 3)
    }
    return g.setAttribute('color', new T.BufferAttribute(colors, 3))
  }, [sky, horizon])
  useEffect(() => () => geometry.dispose(), [geometry])
  const sphere = useRef<T.Mesh>(null)
  useFrame(({ camera }) => sphere.current?.position.copy(camera.position))
  return <mesh ref={sphere} geometry={geometry} renderOrder={10}>
    <meshBasicMaterial vertexColors side={T.BackSide} fog={false} depthWrite={false} />
  </mesh>
}
function World() {
  const heat = useSim(s => s.cfg.heat), sky = useSim(s => s.cfg.sky), night = sky === 0
  const buildings = useMemo(() => district(night), [night])
  useEffect(() => () => dispose(buildings), [buildings])
  const fog = useRef<T.FogExp2>(null)
  const elapsed = useRef(0), frames = useRef(0), duration = useRef(0)
  useFrame(({ gl }, dt) => {
    frames.current++
    duration.current += dt
    if (duration.current >= 1) {
      sim.performance = { fps: Math.round(frames.current / duration.current), calls: gl.info.render.calls, triangles: gl.info.render.triangles }
      frames.current = duration.current = 0
    }
    sim.advance(dt)
    elapsed.current += dt
    if (elapsed.current > .25) { pulse(); elapsed.current = 0 }
    if (fog.current) fog.current.density = sky === 2 ? .004 + sim.cfg.ambient * .000078 : night ? .011 : .009
  }, -2)
  const color = night ? '#1d2a46' : sky === 2 ? '#c7c2b5' : '#e1edf6'
  return <>
    <color attach="background" args={[color]} /><fogExp2 ref={fog} attach="fog" args={[color, .009]} />
    <Sky sky={sky} horizon={color} />
    <hemisphereLight args={[night ? '#acccff' : '#fffaff', night ? '#64517a' : '#baa993', night ? 1.05 : 1.65]} />
    <directionalLight position={[23, 46, 14]} intensity={night ? .66 : 2.15} color={night ? '#a2caff' : '#fff3d8'}
      castShadow={!night} shadow-mapSize={[2048, 2048]} shadow-camera-left={-48} shadow-camera-right={48} shadow-camera-top={42} shadow-camera-bottom={-42} shadow-camera-far={130} shadow-bias={-.0004} />
    <pointLight position={[-12, 3, -15]} color="#ffce77" intensity={night ? 56 : 9} distance={16} />
    <pointLight position={[-6.91, 3.08, -18.8]} color="#ffdb91" intensity={night ? 39 : 3} distance={13} />
    <primitive object={buildings} /><InspectionLight /><HardwareSet /><TrafficSystem />{heat && <HeatmapPlane />}<CameraRig /><Network />
  </>
}
export function IntersectionScene() {
  return <Canvas dpr={[1, 1.5]} shadows="percentage" gl={{ antialias: true, alpha: false }} camera={{ fov: 48, near: .029, far: 350, position: overview[0] }}><World /></Canvas>
}
