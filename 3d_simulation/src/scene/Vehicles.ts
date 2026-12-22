import * as T from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { Batch, dispose } from './shapes.ts'

const tyre = '#19191c', glass = '#243640', silver = '#a7abae'
function scooter(b: Batch, style: number) {
  const jacket = ['#323842', '#128952', '#e8e2d6', '#e8bc30', '#7997b4'][style]
  const paint = ['#c13130', '#292c30', '#f3ede1', '#862832', '#4d5157'][style]
  const helmet = ['#ebded1', '#10a453', '#3c4659', '#e1b333', '#f0ece1'][style]
  b.box([-.34, .55, 0], [.83, .38, .43], paint, [0, 0, -.17])
  b.box([.14, .31, 0], [.81, .12, .44], tyre)
  b.box([.54, .68, 0], [.25, .78, .4], paint, [0, 0, -.21])
  b.orb([.63, .6, 0], [.27, .092, .14], paint)
  b.box([.55, 1.03, 0], [.21, .16, .54], paint)
  b.box([-.34, .77, 0], [.89, .136, .44], tyre, [0, 0, -.05])
  b.box([-.81, .56, 0], [.055, .24, .21], tyre, [0, 0, .27])
  b.box([-.85, .56, 0], [.02, .15, .19], '#deddd4', [0, 0, .27])
  b.box([-.78, .71, 0], [.06, .115, .28], '#be1818')
  b.box([.67, 1.04, 0], [.061, .116, .3], '#ffefcd')
  b.box([-.54, .31, .2], [.59, .12, .119], '#606368', [0, 0, -.12])
  b.orb([-.038, 1.1, 0], [.215, .376, .246], jacket)
  b.orb([.045, 1.527, 0], [.158, .197, .151], '#c79473')
  b.orb([.019, 1.624, 0], [.191, .138, .187], helmet)
  b.box([.173, 1.58, 0], [.131, .023, .235], tyre)
  b.box([.186, 1.468, 0], [.058, .127, .206], '#dfdfd4', [0, 0, -.23])
  if (style === 1) b.box([-.546, 1.024, 0], [.52, .5, .54], '#197b4e')
  for (const s of [-1, 1]) {
    b.box([.13, 1.214, s * .237], [.35, .135, .128], jacket, [0, 0, -.66])
    b.box([.391, 1.083, s * .243], [.286, .109, .12], jacket, [0, 0, -.17])
    b.box([.135, .806, s * .192], [.45, .17, .15], '#283142', [0, 0, -.18])
    b.box([.26, .608, s * .214], [.146, .392, .142], '#283142', [0, 0, -.31])
    b.box([.248, .413, s * .214], [.252, .094, .137], tyre)
    b.box([.586, 1.156, s * .26], [.017, .21, .016], silver, [s * .39, 0, 0])
    b.box([.585, 1.245, s * .311], [.045, .075, .117], tyre)
  }
}
function bus(b: Batch, blue: boolean) {
  b.box([0, 1.49, 0], [9, 2.38, 2.24], blue ? '#8bd1de' : '#f5bc4c')
  b.box([0, 2.14, 0], [9.04, 1.1, 2.27], glass)
  b.box([0, 2.79, 0], [9, .17, 2.24], '#e1e5e1')
  b.box([-.56, 2.98, 0], [3.42, .28, 1.8], '#c2c6c8')
  for (let i = -4; i <= 4; i++) b.box([i, 2.15, 0], [.064, 1.18, 2.29], '#161f22')
  b.box([0, .584, 0], [9.01, .55, 2.29], blue ? '#2459a8' : '#b63732')
  b.box([0, 1.47, 0], [9.01, .085, 2.27], '#f6efdf')
  for (const x of [3.52, -1.05]) {
    b.box([x, 1.34, 1.147], [1.25, 2.1, .045], glass)
    b.box([x, 1.34, 1.18], [.043, 2.1, .036], silver)
  }
  b.box([4.53, 2.54, 0], [.05, .24, 2.12], tyre)
  for (let i = 0; i < 11; i++) b.box([4.566, 2.54, i * .123 - .63], [.03, .086, .087], '#feb346')
  b.box([4.513, 1.39, 0], [.054, .44, 2.18], glass)
  for (let j = 0; j < 4; j++) b.box([-4.53, .97 + j * .11, 0], [.04, .057, 1.48], tyre)
}

// Each section is [height, rear X, front X, half width]. Build a raked cabin
// and tapered bumpers once per style, then merge with the instanced geometry.
function body(geo: T.BufferGeometry[], color: string, sections: number[][]) {
  const vertices: number[] = [], indices: number[] = []
  for (const [y, l, r, w] of sections) {
    const i = vertices.length / 3
    vertices.push(l, y, -w, l, y, w, r, y, w, r, y, -w)
    if (i) for (let j = 0; j < 4; j++) {
      const a = i + j, b = i + (j + 1) % 4
      indices.push(a - 4, b - 4, b, a - 4, b, a)
    }
  }
  const k = vertices.length / 3 - 4
  indices.push(k, k + 1, k + 2, k, k + 2, k + 3, 0, 2, 1, 0, 3, 2)
  const shell = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(vertices, 3)).setIndex(indices).toNonIndexed()
  shell.computeVertexNormals()
  tint(geo, shell, new T.Color(color))
}
function tint(geo: T.BufferGeometry[], g: T.BufferGeometry, c: T.Color) {
  const colors = new Float32Array(g.attributes.position.count * 3)
  for (let i = 0; i < colors.length; i += 3) c.toArray(colors, i)
  g.setAttribute('color', new T.BufferAttribute(colors, 3))
  g.deleteAttribute('uv'); geo.push(g)
}
function car(b: Batch, style: number, geo: T.BufferGeometry[]) {
  const paint = ['#f6f4ea', '#24acb8', '#252a32', '#a7322f', '#a1a5ab'][style]
  const suv = style === 0 || style === 2, h = suv ? 1.62 : 1.43
  body(geo, paint, [[.22, -1.94, 1.94, .78], [.42, -2.075, 2.075, .876], [.83, -2.06, 2, .904], [.983, -1.93, 1.09, .89]])
  body(geo, glass, [[.985, suv ? -1.96 : -1.76, 1.13, .862], [h, suv ? -1.61 : -1.07, .39, .717]])
  body(geo, paint, [[h, suv ? -1.67 : -1.11, .43, .741], [h + .077, suv ? -1.49 : -.98, .3, .66]])
  if (style === 1) b.box([-.31, h + .18, 0], [.35, .18, .72], '#fff5bc')
  for (const s of [-1, 1]) {
    b.box([-.328, (h + .98) / 2, s * .794], [.108, h - .92, .054], tyre, [-s * .257, 0, 0])
    b.box([.841, 1.082, s * .931], [.23, .112, .166], paint)
    b.box([0, .304, s * .864], [2.34, .114, .068], tyre)
    for (const x of [-1.07, -.04]) b.box([x, .91, s * .895], [.18, .039, .03], silver)
  }
  b.box([2.064, .55, 0], [.065, .28, 1.1], tyre)
  b.box([-2.07, .773, 0], [.039, .064, 1.59], '#902227')
}
function minibus(b: Batch, geo: T.BufferGeometry[]) {
  const paint = '#eeeee8'
  body(geo, paint, [[.24, -2.55, 2.54, .86], [.44, -2.66, 2.66, .933], [.94, -2.64, 2.54, .94], [1.06, -2.62, 1.96, .941]])
  body(geo, glass, [[1.06, -2.62, 1.96, .936], [1.97, -2.58, 1.37, .869]])
  body(geo, paint, [[1.97, -2.61, 1.41, .884], [2.19, -2.47, 1.32, .793]])
  for (const x of [-2.51, -1.23, .04, 1.35]) b.box([x, 1.52, 0], [.084, .94, 1.854], paint)
  b.box([0, .663, 0], [5.26, .13, 1.898], '#62ab4e')
  b.box([0, .537, 0], [5.26, .069, 1.898], '#eead33')
  b.box([2.645, .658, 0], [.065, .28, 1.11], tyre)
}
export function fleet(kind: number, style: number) {
  const b = new Batch(), geo: T.BufferGeometry[] = []
  const bike = kind === 0, coach = kind === 2, van = kind === 3
  const w = bike ? .51 : coach ? 2.24 : van ? 1.88 : 1.79, l = bike ? 1.85 : coach ? 9 : van ? 5.32 : 4.15
  if (bike) scooter(b, style)
  else if (coach) bus(b, style === 0)
  else if (van) minibus(b, geo)
  else car(b, style, geo)
  for (const s of [-1, 1]) {
    for (const side of bike ? [0] : [-1, 1]) {
      const r = coach ? .47 : bike ? .267 : .34, x = s * l * .325, z = side * w * .45
      b.cyl([x, r, z], r, bike ? .135 : .29, tyre, [Math.PI / 2, 0, 0])
      b.cyl([x, r, z], r * .61, bike ? .143 : .3, silver, [Math.PI / 2, 0, 0])
    }
    if (!bike) {
      b.box([l / 2 - .039, .795, s * w * .344], [.149, .136, w * .214], '#fff5d0')
      b.box([-l / 2, .804, s * w * .334], [.08, .155, w * .204], '#db251e')
      b.box([s * (l / 2 + .042), .53, 0], [.036, .141, .44], coach || style === 1 ? '#f4c442' : '#e8e8de')
    }
  }
  const root = b.finish()
  root.children.forEach(o => {
    if (!(o instanceof T.InstancedMesh)) return
    const m = new T.Matrix4(), c = new T.Color()
    for (let j = 0; j < o.count; j++) {
      o.getMatrixAt(j, m); o.getColorAt(j, c)
      const g = (o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone()).applyMatrix4(m)
      tint(geo, g, c)
    }
  })
  dispose(root)
  const mesh = new T.InstancedMesh(mergeGeometries(geo), new T.MeshStandardMaterial({ vertexColors: true, roughness: .44, metalness: .17, emissive: '#ffffff', emissiveIntensity: .006 }), 160)
  mesh.frustumCulled = false; mesh.castShadow = mesh.receiveShadow = true
  return mesh
}
