import { Batch, texture } from './shapes'
import { palm } from './Greenery'
import { piers } from '../sim/scenarios.ts'

// The steel pedestrian crossing passes below the concrete guideway, near Co.opmart.
function footbridge(b: Batch) {
  const x = 46, steel = '#93999a', trim = '#636e72'
  b.box([x, 5.76, 0], [2.48, .48, 29], steel)
  for (const s of [-1, 1]) {
    b.box([x + s * 1.17, 6.6, 0], [.065, .065, 29], trim)
    b.box([x + s * 1.17, 7.12, 0], [.08, .08, 29], trim)
    for (let z = -14.4; z <= 14.4; z += 1.2) {
      b.box([x + s * 1.18, 6.5, z], [.063, 1.25, .083], trim)
      b.box([x, 5.48, z], [2.5, .12, .1], trim)
    }
    const z = s * 14.3
    b.cyl([x, 2.75, z], .3, 5.5, steel)
    b.cyl([x, 2.75, s * 1.19], .25, 5.5, steel)
    b.box([x, 5.75, z], [2.48, .5, 2], steel)
    b.cyl([x - 6.6, 1.45, z], .17, 2.9, steel)
    for (let j = 0; j < 36; j++) {
      const u = x - 1.4 - j * .32, y = 5.82 - j * .16
      b.box([u, y, z], [.33, .17, 1.94], steel)
      if (j % 3 === 0) for (const d of [-.97, .97]) b.box([u, y + .54, z + d], [.05, 1.21, .05], trim)
    }
    for (const d of [-.97, .97]) for (const y of [2.88, 3.58, 4.15])
      b.box([x - 7, y, z + d], [12.98, y < 3 ? .32 : .06, .08], trim, [0, 0, Math.atan(.5)])
  }
}
function lanesSign(b: Batch, s: number) {
  const map = texture(1024, 192, c => {
    c.fillStyle = '#104ca5'; c.fillRect(0, 0, 1024, 192)
    c.fillStyle = '#f3f6f2'
    for (let i = 0; i < 5; i++) {
      const x = 102 + i * 205
      c.fillRect(i * 205, 0, 4, 192)
      if (i < 4) {
        const y = i < 2 ? 93 : 45
        c.fillRect(x - 60, y, 120, 26); c.fillRect(x - 44, y - 25, 88, 8)
        for (const d of [-1, 1]) {
          c.fillRect(x + d * 42 - 5, y - 22, 10, 24)
          c.fillRect(x + d * 44 - 9, y + 24, 18, 12)
        }
      }
      if (i >= 2) for (const y of i === 4 ? [51, 136] : [130]) {
        for (const d of [-1, 1]) { c.beginPath(); c.arc(x + d * 36, y, 16, 0, Math.PI * 2); c.fill() }
        c.fillRect(x - 35, y - 12, 72, 9); c.fillRect(x + 24, y - 31, 9, 28)
        c.beginPath(); c.arc(x, y - 30, 12, 0, Math.PI * 2); c.fill()
      }
    }
  })
  b.cyl([s * 23, 3.4, s * 1.72], .105, 6.8, '#82878a')
  b.box([s * 23, 6.7, s * 4.7], [.1, .1, 6.1], '#838889')
  b.box([s * 23, 6.18, s * 7.18], [.15, 1.35, 7.6], '#777b7d')
  b.plane([s * 22.91, 6.18, s * 7.18], 7.55, 1.31, map, [0, -s * Math.PI / 2, 0])
}

export function metro(b: Batch) {
  const concrete = '#b6b1a5'
  footbridge(b)
  for (const s of [-1, 1]) {
    lanesSign(b, s)
    b.box([s * 53, .21, 0], [90, .42, 4.3], concrete)
    b.box([s * 53, .45, 0], [90, .32, 3.9], '#54513d')
    b.cyl([s * 8, .21, 0], 2.15, .42, concrete)
    b.cyl([s * 8, .45, 0], 1.95, .32, '#54513d')
    for (const d of [-1, 1]) {
      for (let i = 0; i < 88; i++) {
        const x = s * (8.5 + i)
        b.box([x, .26, d * 2.08], [1, .42, .2], i % 2 ? '#ce4238' : '#eee9db')
        if (Math.abs(Math.abs(x) - 11) < 1.7) continue
        for (let j = 0; j < 3; j++) b.add('palm', [x, .85, d * 1.27], [1.14, .94, 1], ['#4e752f', '#729344', '#57783a'][j], [.35, i + j, .6 * j - .6])
      }
    }
    for (let i = 14; i < 94; i += 3.7) {
      if (piers.some(x => Math.abs(x - i) < 1.6)) continue
      palm(b, s * i, .76 * Math.cos(i), 1.87 + .45 * Math.sin(i), 1.62)
    }
    // Longitudinal girders with recessed soffits, barriers and expansion joints.
    b.box([0, 9.82, s * 2.04], [212, .44, 4.08], '#a4a094')
    b.box([0, 10.37, s * 4], [212, 1.26, .21], '#bdbcb4')
    b.box([0, 10.97, s * 4], [212, .12, .25], '#888781')
    for (const z of [.49, 3.12]) b.box([0, 9.06, s * z], [212, 1.3, .52], '#9b9689', [z > 2 ? .22 * s : 0, 0, 0])
    b.box([0, 8.48, s * 1.75], [212, .18, 2.87], '#90897c')
    for (const z of [1.26, 2.72]) b.box([0, 10.18, s * z], [212, .14, .12], '#a99c89')
    for (let x = -105; x < 106; x += .85) b.box([x, 10.07, s * 1.98], [.2, .1, 2.34], '#544f48')
    for (let x = -105; x < 106; x += 2.75) b.box([x, 10.38, s * 4.11], [.025, 1.17, .024], '#8e908a')
  }
  for (const x of piers) {
    b.box([x, 3.9, 0], [2.26, 7.8, 2.1], concrete)
    b.box([x, 7.83, 0], [2.7, .85, 7.42], concrete)
    for (const s of [-1, 1]) {
      b.box([x, 6.94, s * 2.05], [2.42, 3.25, .84], concrete, [s * 1.08, 0, 0])
      b.box([x, 8.3, s * 1.88], [1.96, .2, 2.48], '#524e46')
      b.box([x, 10.32, s * 4.11], [.066, 1.3, .05], '#534f48')
      for (let j = 1; j < 5; j++) b.box([x, j * 1.38, s * 1.05], [2.25, .014, .01], '#8e887d')
      if (Math.abs(x) <= 55) b.label([x, 1.45, s * 1.064], .68, .24, 'GR' + (15 - (x - 11) / 22), '#aaa597', '#893f35', s > 0 ? 0 : Math.PI)
    }
    b.cyl([x + 1.19, 4.4, 0], .082, 7.9, '#706e68')
  }
}
