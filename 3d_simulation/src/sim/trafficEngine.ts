import { clamp, rush, type Settings } from './scenarios.ts'

export interface Vehicle {
  x: number; z: number; s: number; lane: number; v: number; accel: number; kind: number; index: number; length: number; yaw: number
  active: boolean; distance: number; turning: boolean; van: boolean
}

// 0 red, 1 amber, 2 green. Both axes have a clearance interval before the next green.
const cycle = 64
function phases(start: number, amber: number, stop: number) {
  const color = (time: number) => {
    const t = time % cycle
    return t < start || t >= stop ? 0 : t < amber ? 2 : 1
  }
  const remaining = (time: number) => {
    const t = time % cycle
    return Math.ceil((t < start ? start : t < amber ? amber : t < stop ? stop : cycle + start) - t)
  }
  return { color, remaining }
}
export const mainLights = phases(23, 60, 63), sideLights = phases(1, 17, 20)
export const signal = mainLights.color, sideSignal = sideLights.color
export const mainStop = 9.45, sideStop = 16.72
// Enter the turn inside the crossing so the entire scooter clears the corner curb.
const turnStart = -5.62, turnRadius = 1.23, turnLength = turnRadius * Math.PI / 2

// Each lane is ordered from the entrance to the exit, in metres along the travel axis.
class Lane {
  queue: Vehicle[] = []
  pool: Vehicle[] = []
  turns: Vehicle[] = []
  capacity: number
  limit: number
  offset: number
  side: boolean
  departures = 0
  constructor(id: number, vehicles: Vehicle[]) {
    this.side = id >= 10
    const strip = this.side ? (id - 10) % 2 : id % 5
    const s = (this.side ? id < 12 : id < 5) ? 1 : -1
    // Right-hand traffic. Looking down +X, the curb is at +Z. Down +Z it is at -X.
    this.offset = s * (this.side ? [-2.12, -3.49] : [11.18, 10.12, 9.08, 7.18, 4.13])[strip]
    this.limit = this.side ? 58 + (id % 4) * 2 : 96
    this.capacity = this.side ? (strip ? 13 : 9) : strip === 3 ? 9 : 16
    for (let j = 0; j < this.capacity; j++) {
      const kind = this.side ? +(strip === 0 && (j + id) % 3 === 0)
        : strip === 3 ? (j % 5 === 0 ? 2 : 1) : +(strip === 4 && j % 4 !== 1)
      const van = kind === 1 && (this.side ? j % 4 === 0 : j % 7 === 3)
      const car: Vehicle = {
        x: -100, z: 0, s, v: 0, accel: 0, lane: id, kind, index: vehicles.length,
        yaw: 0, van, length: van ? 5.32 : [1.85, 4.15, 9][kind], active: false, distance: 0, turning: false
      }
      this.pool.push(car); vehicles.push(car)
    }
  }
  place(car: Vehicle) {
    const pos = car.s * car.distance
    const drift = car.kind ? 0 : .1 * Math.sin(car.index * 5.3 + pos * .12)
    car.x = this.side ? this.offset + drift : pos
    car.z = this.side ? pos : this.offset + drift
    car.yaw = this.side ? -car.s * Math.PI / 2 : car.s > 0 ? 0 : Math.PI
  }
  retire(car: Vehicle) {
    car.active = car.turning = false
    car.x = -100; car.z = car.v = car.accel = 0
    this.pool.push(car)
  }
  step(dt: number, volume: number, green: boolean) {
    const target = Math.min(this.capacity, Math.round(this.capacity * volume * .77))
    const q = this.queue
    while (q.length + this.turns.length > target) this.retire(q.shift() ?? this.turns.pop()!)
    // Feed new arrivals at the road boundary only when there is room.
    if (q.length + this.turns.length < target) {
      const next = this.pool[0], first = q[0]
      if (!first || first.distance + this.limit > (first.length + next.length) / 2 + 2.4 + (next.index * 13 % 7) * .55) {
        const car = this.pool.shift()!
        car.distance = -this.limit; car.v = this.side ? 5 : 6; car.active = true
        q.unshift(car)
      }
    }

    for (let i = this.turns.length - 1; i >= 0; i--) {
      const car = this.turns[i]
      car.accel = clamp(((car.distance < turnStart + turnLength ? 2.2 : 5.8) - car.v) / dt, -3, 2)
      car.v += car.accel * dt; car.distance += car.v * dt
      const travel = car.distance - turnStart, angle = Math.min(travel, turnLength) / turnRadius
      car.x = car.s * (turnStart + turnRadius * Math.sin(angle))
      car.z = this.offset + car.s * (turnRadius * (1 - Math.cos(angle)) + Math.max(0, travel - turnLength))
      car.yaw = (car.s > 0 ? 0 : Math.PI) - angle
      if (Math.abs(car.z) > this.limit) { this.turns.splice(i, 1); this.retire(car) }
    }

    let approaching = 0
    for (let i = q.length - 1; i >= 0; i--) {
      const car = q[i], ahead = q[i + 1]
      let gap = ahead ? ahead.distance - car.distance - (ahead.length + car.length) / 2 - (car.kind ? .85 : .44) - car.index % 4 * .06 : Infinity
      const line = -(this.side ? sideStop : mainStop) - car.distance - car.length / 2
      if (line >= -.001 && !green) gap = Math.min(gap, line)
      gap = Math.max(0, gap)
      const cruise = (this.side ? 6.65 - car.kind * .5 : 10 - car.kind) + (car.index % 7 - 3) * .22
      const nearCurb = !this.side && car.lane % 5 === 0 && car.distance < turnStart
      if (nearCurb) approaching++
      const willTurn = nearCurb && (this.departures + approaching) % 3 === 0
      const approach = willTurn ? Math.sqrt(2.2 ** 2 + 6 * (turnStart - car.distance)) : cruise
      const desired = Math.min(approach, cruise, Math.sqrt(6 * gap), gap / .93)
      const v = clamp(car.v + clamp(desired - car.v, -dt * 5, dt * (2.65 - car.kind * .47)), 0, gap / dt)
      car.accel = (v - car.v) / dt; car.v = v
      car.distance += v * dt
      this.place(car)
      // Divert actual curb-lane riders on both approaches, preserving their exhaust trail.
      if (nearCurb && car.distance >= turnStart) {
        this.departures++
        approaching--
      }
      if (willTurn && car.distance >= turnStart) {
        car.turning = true
        q.splice(i, 1); this.turns.push(car)
      } else if (car.distance > this.limit) {
        q.splice(i, 1); this.retire(car)
      }
    }
  }
}

export class Traffic {
  vehicles: Vehicle[] = []
  lanes = Array.from({ length: 14 }, (_, id) => new Lane(id, this.vehicles))
  volume = 0
  step(dt: number, time: number, c: Settings) {
    this.volume = rush(time / 3600) * c.density / 100
    const main = signal(time) === 2, side = sideSignal(time) === 2
    // Hold new traffic if a slow vehicle is still clearing the crossing.
    const blocked = (main || side) && this.lanes.some(lane => lane.side !== side && (
      lane.turns.some(car => Math.abs(car.z) < 14) ||
      lane.queue.some(car => car.distance + car.length / 2 > -(lane.side ? sideStop : mainStop) + .001 &&
        car.distance - car.length / 2 < (lane.side ? 12 : 5))
    ))
    for (const lane of this.lanes) lane.step(dt, this.volume, !blocked && (lane.side ? side : main))
  }
}
