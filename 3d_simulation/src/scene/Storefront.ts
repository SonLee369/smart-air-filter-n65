import * as T from 'three'
import { Batch, texture } from './shapes'
import { tree } from './Greenery'

const yellow = '#ffbb05', dark = '#18181c'
function fascia() {
  return texture(1024, 208, c => {
    c.fillStyle = '#19181c'; c.fillRect(0, 0, 1024, 208)
    c.fillStyle = '#ffcf09'; c.beginPath(); c.arc(108, 104, 86, 0, Math.PI * 2); c.fill()
    c.font = 'italic bold 100px Arial'; c.fillText('thegioididong', 210, 137, 764)
    c.font = 'italic bold 31px Arial'; c.fillText('.com', 883, 169)
    c.fillStyle = '#151417'; c.beginPath(); c.arc(132, 55, 14, 0, Math.PI * 2); c.fill()
    for (let j = 0; j < 6; j++) for (let k = 0; k < 3; k++) {
      const u = 115 - j * 9 + k * 12
      c.fillRect(u, 73 + j * 14, 11, 12)
    }
    for (let j = 0; j < 5; j++) for (let k = 0; k < 3; k++) {
      c.fillRect(84 - j * 10 + k * 11, 70 + j * 11, 8, 8)
      c.fillRect(139 - j * 6 + k * 11, 116 + j * 10, 8, 8)
    }
  })
}
function parking(b: Batch) {
  for (let i = 0; i < 12; i++) {
    const side = i < 8, x = side ? -6.8 : -13.8 - (i - 8) * .98, z = side ? -19.9 - i * .97 : -15.46
    const a = (side ? -Math.PI / 2 : Math.PI) + .18 + .13 * Math.sin(i)
    const paint = ['#473b39', '#e4e5dc', '#a12528', '#484c57', '#252835'][i % 5]
    const p = (u: number, y: number, v = 0): [number, number, number] => [x + u * Math.sin(a) + v * Math.cos(a), y, z + u * Math.cos(a) - v * Math.sin(a)]
    for (const u of [-.62, .62]) {
      b.cyl(p(u, .44), .28, .145, dark, [0, a, Math.PI / 2])
      b.cyl(p(u, .44), .153, .153, '#838383', [0, a, Math.PI / 2])
    }
    b.box(p(-.26, .78), [.45, .42, 1.06], paint, [0, a, 0])
    b.box(p(-.27, 1), [.45, .14, .97], dark, [0, a, 0])
    b.box(p(.27, .53), [.44, .13, .62], dark, [0, a, 0])
    b.box(p(.56, .9), [.47, .74, .26], paint, [0, a, 0])
    b.box(p(.51, 1.27), [.74, .1, .18], dark, [0, a, 0])
    b.box(p(-.83, .67), [.22, .16, .03], '#e4e1d4', [0, a, 0])
    b.box(p(-.82, .91), [.28, .113, .04], '#be231d', [0, a, 0])
    for (const d of [-1, 1]) b.orb(p(.46, 1.44, d * .31), [.077, .047, .07], dark)
  }
}

// Long shopfront faces the queue on Nguyễn Văn Lộc. The short return faces Trần Phú.
export function storefront(b: Batch, night: boolean) {
  const sign = fascia()
  b.box([-13, 4.98, -25], [10, 3.1, 16], yellow)
  b.box([-13, 1.84, -32.85], [10, 3.64, .3], '#f4dfad', undefined, true)
  b.box([-17.87, 1.84, -25], [.26, 3.64, 16], '#ecdfba')
  b.box([-13, .18, -25], [10, .09, 16], '#e4d9bf')
  const pane = texture(4, 4, c => { c.fillStyle = '#bce4f7'; c.fillRect(0, 0, 4, 4) })
  for (const side of [false, true]) {
    const angle = side ? Math.PI / 2 : 0, w = side ? 16 : 10
    const p = (u: number, y: number, v: number): [number, number, number] => side ? [-8 + v, y, -25 - u] : [-13 + u, y, -17 + v]
    const beam = (u: number, y: number, v: number, width: number, height: number, depth: number, color: string, lit = false) =>
      b.box(p(u, y, v), [width, height, depth], color, [0, angle, 0], lit)
    beam(0, 4.93, .23, w + .55, 3.08, .51, yellow)
    for (const y of [3.45, 4.31, 6.41]) beam(0, y, .51, w + .83, .07, .08, '#ffdb50', true)
    for (const u of side ? [-4, 4] : [0]) b.plane(p(u, 5.36, .503), side ? 7.88 : 9.9, 1.97, sign, [0, angle, 0])
    for (let u = -w / 2; u <= w / 2; u += 2) {
      // Keep the mullion clear of the gateway and laptop at x = -12.
      if (side || u !== 1) beam(u, 1.88, -.09, .075, 3.25, .13, '#454544')
      if (u === w / 2) break
      beam(u + 1, 3.34, -.82, 1.7, .075, .32, '#ffffef', true)
      beam(u + 1, 3.34, -2.8, 1.7, .075, .32, '#fffee0', true)
      b.plane(p(u + 1, 1.84, -.08), 1.99, 3.22, pane, [0, angle, 0], .105)
      if (side && (u === -2 || u === 0)) beam(u === 0 ? .1 : -.1, 1.35, .01, .04, .78, .06, '#dedede')
    }
    if (night) {
      for (const u of [-3, 2]) {
        b.pool(p(u, .21, 1.72), 7, 7, '#e89b3a')
        b.pool(p(u, .044, 5), side ? 7 : 3, side ? 3 : 8, '#84511a')
      }
    }
  }
  // Illuminated displays and phone boxes are visible through both glass walls.
  for (let i = 0; i < 6; i++) {
    const z = -19.4 - i * 2.31
    b.box([-16.85, 1.77, z], [.19, 2.94, 2.19], '#fff3d7', undefined, true)
    for (let j = 0; j < 4; j++) {
      b.box([-16.64, .81 + j * .55, z], [.52, .07, 2.14], dark)
      for (let k = -2; k <= 2; k++) b.box([-16.54, 1.03 + j * .55, z + k * .36], [.14, .33, .24], ['#414253', '#cabeaa', '#7ab7eb', '#fe9f45'][(k + j + 2) % 4])
    }
    b.box([-9.15, .6, z], [.72, .85, 1.87], '#faf9ec', undefined, true)
    b.box([-9.15, 1.06, z], [.74, .12, 1.89], '#ecb72f')
    for (let k = -2; k <= 2; k++) b.box([-9.15, 1.19, z + k * .33], [.06, .19, .13], dark, [0, 0, .37])
  }
  // Weathered upper floors with a blank billboard frame and exterior AC units.
  b.box([-13, 11.52, -25], [9.88, 10, 15.8], '#d3c9b7')
  for (let i = 0; i < 3; i++) {
    const y = 7.92 + i * 3.32
    b.box([-13, y + 1.37, -25], [10.25, .18, 16.22], '#a9a190')
    for (let k = 0; k < 4; k++) {
      b.box([-16.6 + k * 2.45, y, -17.07], [1.73, 1.92, .15], '#48575a')
      b.box([-16.6 + k * 2.45, y, -16.96], [.077, 1.95, .12], '#e0d8bf')
    }
    for (let j = 0; j < 3; j++) {
      b.box([-8, y, -18.8 - j * 2.68], [.18, 1.55, 1.87], '#5c6869')
      b.box([-7.82, y - .96, -18.5 - j * 2.68], [.46, .64, .94], '#ddd7c9')
      b.cyl([-7.56, y - .96, -18.36 - j * 2.68], .235, .1, '#707575', [0, 0, Math.PI / 2])
    }
  }
  b.box([-7.82, 11.93, -28.7], [.69, 7.63, 7.4], '#868687')
  b.label([-7.45, 15.21, -28.7], 7.25, .97, 'QUẢNG CÁO • HÀ ĐÔNG', '#eec63a', '#252423', Math.PI / 2)
  b.label([-13, 11.64, -16.71], 9.76, 6.94, 'ĐIỆN THOẠI  •  PHỤ KIỆN', '#488b72', '#ffffea')
  tree(b, -5.97, -16.56, 6.5)
  tree(b, -5.97, -29.91, 7.3)
  b.cyl([-6.79, 1.36, -15.37], .033, 2.4, '#e0dccb')
  const umbrella = new T.Mesh(new T.ConeGeometry(1.18, .56, 12), new T.MeshStandardMaterial({ color: yellow, side: T.DoubleSide, emissive: '#f99d03', emissiveIntensity: night ? .53 : .05 }))
  umbrella.position.set(-6.79, 2.58, -15.37); b.root.add(umbrella)
  b.cyl([-6.79, 2.28, -15.37], 1.17, .13, yellow, undefined, night)
  b.box([-6.8, .61, -15.44], [.72, .84, .62], '#525253')
  b.label([-6.42, .62, -15.44], .56, .44, 'BẢO VỆ', '#272522', '#ffda26', Math.PI / 2)
  parking(b)
}
