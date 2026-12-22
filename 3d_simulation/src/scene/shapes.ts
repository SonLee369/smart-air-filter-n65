import * as T from 'three'
import type { Point } from '../sim/scenarios.ts'
export const tau = Math.PI * 2
export function texture(w: number, h: number, paint: (c: CanvasRenderingContext2D) => void) {
  const canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h
  paint(canvas.getContext('2d')!)
  const t = new T.CanvasTexture(canvas); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t
}
export function halo() {
  return texture(64, 64, c => {
    const g = c.createRadialGradient(32, 32, 0, 32, 32, 32)
    for (const [x, a] of [[0, 1], [.18, .55], [.5, .17], [1, 0]]) g.addColorStop(x, 'rgba(255,255,255,' + a + ')')
    c.fillStyle = g; c.fillRect(0, 0, 64, 64)
  })
}
type Item = { m: T.Matrix4, c: T.Color }
const zero: Point = [0, 0, 0]
export class Batch {
  root = new T.Group()
  buckets = new Map<string, Item[]>()
  dummy = new T.Object3D()

  add(shape: string, p: Point, s: Point, color: string, r: Point = zero, lit = false) {
    const k = shape + (lit ? '!' : '')
    if (!this.buckets.has(k)) this.buckets.set(k, [])
    this.dummy.position.set(...p); this.dummy.rotation.set(...r); this.dummy.scale.set(...s); this.dummy.updateMatrix()
    this.buckets.get(k)!.push({ m: this.dummy.matrix.clone(), c: new T.Color(color) })
  }
  box(p: Point, s: Point, c: string, r: Point = zero, lit = false) { this.add('box', p, s, c, r, lit) }
  cyl(p: Point, r: number, h: number, c: string, rot: Point = zero, lit = false) { this.add('tube', p, [r, h, r], c, rot, lit) }
  orb(p: Point, s: Point, c: string, lit = false) { this.add('orb', p, s, c, zero, lit) }
  pool(p: Point, w: number, d: number, c: string) { this.add('halo', p, [w, d, 1], c, [-Math.PI / 2, 0, 0]) }
  plane(p: Point, w: number, h: number, map: T.Texture, rot: Point = zero, opacity = 1) {
    const mesh = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map, transparent: opacity < 1, opacity, side: T.DoubleSide, depthWrite: opacity === 1 }))
    mesh.position.set(...p); mesh.rotation.set(...rot); this.root.add(mesh); return mesh
  }
  label(p: Point, w: number, h: number, text: string, bg: string, fg: string, angle = 0) {
    const tex = texture(768, 128, c => {
      c.fillStyle = bg; c.fillRect(0, 0, 768, 128); c.fillStyle = fg; c.textAlign = 'center'; c.textBaseline = 'middle'
      c.font = 'bold ' + Math.min(98, Math.floor(1250 / text.length)) + 'px Arial'
      c.fillText(text, 384, 68, 736)
    })
    this.plane(p, w, h, tex, [0, angle, 0])
  }
  wire(points: Point[], size: number, color: string) {
    const path = new T.CatmullRomCurve3(points.map(p => new T.Vector3(...p)))
    this.root.add(new T.Mesh(new T.TubeGeometry(path, 24, size, 6, false), new T.MeshStandardMaterial({ color })))
  }
  finish() {
    for (const [key, items] of this.buckets) {
      const shape = key.replace('!', '')
      const leaf = shape === 'palm' || shape === 'leaves'
      const geometry = shape === 'tube' ? new T.CylinderGeometry(1, 1, 1, 20) : shape === 'orb' ? new T.IcosahedronGeometry(1, 1) : shape === 'halo' || leaf ? new T.PlaneGeometry() : new T.BoxGeometry()
      const mat = leaf ? foliage(shape === 'palm') : shape === 'halo' ? new T.MeshBasicMaterial({ map: halo(), transparent: true, blending: T.AdditiveBlending, depthWrite: false }) :
        key.endsWith('!') ? new T.MeshBasicMaterial() : new T.MeshStandardMaterial({ roughness: .68, metalness: .08, flatShading: shape === 'orb' })
      const mesh = new T.InstancedMesh(geometry, mat, items.length)
      items.forEach(({ m, c }, i) => { mesh.setMatrixAt(i, m); mesh.setColorAt(i, c) })
      mesh.receiveShadow = mesh.castShadow = !key.endsWith('!') && shape !== 'halo'
      this.root.add(mesh)
    }
    return this.root
  }
}
export function dispose(root: T.Object3D) {
  root.traverse(o => {
    if (o instanceof T.InstancedMesh) o.dispose()
    if (o instanceof T.Mesh || o instanceof T.Sprite) {
      o.geometry.dispose()
      for (const m of [o.material].flat()) { m.map?.dispose(); m.dispose() }
    }
  })
}

// Cutout leaf clusters share two small procedural maps across the whole district.
function foliage(frond: boolean) {
  const map = texture(256, 256, c => {
    let seed = 3907
    const rand = () => (seed = seed * 16807 % 2147483647) / 2147483647
    if (frond) {
      for (let j = 0; j < 70; j++) {
        const t = j / 70, x = 128 + 14 * Math.sin(t * 3), y = 253 - t * 245
        c.fillStyle = '#baca9c'
        c.fillRect(x - 2, y - 4, 4, 6)
        for (const s of [-1, 1]) {
          const w = s * (78 + 27 * rand()) * Math.sin(t * Math.PI) ** .6
          c.fillStyle = ['#acbc91', '#d6e3ad', '#f1ffd8'][j % 3]
          c.beginPath(); c.moveTo(x, y)
          c.quadraticCurveTo(x + w * .6, y - 26, x + w, y - 17)
          c.quadraticCurveTo(x + w * .55, y - 20, x, y + 6); c.fill()
        }
      }
    } else {
      for (let i = 0; i < 1600; i++) {
        const a = rand() * tau, r = 117 * Math.sqrt(rand())
        c.fillStyle = ['#94a187', '#b2c199', '#e5efb4', '#fffcdc'][Math.floor(rand() * 4)]
        c.beginPath(); c.ellipse(128 + Math.cos(a) * r, 128 + Math.sin(a) * r, 4 + rand() * 6, 2 + rand() * 3, rand() * 3, 0, tau); c.fill()
      }
    }
  })
  return new T.MeshLambertMaterial({ map, alphaTest: .45, side: T.DoubleSide })
}
