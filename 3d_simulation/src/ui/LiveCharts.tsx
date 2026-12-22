import { useState } from 'react'
import { CartesianGrid, LineChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Pause, Play, Leaf, Activity } from 'lucide-react'
import { sim, patch } from '../store/useSimStore'
import { clock, idText } from '../sim/scenarios.ts'
import { fmt, KPIs, useText, useLive } from './common'
export function LiveCharts() {
  const c = useLive(), t = useText(), k = KPIs()
  const [hidden, hide] = useState<string[]>([])
  const fields = [
    ['pm25_in', 'PM2.5 in', '#ffb45c'], ['pm25_out', 'PM2.5 out', '#50e6ad'], ['forecast30', '+30m', '#bb98ff'],
    ['forecast60', '+1h', '#ff84af'], ['pwm', 'PWM %', '#47dafa'], ['power_w', 'W', '#f9f9ff']
  ]
  const rows = sim.traces[c.selected - 1]?.slice() ?? []
  return <footer className="glass">
    <div className="playback">
      <div className="flex gap-3 items-center"><button className="play" aria-label={c.paused ? 'Play' : 'Pause'} onClick={() => patch({ paused: !c.paused })}>{c.paused ? <Play size={18} fill="currentColor" /> : <Pause size={17} fill="currentColor" />}</button><div><small>{t('Thời gian mô phỏng', 'Simulation time')}</small><b>{clock(sim.time)}</b></div></div>
      <div className="speeds">{[1, 5, 20, 60, 1800].map(v => <button key={v} className={c.speed === v ? 'active' : ''} onClick={() => patch({ speed: v })}>{v === 1800 ? '24h' : v + '×'}</button>)}</div>
      <small>{c.speed === 1800 ? '1.800× · 24h / 48s' : t('24h để tua nhanh cả ngày', '24h for one day in 48s')}</small>
    </div>
    <div className="graph">
      <div className="legend"><b><Activity size={15} />{idText(c.selected)}</b>{fields.map(([key, label, color]) => <button key={key} style={{ opacity: hidden.includes(key) ? .4 : 1 }} onClick={() => hide(hidden.includes(key) ? hidden.filter(s => s !== key) : [...hidden, key])}><i style={{ background: color }} />{label}</button>)}</div>
      <div className="plot"><ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
        <LineChart data={rows} margin={{ top: 4, bottom: 0, left: 0, right: 16 }}>
          <CartesianGrid vertical={false} stroke="#253448" strokeDasharray="4 4" />
          <XAxis dataKey="ts" tickFormatter={clock} minTickGap={38} height={20} tick={{ fontSize: 10, fill: '#879cb5' }} tickLine={false} axisLine={false} />
          <YAxis width={34} tick={{ fontSize: 10, fill: '#879cb5' }} tickLine={false} axisLine={false} />
          <Tooltip isAnimationActive={false} labelFormatter={v => clock(Number(v))} contentStyle={{ background: '#0d1929', border: '1px solid #354761', borderRadius: 9 }} />
          {fields.map(([key, label, color]) => <Line key={key} name={label} hide={hidden.includes(key)} dataKey={key} dot={false} type="monotone" isAnimationActive={false} stroke={color} strokeWidth={2} strokeDasharray={key.startsWith('forecast') ? '5 4' : undefined} />)}
        </LineChart></ResponsiveContainer></div></div>
    <div className="energy"><h3><Leaf />{t('Điện tiết kiệm', 'Energy saved')}</h3>
      <strong>{fmt(k.percent)}%</strong><div>{fmt(k.saved, k.saved < 10 ? 2 : 1)} Wh</div>
      <small>{t('So với PWM cố định 100%', 'vs fixed 100% PWM')}</small></div>
  </footer>
}
