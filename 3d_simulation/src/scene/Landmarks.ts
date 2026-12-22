import { Batch, texture } from './shapes'
import { palm, tree } from './Greenery'

function tower(b: Batch, x: number, z: number, w: number, depth: number, floors: number, base: number, campus: boolean, night: boolean) {
  const face = z > 0 ? -1 : 1
  const wall = campus ? '#e7c789' : '#f0ecdf', h = floors * 3.05
  b.box([x, base + h / 2, z], [w, h, depth], wall)
  for (let i = 0; i < floors; i++) {
    const y = base + i * 3.05 + 1.52
    for (let u = 1.44; u < w; u += 3) {
      const lit = night && (u * 5 + i * 7) % 11 < 4
      b.box([x - w / 2 + u, y, z + face * depth / 2], [1.62, 1.51, .16], lit ? '#efd19d' : '#536573', undefined, lit)
      b.box([x - w / 2 + u, y, z + face * (depth / 2 + .1)], [.08, 1.56, .09], wall)
    }
    for (let v = 1.52; v < depth; v += 3) b.box([x - w / 2, y, z - depth / 2 + v], [.19, 1.52, 1.62], night && (i * 17 + v) % 13 < 4 ? '#e3c395' : '#51616b', undefined, night && (i * 17 + v) % 13 < 4)
    if (!campus) {
      for (const s of [-1, 1]) {
        b.box([x + w * .33 * s, y - 1.25, z + depth / 2 + .38], [3.35, .26, 1.35], '#e7e2d9')
        b.box([x + w * .33 * s, y - .83, z + depth / 2 + 1], [3.35, .78, .12], '#c4c5bf')
      }
    }
  }
  b.box([x, base + h + .18, z], [w + .7, .36, depth + .7], '#bebeb5')
  b.box([x, base + h + 1.31, z], [w * .58, 2.32, depth * .75], wall)
  b.box([x, base + h * .5, z + face * (depth / 2 + .26)], [campus ? 5.2 : 3.5, h, .44], campus ? '#456f88' : '#8ba4b0')
  for (let i = 0; i < floors; i++) b.box([x, base + i * 3.05, z + face * (depth / 2 + .52)], [campus ? 5.3 : 3.6, .12, .12], '#e0d5bf')
}

export function supermarket(b: Batch, night: boolean) {
  const blue = '#254b90'
  tower(b, 24, -32, 24, 15, 18, 9, false, night)
  tower(b, 42, -34, 12, 12, 16, 9, false, night)
  b.box([28, 4.52, -29], [36, 9.05, 20], '#dedcd3')
  for (const y of [1.85, 5.45, 8.18]) {
    b.box([28, y, -18.86], [36, 1.71, .35], '#425b6e')
    b.box([9.91, y, -29], [.35, 1.71, 20], '#425b6e')
    for (let j = 0; j < 24; j++) b.box([10.56 + 1.51 * j, y, -18.64], [.082, 1.78, .12], '#e2e4df')
    for (let j = 0; j < 14; j++) b.box([9.68, y, -19.32 - 1.46 * j], [.15, 1.75, .08], '#d8dbd6')
  }
  for (const y of [4, 6.66, 9.32]) {
    b.box([28, y, -18.51], [36.9, .93, .93], blue)
    b.box([9.69, y, -29], [.87, .93, 21], blue)
  }
  b.label([16, 5.45, -18.29], 11.76, 1.41, 'KHU ĐÔ THỊ MỚI', '#c2bdb2', '#9a6119')
  b.label([16, 3.85, -17.99], 11.64, .98, '◆  Domino’s Pizza', '#222831', '#fffdf3')
  const sign = texture(1024, 256, c => {
    c.fillStyle = '#fffef7'; c.fillRect(0, 0, 1024, 256)
    c.font = 'bold italic 157px Arial'
    c.fillStyle = '#174c95'; c.fillText('Co.op', 57, 180)
    c.fillStyle = '#da246a'; c.fillText('mart', 504, 180)
    c.fillStyle = '#5c992f'; c.font = 'bold 32px Arial'; c.fillText('HÀ ĐÔNG', 710, 225)
  })
  b.plane([29, 6.6, -17.94], 14, 4.9, sign)
  for (let x = 11; x < 46; x += 5.5) b.cyl([x, 2.07, -18.19], .17, 4.13, '#b4b1ac')
  // Covered parking along the side street, with advertising panels.
  for (let i = 0; i < 6; i++) {
    const z = -18.8 - 3.9 * i
    b.box([8.21, 3.15, z], [3.51, .15, 3.91], '#454b58', [0, 0, .08])
    b.cyl([6.74, 1.61, z - 1.8], .054, 3, '#a7a7a6')
    b.box([6.74, 1, z], [.08, 1.35, 3.87], ['#053d7e', '#ca2667', '#6d9736'][i % 3])
  }
  b.label([6.42, 2.66, -21.6], 3.43, .8, 'Bãi giữ xe', '#10458a', '#fff', -Math.PI / 2)
  b.label([6.42, 2.66, -34], 3.05, .79, 'Lối vào  ↓', '#10458a', '#fff', -Math.PI / 2)
  for (const x of [10, 17.5, 23.8, 30.3, 49]) palm(b, x, -15.46, 7.3, 3.49)
  if (night) for (const x of [16, 27, 38]) b.pool([x, .2, -16], 12, 7, '#6583ac')
}

export function campus(b: Batch, night: boolean) {
  tower(b, 21, 39, 21, 15, 11, 0, true, night)
  tower(b, 54, 46, 30, 12, 8, 0, false, night)
  for (let j = 0; j < 20; j++) {
    const x = 10 + 4 * j
    if (j < 4 || j > 6) {
      b.box([x, 1.56, 17.5], [4, 2.82, .36], '#edcd94')
      b.box([x, .48, 17.42], [4, .65, .49], '#77756d')
      b.box([x, 3.06, 17.5], [4, .19, .71], '#ae5a37')
      b.box([x - 1.92, 1.65, 17.51], [.31, 3.17, .57], '#c8a264')
    }
    if (j % 2 === 0) tree(b, x + 1.7, 20.72, 7.6 + j % 5)
  }
  for (let j = 0; j < 8; j++) {
    const z = 19.5 + 4 * j
    b.box([8.19, 1.55, z], [.38, 2.84, 4], '#edcd94')
    b.box([8.19, 3.05, z], [.67, .17, 4], '#ae5a37')
  }
  for (const x of [24, 36]) b.box([x, 2.54, 17.6], [1, 5.1, 1.3], '#d3b77c')
  b.box([30, 4.84, 17.6], [13, 1.03, 1.43], '#e7c792')
  b.label([30, 4.81, 16.86], 12.2, .93, 'TRƯỜNG ĐẠI HỌC KIẾN TRÚC HÀ NỘI', '#a63228', '#ffdd78', Math.PI)
  for (let i = 0; i < 11; i++) {
    const x = 8.3 + i * 1.44
    b.cyl([x, .49, 15.4], .067, .68, '#ae4032')
    b.cyl([x, .55, 15.4], .07, .14, '#eee3d4')
    for (const s of [-1, 1]) b.box([x + .72 + s * .36, .6, 15.4], [.75, .025, .028], '#464441', [0, 0, s * .31])
  }
  for (const x of [8.75, 16.96, 27, 51, 65, 78]) tree(b, x, 13.46, 6.4 + Math.cos(x))
  // NIK filling station visible at the opposite entrance of Đại An.
  b.box([-16, 4.87, 23], [15.92, .89, 11.62], '#d42e29')
  b.box([-16, 4.41, 23], [15.93, .12, 11.63], '#fbf4dc', undefined, night)
  b.label([-16, 4.87, 17.16], 6.21, .88, 'NIK   PETRO', '#f3f3eb', '#174481', Math.PI)
  b.label([-8, 4.87, 23], 5.23, .88, 'NIK   PETRO', '#f3f3eb', '#174481', Math.PI / 2)
  for (const x of [-21, -16, -11]) {
    b.box([x, 2.25, 23], [.58, 4.5, .62], '#c63229')
    b.box([x, .28, 23], [1.3, .24, 5.49], '#9d9990')
    for (const d of [-1, 1]) {
      b.box([x, 1.18, 23 + 1.68 * d], [.84, 1.64, .66], '#d0d2d3')
      b.box([x, 1.58, 23 + 1.68 * d], [.89, .53, .69], '#32373d')
      b.box([x, .73, 23 + 1.68 * d], [.86, .51, .68], '#c0332c')
    }
    if (night) b.pool([x, .175, 23], 8, 11, '#ffdeb4')
  }
  tower(b, -35, 39, 18, 12, 12, 0, true, night)
  b.box([-16, 4.54, 32.2], [16, 9.09, 6.4], '#dedbd3')
  for (const y of [3.1, 6.7]) b.box([-16, y, 28.93], [13, 1.55, .2], '#495056')
  for (const x of [-16, -9.85]) b.cyl([x, 1.44, 15.69], .069, 2.87, '#727a80')
  b.box([-12.92, 2.82, 14.93], [6.61, .16, 2.29], '#3267ab')
  b.box([-12.92, .64, 15.04], [4.8, .16, .55], '#939ba2')
  b.label([-12.92, 2.68, 13.74], 5.45, .47, 'ĐIỂM DỪNG XE BUÝT', '#184498', '#fff', Math.PI)
}
