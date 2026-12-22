import { Batch } from './shapes'
import { tree } from './Greenery'
import { campus, supermarket } from './Landmarks'
import { storefront } from './Storefront'
import { road } from './RoadAndViaduct'
const signs = ['PHỞ HÀ NỘI', 'TRÀ CHANH', 'HIỆU THUỐC', 'BÁNH MÌ', 'CÀ PHÊ 24H', 'NHÀ SÁCH', 'HÀ ĐÔNG', 'KÍNH MẮT']
const hues = ['#c7482f', '#157682', '#20704e', '#ac5531', '#394264', '#214f96', '#8d394b', '#287a97']
function shop(b: Batch, x: number, z: number, w: number, h: number, a: number, i: number, name: string, night: boolean, accent = hues[i % 8]) {
  const dx = Math.cos(a), dz = Math.sin(a)
  const part = (u: number, y: number, v: number, W: number, H: number, D: number, c: string, light = false) =>
    b.box([x + dx * u + dz * v, y, z - dz * u + dx * v], [W, H, D], c, [0, a, 0], light)
  part(0, h / 2, -5, w - .08, h, 10, ['#b7aa9c', '#8e98ad', '#bbb8b3', '#9a8779'][i % 4])
  part(0, h + .13, -5, w, .26, 10, '#646c7c')
  part(0, h + .7, -4, w * .47, 1.4, 4, '#828e9a')
  b.cyl([x - 4 * dz, h + 1.9, z - 4 * dx], .7, 1.35, '#b1bcc6')
  for (let j = 0; j < 3; j++) {
    const u = w * (j - 1) * .3
    part(u, 1.6, .05, w * .28, 2.86, .1, j === i % 3 ? '#edcda2' : '#536170', night && j === i % 3)
    for (let k = 5.35; k < h; k += 3.15) {
      const lit = night && (i + Math.floor(k) + j * 3) % 5 < 2
      part(u, k, .06, w * .24, 1.83, .14, lit ? ['#ffce85', '#adc7d8', '#edd6aa'][j] : '#344455', lit)
      part(u, k, .15, .07, 1.85, .08, '#606e7b')
      if (j === 0) part(0, k - 1.28, .29, w, .22, .85, '#e2dfd9')
    }
  }
  // Roller shades, rails, wall-mounted condensers and the canopy over the display.
  if (i % 3 !== 1) {
    part(0, 2.94, .54, w, .13, 1.2, accent)
    part(0, 2.78, 1.09, w, .25, .08, accent)
  }
  for (let k = 4.09; k < h - 1.1; k += 3.15) {
    if (i % 2 === 0) {
      part(0, k + .84, .69, w, .06, .06, '#383632')
      for (let j = 0; j < 9; j++) part(w * (j - 4) * .12, k + .42, .69, .039, .86, .04, '#494740')
    } else {
      part(w * .34, k + .43, .39, .92, .66, .59, '#dfdcce')
      part(w * .35, k + .43, .7, .55, .45, .05, '#747577')
    }
  }
  part(0, 3.48, .17, w, 1.02, .35, accent)
  b.label([x + dz * .36, 3.48, z + dx * .36], w - .2, .95, name, accent, '#fff1cc', a)
  if (night) b.pool([x + dz * 1.55, .184, z + dx * 1.55], w, 4, '#665235')
}

export function district(night: boolean) {
  const b = new Batch()
  road(b, night)
  storefront(b, night)
  supermarket(b, night)
  campus(b, night)
  // Street numbers increase away from the store on the same side as 20 Trần Phú.
  const row: [string, string, number, number][] = [
    ['TRUNG TÂM BẢO HÀNH', '#3b6888', 4.82, 16.8],
    ['22  PHƯƠNG ĐÔNG  •  IN PHOTOCOPY', '#d59c1d', 5, 10.5],
    ['BADASS', '#226270', 5.4, 9.7],
    ['HẢI TRIỀU', '#c32626', 6.1, 9.9],
    ['KÍNH MẮT', '#167456', 5, 13.4],
    ['BẮC Á', '#a43835', 6.15, 19.9]
  ]
  let start = 18
  for (const [i, [name, color, w, h]] of row.entries()) {
    shop(b, -start - w / 2, -17, w, h, 0, i, name, night, color)
    b.label([-start - w / 2, 4.59, -16.21], w - .2, .91, ['SỬA CHỮA ĐIỆN THOẠI', 'VĂN PHÒNG PHẨM', '24 • TRẦN PHÚ', 'ĐỒNG HỒ HẢI TRIỀU', 'MẮT KÍNH', 'BẮC Á BANK'][i], color, '#f9f6eb')
    start += w
  }
  for (const x of [-18.2, -23.2, -31.7, -40.7, -49, -58, -70, -82, 54, 68, 83]) tree(b, x, -13.74, 7.3 + Math.sin(x) * 1.45)
  for (let i = 0; i < 6; i++) {
    shop(b, -start - 3.4 - i * 6.8, -17, 6.8, 8 + i % 4 * 3, 0, i, signs[i], night)
    shop(b, 49.5 + i * 7, -17, 7, 11 + i % 3 * 3, 0, i + 2, signs[i + 2], night)
  }
  for (let i = 0; i < 10; i++) {
    shop(b, -27.3 - i * 6.6, 17, 6.6, 10 + (i * 7) % 4 * 3, Math.PI, i, signs[i % 8], night)
    if (i % 2 === 1) tree(b, -27 - i * 6.6, 13.66, 7.1 + i % 3)
  }
  for (const s of [-1, 1]) for (const d of [-1, 1]) {
    const titles = s < 0 ? ['TOKYOLIFE', '12 • MÌ CAY SEOULWIN', 'MUSIC BOX HÀ ĐÔNG'] : ['21 • VPP HẢI LINH', '39 • MIN MIN STORE']
    const first = d < 0 ? (s < 0 ? 36.5 : 39) : (s < 0 ? 44 : 55)
    for (let i = 0; i < 9; i++) {
      const j = i + 3 + d * s
      const z = s * (first + i * 7)
      shop(b, 8 * d, z, 7, 10 + (j * 7) % 4 * 3, -d * Math.PI / 2, j, d < 0 && titles[i] || signs[j % 8], night)
      if (i % 3 === 1) tree(b, 5.98 * d, z, 6.9 + Math.sin(z))
    }
  }
  for (const s of [-1, 1]) for (const d of [-1, 1]) {
    for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) {
      const x = d * (27 + 15 * i), z = s * (38 + 17 * j)
      if (Math.abs(z) < 55 && (x > 0 || (s > 0 && i < 2))) continue
      const h = 9 + ((i + 1) * (j + 4) * 7 + d * 3 + s * 5) % 26
      b.box([x, h / 2, z], [14.6, h, 15.5], ['#c8c6bd', '#989e9b', '#a2a5af', '#b6a590'][(i + j) % 4])
      for (let k = 2; k < h; k += 3) b.box([x, k, z - s * 7.78], [12.8, 1.21, .15], k % 4 === 0 ? '#bea883' : '#394956', undefined, night && k % 4 === 0)
    }
  }
  // Set back the skyline beyond the simulated entrances to the traffic network.
  for (const s of [-1, 1]) for (let i = -4; i <= 4; i++) {
    const h = 13 + (i * 7 + 31 + s * 6) % 33
    for (const side of [true, false]) {
      const x = side ? i * 16 : s * 116, z = side ? s * 119 : i * 16
      b.box([x, h / 2, z], [14, h, 14], '#acb2b6')
      for (let j = 2; j < h; j += 3) b.box(side ? [x, j, z - s * 7] : [x - s * 7, j, z], side ? [11, 1, .1] : [.1, 1, 11],
        night && (i + j) % 4 === 0 ? '#eeccaa' : '#53626b', undefined, night && (i + j) % 4 === 0)
    }
  }
  return b.finish()
}
