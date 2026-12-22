import test from 'node:test'
import assert from 'node:assert/strict'
import { Traffic, sideSignal, signal, sideStop } from '../src/sim/trafficEngine.ts'
import { defaults } from '../src/sim/scenarios.ts'
import { Air } from '../src/sim/airEngine.ts'

const peak = 18 * 3600 // 32 seconds into a 64-second cycle
test('Ao Sen and Dai An queue, cross both ways and clear before Tran Phu traffic', () => {
  const traffic = new Traffic()
  const waiting = new Set(), crossed = new Set(), turns = new Set()
  for (let i = 0; i < 1920; i++) {
    const time = peak + i / 10
    traffic.step(.1, time, defaults)
    assert.ok(signal(time) !== 2 || sideSignal(time) === 0)
    let sideOccupied = false, mainOccupied = false
    for (const car of traffic.vehicles) {
      if (!car.active) continue
      if (car.turning) {
        if (Math.abs(car.z) > 16) {
          assert.ok(Math.abs(car.x) < 4.6)
          turns.add(Math.sign(car.z))
        }
      } else if (car.lane >= 10) {
        const front = car.s * car.z + car.length / 2
        if (sideSignal(time) === 0 && car.v < .05 && Math.abs(front + sideStop) < .1) waiting.add(car.lane)
        if (front > -12 && front - car.length < 12) sideOccupied = true
        if (car.s * car.z > 16 && car.v > 1) crossed.add(car.lane)
        assert.ok(Math.abs(car.x) > (car.kind ? 1.9 : 1.3) && Math.abs(car.x) < 4)
        assert.ok(Math.abs(-Math.sin(car.yaw) - car.s) < .001)
      } else if (Math.abs(car.x) < 5 + car.length / 2) mainOccupied = true
    }
    assert.ok(!(sideOccupied && mainOccupied), 'crossing conflict at ' + time)
  }
  assert.deepEqual(waiting, new Set([10, 11, 12, 13]))
  assert.deepEqual(crossed, waiting)
  assert.deepEqual(turns, new Set([-1, 1]))
})

test('side-street exhaust reaches both approaches and density controls all lanes', () => {
  const traffic = new Traffic(), air = new Air(), cfg = { ...defaults, wind: 0 }
  for (let i = 0; i < 180; i++) {
    traffic.step(.1, peak + i / 10, cfg)
    air.step(.1, cfg, traffic, [])
  }
  for (const s of [-1, 1]) {
    const side = traffic.vehicles.filter(v => v.active && v.lane >= 10 && v.s === s)
    assert.ok(side.some(v => v.kind === 0) && side.some(v => v.kind === 1))
    assert.ok(air.sample(-3.49 * s, -17 * s) > air.sample(-10 * s, -17 * s) + 5)
  }
  traffic.step(.1, peak + 18, { ...cfg, density: 0 })
  assert.ok(traffic.vehicles.every(v => !v.active))
})

test('right-hand traffic stays inside the road, including both turns by the curb', () => {
  const traffic = new Traffic()
  const turns = new Set(), bus = new Set(), vans = new Set()
  const cfg = { ...defaults, density: 200 }
  for (let i = 0; i < 1920; i++) {
    traffic.step(.1, peak + i / 10, cfg)
    for (const v of traffic.vehicles) {
      if (!v.active) continue
      if (v.turning) {
        // Check the two wheel centres and the width of the rider against the sidewalk.
        const dx = Math.cos(v.yaw), dz = -Math.sin(v.yaw)
        for (const d of [-.62, 0, .62]) {
          assert.ok(Math.abs(v.x + dx*d) < 4.72 || Math.abs(v.z + dz*d) < 11.72)
        }
        if (Math.abs(v.z) > 16) {
          assert.equal(Math.sign(dz), v.s)
          assert.equal(Math.sign(v.x), -v.s)
          turns.add(v.s)
        }
      } else if (v.lane >= 10) {
        assert.ok(v.x * v.s < 0)
        if (v.van) vans.add(v.s)
      } else {
        assert.ok(v.z * v.s > 2.15)
        if (v.kind === 2) bus.add(v.s)
      }
    }
  }
  for (const directions of [turns, bus, vans]) assert.deepEqual(directions, new Set([-1, 1]))
})
