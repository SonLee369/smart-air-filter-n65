import * as T from 'three'
import { Batch, texture } from './shapes'
import { mainStop, sideStop } from '../sim/trafficEngine.ts'
import { metro } from './Metro'

function surface(b: Batch, night: boolean) {
  const asphalt = texture(512, 512, c => {
    let seed = 48
    const img = c.createImageData(512, 512)
    for (let i = 0; i < 512 * 512; i++) {
      seed = (16807 * seed) % 2147483647
      const v = 99 + seed % 35 + 4 * Math.sin((i % 512) * .09817) + 2 * Math.cos((i >> 9) * .2454)
      img.data[4 * i] = img.data[4 * i + 1] = v
      img.data[4 * i + 2] = v + 1
      img.data[4 * i + 3] = 255
    }
    c.putImageData(img, 0, 0)
    c.fillStyle = '#24201b35'
    for (let i = 0; i < 120; i++) {
      c.beginPath(); c.ellipse(i * 211 % 512, i * i * 7 % 512, 1 + i % 6, 1 + i % 4, i, 0, Math.PI * 2); c.fill()
    }
  })
  asphalt.wrapS = asphalt.wrapT = T.RepeatWrapping; asphalt.repeat.set(27, 27)
  const street = new T.Mesh(new T.PlaneGeometry(250, 250), new T.MeshStandardMaterial({ color: night ? '#a5acba' : '#eeeeea', map: asphalt, roughness: night ? .32 : .82, metalness: .08 }))
  street.rotation.x = -Math.PI / 2; street.receiveShadow = true; b.root.add(street)
  const pavers = texture(512, 512, c => {
    c.fillStyle = '#67635e'; c.fillRect(0, 0, 512, 512)
    for (let j = 0; j < 8; j++) for (let i = 0; i < 8; i++) {
      c.fillStyle = ['#b1aba3', '#aba9a4', '#a4a29e', '#bcb7af', '#b5b3ad'][(j * j + 3 * i + j * i * i) % 5]
      c.fillRect(i * 64 + 1, j * 64 + 1, 62, 62)
    }
  })
  pavers.wrapS = pavers.wrapT = T.RepeatWrapping; pavers.repeat.set(25, 21)
  const paving = new T.MeshStandardMaterial({ map: pavers, roughness: .86 })
  const tracks = texture(4, 512, c => {
    const gradient = c.createLinearGradient(0, 0, 0, 512)
    for (const z of [0, 3.44, 4.86, 6.47, 7.89, 10.1, 12]) {
      const t = z / 12
      if (t > 0) gradient.addColorStop(t - .041, '#00000000')
      gradient.addColorStop(t, '#1c191625')
      if (t < 1) gradient.addColorStop(t + .041, '#00000000')
    }
    c.fillStyle = gradient; c.fillRect(0, 0, 4, 512)
  })
  for (const s of [-1, 1]) for (const d of [-1, 1]) {
    const pad = new T.Mesh(new T.BoxGeometry(100, .16, 84), paving)
    pad.position.set(d * 55, .08, s * 54); pad.receiveShadow = true; b.root.add(pad)
    for (let i = 5; i < 96; i += 1.2) {
      b.box([d * (i + .59), .085, s * 12.08], [1.17, .19, .22], '#b4afa5')
      b.box([d * 5.06, .085, s * (i + 7.59)], [.2, .19, 1.17], '#b4afa5')
    }
    for (let i = 9; i < 96; i += 12) {
      b.box([d * i, .012, s * 11.69], [.83, .02, .47], '#45433c')
      for (let j = -5; j <= 5; j++) b.box([d * i + .071 * j, .026, s * 11.69], [.028, .009, .42], '#7f7a74')
    }
    b.plane([d * 52, .008, s * 6], 84, 12, tracks, [-Math.PI / 2, 0, s === 1 ? 0 : Math.PI], .8)
  }
}
export function road(b: Batch, night: boolean) {
  surface(b, night)
  metro(b)
  const line = '#d2cfc3'
  for (const s of [-1, 1]) {
    for (const side of [-1, 1]) {
      for (let i = 14; i < 96; i += 6) for (const z of [5.63, 8.58]) b.box([side * i, .018, s * z], [2.7, .02, .11], line)
      for (let i = 2.6; i < 12; i += .88) b.box([side * 7, .021, s * i], [3.2, .02, .44], line)
      for (let i = 14; i < 90; i += 20) {
        const x = side * i, z = s * 12.47
        b.cyl([x, 4.28, z], .085, 8.4, '#758399')
        b.cyl([x, 8.61, z - s * 1.3], .051, 2.8, '#9e9f9f', [-s * 1.32, 0, 0])
        b.box([x, 8.87, z - s * 2.56], [.48, .12, 1.15], '#fff7da', undefined, true)
        if (night) {
          b.pool([x, .043, z - s * 2.6], 15, 11, '#997140')
          b.pool([x, .19, z + s * 1.8], 9, 7, '#7e5737')
          b.add('halo', [x, 8.8, z - s * 2.56], [2.6, 2.6, 1], '#ffc770', [0, .6, 0])
        }
      }
    }
    b.box([-s * (mainStop - .25), .025, s * 7], [.38, .025, 9.9], line)
    for (let i = -4.3; i < 5; i += .88) b.box([i, .015, s * 14.16], [.44, .018, 3.4], line)
    b.box([s * 2.48, .025, s * (sideStop - .22)], [4.82, .025, .29], line)
    for (let i = 17; i < 90; i += 5) b.box([0, .013, s * i], [.11, .02, 2.9], '#e4b856')
    const z = 12.5 * s
    for (const d of [-1, 1]) {
      const x = 6 * d
      b.cyl([x, 2.76, z], .092, 5.52, '#797c77')
      b.cyl([x, .47, z], .154, .78, '#5d625f')
      if (s !== d) {
        b.box([x, 5.46, z - s * 2.48], [.11, .12, 5], '#555959')
        b.box([x, 4.84, z - s * 4.9], [.52, 1.65, .62], '#161918')
      } else {
        b.box([s * 4.3, 5.46, z], [3.5, .12, .11], '#555959')
        b.box([s * 2.6, 4.84, z], [.62, 1.65, .52], '#161918')
        b.label([x, 2.75, z + .18], 2.2, .46, s === -1 ? 'NGUYỄN VĂN LỘC' : 'PHỐ ĐẠI AN', '#1252a4', 'white')
        if (s < 0) b.label([x, 3.27, z + .18], 2.2, .41, '↑   PHỐ AO SEN', '#1252a4', 'white')
        b.label([x + .12, 2.2, z], 2.2, .46, 'Đ. TRẦN PHÚ', '#1454a4', 'white', Math.PI / 2)
      }
    }
  }
}
