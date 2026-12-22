import type { Batch } from './shapes.ts'

export function palm(b: Batch, x: number, z: number, h: number, size: number) {
  const y = h + (Math.abs(z) < 2 ? .44 : .16)
  b.cyl([x, y - h / 2, z], size * .046, h, '#918575')
  for (let i = 0; i < 11; i++) {
    const a = i * 2.4 + x, t = .58 + i % 4 * .39, r = size * Math.sin(t) * .48
    b.add('palm', [x + Math.sin(a) * r, y + Math.cos(t) * size * .48, z + Math.cos(a) * r], [size * .46, size, 1],
      ['#538635', '#719343', '#436d2a'][i % 3], [Math.atan2(Math.sin(t) * Math.cos(a), Math.cos(t)), 0, -Math.asin(Math.sin(t) * Math.sin(a))])
  }
}
export function tree(b: Batch, x: number, z: number, h: number) {
  const bark = '#63533f'
  b.cyl([x, h * .31, z], .028 * h, h * .62, bark, [0, 0, .04])
  b.box([x, .171, z], [1, .02, 1], '#484234')
  for (let i = -4; i <= 4; i++) b.box([x + i * .11, .185, z], [.04, .02, .98], '#707168')
  for (let i = 0; i < 13; i++) {
    const a = i * 2.4 + x, r = h * (i < 9 ? .23 : .11), dx = Math.cos(a), dz = Math.sin(a)
    const y = h * (.7 + i * .022)
    if (i < 6) b.cyl([x + dx * r * .5, h * .57, z + dz * r * .5], .013 * h, .37 * h, bark, [dz * .72, 0, -dx * .72])
    const u = x + r * dx, v = z + r * dz, size = h * (.21 + .04 * Math.sin(a * 7))
    const green = ['#3e642f', '#557a36', '#6b8b42', '#739e4c'][Math.floor(i / 4)]
    b.orb([u, y, v], [size * .75, size * .67, size * .74], green)
    for (let j = 0; j < 3; j++) b.add('leaves', [u, y, v], [size * 2.35, size * 2, 1], green, [j === 2 ? 1.37 : .2, a + j * 1.57, .3])
  }
}
