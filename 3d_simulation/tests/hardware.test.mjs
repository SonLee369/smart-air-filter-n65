import test from 'node:test'
import assert from 'node:assert/strict'
import * as T from 'three'
import { buildColumn, drawTft } from '../src/scene/DustColumnNode.ts'
import { dispose } from '../src/scene/shapes.ts'
import { newNode, defaults } from '../src/sim/scenarios.ts'

test('real-scale column has open intake, folded filter, canopy and board below the blower', () => {
  const original = globalThis.document
  globalThis.document = { createElement: () => ({ getContext: () => ({
    fillRect() {}, fillText() {}, createRadialGradient: () => ({ addColorStop() {} })
  }) }) }
  try {
    for (const [cut, detail] of [[false, false], [false, true], [true, true]]) {
      const { root, screen, fan } = buildColumn(cut, detail, defaults.dht11, new T.Texture())
      root.updateMatrixWorld(true)
      const shell = root.getObjectByName('PVC Ø200')
      const bounds = new T.Box3().setFromObject(shell)
      assert.ok(Math.abs(bounds.max.x - .1) < .001)
      assert.ok(Math.abs(new T.Box3().setFromObject(root).max.y - .5) < .001)
      const ray = new T.Raycaster(new T.Vector3(0, .16, .4), new T.Vector3(0, 0, -1))
      assert.equal(ray.intersectObject(shell).length, 0)
      const hit = ray.intersectObject(root)[0].point
      assert.ok(hit.z > .072 && hit.z < .082)
      ray.ray.origin.y = .38
      assert.equal(ray.intersectObject(shell)[0].point.z > 0, !cut)
      if (detail) {
        assert.equal(screen.image.width / screen.image.height, 160 / 128)
        assert.equal(root.getObjectByName('TFT ST7735').material.map, screen)
        assert.ok(fan.getWorldPosition(new T.Vector3()).y > .3)
      } else assert.equal(screen, undefined)
      assert.equal(!!root.getObjectByName('Smart air filter node v2'), cut)
      if (cut) assert.ok(new T.Box3().setFromObject(root.getObjectByName('Smart air filter node v2')).max.y < .1)
      dispose(root)
    }
  } finally {
    if (original) globalThis.document = original
    else delete globalThis.document
  }
})

test('ST7735 follows live readings, firmware band boundaries, speed and fault state', () => {
  const n = newNode(1, 0, 0)
  const render = () => {
    const labels = []
    drawTft({ fillText(text) { labels.push(text) }, fillRect() {} }, n, 18 * 3600 + 60)
    return labels
  }
  n.pm = 80
  n.out = 24
  const lines = render()
  for (const text of ['18:01:00', '80', '24', 'XAU', 'TOT', '60% 2160 rpm']) assert.ok(lines.includes(text))
  n.status = 'fault'
  n.rpm = n.pwm = 0
  assert.ok(render().includes('QUAT TAT'))
  assert.ok(render().includes('KET QUAT'))
  n.status = 'jam'
  assert.ok(render().includes('MAT KET NOI LoRa'))
})
