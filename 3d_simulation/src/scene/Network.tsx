import { useEffect, useMemo, useRef } from 'react'
import * as T from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import { sim, useSim, legal, deploy, patch, refresh } from '../store/useSimStore'
import { GW, type Twin, idText } from '../sim/scenarios.ts'
import { base } from './Hardware'
import { halo } from './shapes'
function Arc({ n }: { n: Twin }) {
  const arc = useMemo(() => {
    const line = new T.QuadraticBezierCurve3(new T.Vector3(n.x, base(n) + .55, n.z), new T.Vector3((n.x + GW[0]) / 2, 5 + Math.hypot(n.x - GW[0], n.z - GW[2]) * .55, (n.z + GW[2]) / 2), new T.Vector3(...GW))
    const path = new T.Mesh(new T.TubeGeometry(line, 48, .027, 5, false), new T.MeshBasicMaterial({ color: '#36d7ff', transparent: true, opacity: .65, depthWrite: false }))
    const dot = new T.Sprite(new T.SpriteMaterial({ map: halo(), blending: T.AdditiveBlending, depthWrite: false }))
    dot.scale.setScalar(1.6)
    return { line, path, dot }
  }, [n.x, n.z])
  useEffect(() => () => { arc.path.geometry.dispose(); arc.path.material.dispose(); arc.dot.material.map?.dispose(); arc.dot.material.dispose() }, [arc])
  useFrame(() => {
    const age = sim.t + sim.fraction - n.lastTX
    const down = sim.t - n.lastDown < 2.15 && age > 1
    const bad = n.status === 'jam' || (age < 2 && n.result !== 'OK')
    const color = bad ? '#ff384e' : down ? '#2eff99' : '#2edcff'
    arc.path.material.color.set(color); arc.dot.material.color.set(color)
    arc.path.material.opacity = age < 2 ? .94 : .46
    arc.dot.visible = age < (down ? 2.15 : 1.05)
    arc.line.getPoint(down ? 1 - (age - 1) / 1.15 : Math.min(1, age), arc.dot.position)
  })
  return <><primitive object={arc.path} /><primitive object={arc.dot} /></>
}
function Markers() {
  const { gl, camera } = useThree()
  const rev = useSim(s => s.revision)
  const visible = useSim(s => s.cfg.labels && s.cfg.cam === 0)
  const placing = useSim(s => s.cfg.placing)
  const pins = useRef<HTMLButtonElement[]>([])
  const point = useMemo(() => new T.Vector3(), [])
  useEffect(() => {
    const canvas = gl.domElement, ray = new T.Raycaster(), plane = new T.Plane(new T.Vector3(0, 1, 0), -.2)
    function project(e: PointerEvent | MouseEvent) {
      const r = canvas.getBoundingClientRect()
      ray.setFromCamera(new T.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), camera)
      return ray.ray.intersectPlane(plane, new T.Vector3())
    }
    function place(e: MouseEvent) { const p = project(e); if (p && placing) deploy(p.x, p.z) }
    if (placing) canvas.addEventListener('click', place)
    const parent = document.getElementById('markers')!
    const list = visible ? [...sim.nodes, undefined] : []
    pins.current = list.map(n => {
      const el = document.createElement('button')
      el.className = 'pin'; el.innerHTML = '<i></i>' + (n ? idText(n.id) : 'Gateway')
      el.onclick = () => n ? patch({ selected: n.id }) : patch({ cam: 4 })
      el.onpointerdown = e => {
        if (!n || n.locked || placing) return
        let moved = false
        el.setPointerCapture(e.pointerId)
        el.onpointermove = ev => {
          if (Math.hypot(e.clientX - ev.clientX, e.clientY - ev.clientY) < 5) return
          const p = project(ev)
          if (p && legal(p.x, p.z)) { moved = true; n.x = p.x; n.z = p.z; el.style.translate = '0 22px' }
        }
        el.onlostpointercapture = () => { el.onpointermove = null; if (moved) { patch({ selected: n.id }); refresh() } }
      }
      parent.append(el); return el
    })
    return () => { canvas.removeEventListener('click', place); pins.current.forEach(p => p.remove()) }
  }, [camera, gl, rev, visible, placing])
  useFrame(({ size }) => {
    pins.current.forEach((el, i) => {
      const n = sim.nodes[i]
      if (n) point.set(n.x, base(n) + .58, n.z)
      else point.set(...GW)
      point.project(camera)
      el.hidden = point.z > 1 || point.z < -1 || (sim.nodes.length > 12 && !!n && n.id > 6 && n.id !== sim.cfg.selected)
      el.className = 'pin ' + (!n ? 'gateway' : n.status !== 'online' ? 'alert' : n.id === sim.cfg.selected ? 'selected' : '')
      el.style.transform = 'translate(-50%,-100%) translate(' + ((point.x + 1) * size.width / 2) + 'px,' + ((1 - point.y) * size.height / 2 - 22) + 'px)'
    })
  })
  return null
}
export function Network() {
  useSim(s => s.revision)
  const show = useSim(s => s.cfg.arcs && s.cfg.cam === 0)
  return <><Markers />{show && sim.nodes.map(n => n.status !== 'fault' && <Arc key={n.id} n={n} />)}</>
}
