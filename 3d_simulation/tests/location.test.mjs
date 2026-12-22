import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import * as T from 'three'
import { views } from '../src/scene/views.ts'
import { locations, piers } from '../src/sim/scenarios.ts'
import { fleet } from '../src/scene/Vehicles.ts'
import { dispose } from '../src/scene/shapes.ts'

test('street presets have distinct local reference photos and valid camera poses', () => {
  const photos = new Set()
  for (const view of views.filter(v => v.photo)) {
    const [eye, target] = view.pose
    assert.ok(eye[1] > 1 && new T.Vector3(...eye).distanceTo(new T.Vector3(...target)) > 5)
    assert.ok(existsSync(new URL(view.photo)))
    photos.add(view.photo)
  }
  assert.equal(photos.size, 6)
})

test('NODE-01 fits all field-photo views and the central crossing stays clear of piers', () => {
  const [x, z] = locations[0]
  assert.ok(x < -5 && x > -6 && z < -15 && z > -16.72)
  assert.ok(piers.every(x => Math.abs(x) >= 10))
  for (const id of [1, 2, 3]) {
    const [eye, target] = views[id].pose
    const camera = new T.PerspectiveCamera(id === 2 ? 48 : 55, 1.8, .029, 350)
    camera.position.set(...eye)
    camera.lookAt(...target)
    camera.updateMatrixWorld()
    for (const y of [.165, .665]) {
      const p = new T.Vector3(x, y, z).project(camera)
      assert.ok(Math.abs(p.x) < .5 && Math.abs(p.y) < .8 && Math.abs(p.z) < 1)
    }
  }
})

test('instanced scooters, cars, buses and minibuses stand on the asphalt and fit their lanes', () => {
  for (const [kind, length, width] of [[0,1.85,.79],[1,4.15,2.09],[2,9,2.43],[3,5.32,2.09]]) {
    const mesh = fleet(kind, 0)
    mesh.geometry.computeBoundingBox()
    const box = mesh.geometry.boundingBox
    assert.ok(Math.abs(box.min.y) < .01)
    const size = box.getSize(new T.Vector3())
    assert.ok(size.z <= width && Math.abs(size.x - length) < .21)
    assert.ok(mesh.geometry.attributes.normal.array.every(Number.isFinite))
    dispose(mesh)
  }
})
