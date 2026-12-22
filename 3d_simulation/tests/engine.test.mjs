import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Engine } from '../src/sim/engine.ts'
import { newNode, defaults, rush } from '../src/sim/scenarios.ts'
import { power, motor, Air } from '../src/sim/airEngine.ts'
import { parseCSV, Replay, serialize } from '../src/sim/logs.ts'
import { Radio, rf, airtime } from '../src/sim/loraModel.ts'
import { encode, decode, crc16 } from '../src/sim/packetCodec.ts'
import { Forecast } from '../src/sim/aiControllers.ts'
import { Traffic } from '../src/sim/trafficEngine.ts'

const run = (e, t) => { for (let i = 0; i < t * 10; i++)e.step(.1) }
test('packet sizes, scaled values, little endian and corruption', () => {
  const n = newNode(3, 10, 2)
  n.seq = 0x7b03; n.temp = -8; n.eta = -16
  assert.equal(crc16(new TextEncoder().encode('123456789')), 0x29b1)
  for (const size of [24, 30]) {
    const bytes = encode(n, size, 1234567)
    assert.equal(bytes.length, size); assert.equal(bytes[2], 3)
    const obj = decode(bytes)
    assert.equal(obj.seq, n.seq); assert.equal(obj.temp_c, -8)
    assert.equal(obj.pm25_in, n.pm); assert.equal(obj.eta_pct, n.eta)
    assert.equal(obj.power_w, n.power); assert.equal(obj.time_s, 1234567)
    bytes[4] ^= 1; assert.throws(() => decode(bytes))
  }
})
test('queue at stop line then discharge, two daily peaks', () => {
  const tr = new Traffic()
  const c = { ...defaults, density: 180 }
  for (let i = 0; i < 180; i++)tr.step(.1, i * .1, c)
  const wait = tr.vehicles.filter(v => v.s === 1 && v.x > -26 && v.x <= -9 && v.v < .05)
  assert.ok(wait.length > 6)
  for (let i = 180; i < 350; i++)tr.step(.1, i * .1, c)
  assert.ok(wait[0].v > 1)
  assert.ok(rush(7.5) > rush(12) && rush(18.5) > rush(2))
})
test('motor affinity, slew rate, inertia, saturation and fault', () => {
  assert.equal(power(1800) - 1.8, (power(3600) - 1.8) / 8)
  const n = newNode(1, 0, 0); n.target = 100
  motor(n, .1); assert.equal(n.pwm, 61); assert.ok(n.rpm < 61 * 36)
  const clean = n.eta; n.dust = 1; motor(n, .1); assert.ok(n.eta < clean)
  n.status = 'fault'
  for (let i = 0; i < 200; i++)motor(n, .1)
  assert.equal(n.pwm, 0); assert.ok(n.rpm < 1)
})
test('spatial sinks, wind, elevated PM and traffic inputs', () => {
  const n = newNode(1, -10, -13), air = new Air(), traffic = new Traffic()
  const c = { ...defaults, ambient: 150, wind: 3 }
  for (let i = 0; i < 150; i++) {
    traffic.step(.1, i * .1, c); air.step(.1, c, traffic, [n])
  }
  assert.ok(air.sample(-10, -13) < air.sample(-18, -13))
  assert.ok(air.sample(-24, -10) > 120)
  assert.ok(air.windZ < 0)
  assert.ok(air.grid.every(v => Number.isFinite(v) && v >= 0))
})
test('airtime, NLOS and both overlapping ALOHA packets lost', () => {
  const a = newNode(1, 11, 1.65), b = newNode(2, 8, -12)
  rf(a, defaults, []); assert.match(a.nlos, /Metro/)
  rf(b, defaults, [{ x: -1, z: -14, kind: 2 }]); assert.match(b.nlos, /Bus/)
  assert.ok(airtime(defaults) < airtime({ ...defaults, sf: 11 }))
  const r = new Radio()
  a.next = 1; b.next = 1.02
  r.step(1.03, [a, b], defaults, []); assert.equal(r.received, 0)
  r.step(2, [a, b], defaults, []); assert.equal(r.collisions, 2)
  b.next = 2.1; r.step(3, [a, b], defaults, []); assert.equal(r.received, 1)
})
test('forecast responds to environment, optimizer weights and link fallback', () => {
  const e = new Engine(), n = e.nodes[0], f = e.forecasts[0]
  assert.equal(f.window.length, 144); assert.equal(f.curve.at(-1).min, 1440)
  const before = f.curve[2].gru
  e.cfg.wind = 7; e.cfg.density = 180
  f.predict(n, e.time, e.cfg); assert.notEqual(before, f.curve[2].gru)
  e.cfg.w2 = 0; e.cfg.w3 = 0; f.predict(n, e.time, e.cfg); assert.equal(n.cloud, 100)
  e.cfg.w1 = 1; e.cfg.w2 = 100; f.predict(n, e.time, e.cfg); assert.ok(n.cloud < 40)
  n.status = 'jam'; run(e, 3); assert.ok(n.fallback)
  n.status = 'online'; n.mode = 'Fixed'; n.fixed = 21; run(e, 8); assert.equal(n.pwm, 21); assert.ok(!n.fallback)
  n.mode = 'PI'; run(e, 4); assert.notEqual(n.target, 21)
  n.mode = 'Cloud'; n.status = 'jam'; run(e, 3); assert.ok(n.fallback)
})
test('NODE-01 CSV, server headers, midnight and roundtrip', () => {
  const samples = parseCSV(readFileSync('public/data/sample_node01_log.csv', 'utf8'))
  assert.equal(samples.length, 1440)
  const rows = parseCSV('ts;node;pm25;pm25_out;pwm;rpm\n23:59:59;1;36,5;8;33;1050\n00:00:01;1;40;4;56;2060\n00:05:21;2;8;3;0;0')
  assert.equal(rows.length, 2); assert.equal(rows[1].ts - rows[0].ts, 2)
  const e = new Engine()
  e.replay = new Replay(rows, 'test', e.t); e.step(.1)
  assert.equal(e.nodes[0].pm, 36.5); assert.equal(e.nodes[0].rpm, 1050)
  e.step(2); assert.equal(e.nodes[0].eta, 90)
  assert.equal(parseCSV(serialize(e.logs, false)).at(-1).pm25_in, 40)
  assert.deepEqual(JSON.parse(serialize(e.logs, true))[0], e.logs[0])
  assert.throws(() => parseCSV('time,x\n0,1'))
})
test('40 nodes, play/pause and deterministic trace', () => {
  const e = new Engine(), other = new Engine()
  assert.deepEqual(e.logs, other.logs)
  for (let i = 7; i <= 40; i++) {
    const n = newNode(i, i - 10, -13)
    n.next = e.t + i * .19; e.nodes.push(n); e.forecasts.push(new Forecast(e.time, e.cfg))
  }
  e.cfg.speed = 60; e.cfg.paused = true
  const before = e.t; e.advance(.1); assert.equal(e.t, before)
  e.cfg.paused = false; e.advance(.1); assert.ok(Math.abs(e.t - before - 6) < .01)
  assert.ok(e.nodes.every(n => Number.isFinite(n.out)))
  assert.ok(e.radio.collisions > 0)
})
test('daily preview integrates 24 hours within 48 seconds and bounds chart memory', () => {
  const e = new Engine(), start = e.t
  e.cfg.speed = 1800
  for (let i = 0; i < 48 * 60; i++)e.advance(1 / 60)
  assert.equal(e.t - start, 86400)
  assert.ok(e.traces.every(t => t.length <= 90))
  assert.ok(e.nodes.every(n => n.energy > 0 && n.energy < n.baseline))
})

test('sample replay aligns clock, holds missing readings and loops on a full day', () => {
  const rows = parseCSV(readFileSync('public/data/sample_node01_log.csv', 'utf8'))
  const e = new Engine(), replay = new Replay(rows, 'demo', e.t)
  e.startReplay(replay)
  assert.ok(e.time < 1)
  assert.equal(e.nodes[0].pm, rows[0].pm25_in)
  assert.equal(replay.at(replay.start + 86399), rows.at(-1))
  assert.equal(replay.at(replay.start + 86400), rows[0])
  e.step(60)
  assert.equal(e.nodes[0].pm, rows[1].pm25_in)
})
