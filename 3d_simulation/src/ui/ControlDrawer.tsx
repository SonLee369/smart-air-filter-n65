import { MoonStar, Sun, CloudFog, SlidersHorizontal, PanelLeftClose, PanelLeftOpen, Wind, CarFront, Cloudy, Cpu, ChevronDown, Compass, RadioTower } from 'lucide-react'
import { sim, patch, refresh, resizeNetwork, useSim } from '../store/useSimStore'
import { modes } from '../sim/scenarios.ts'
import { Slider, useText } from './common'
export function ControlDrawer({ close, hidden }: { close: () => void, hidden: boolean }) {
  const c = useSim(s => s.cfg), t = useText()
  useSim(s => s.revision)
  if (hidden) return <button className="glass left reopen" aria-label={t('Kịch bản', 'Scenario')} onClick={close}><PanelLeftOpen size={18} /></button>
  return <aside className="glass left">
    <h2><SlidersHorizontal />{t('Kịch bản', 'Scenario')}<button onClick={close} aria-label={t('Thu gọn', 'Collapse')}><PanelLeftClose /></button></h2>
    <section>
      <div className="skies">{[MoonStar, Sun, CloudFog].map((Icon, i) => <button key={i} className={c.sky === i ? 'active' : ''} onClick={() => patch({ sky: i, ambient: [52, 38, 142][i], density: [100, 130, 110][i] })}><Icon size={19} />{[t('Ban đêm', 'Night'), t('Ban ngày', 'Day'), t('Khói mù', 'Haze')][i]}</button>)}</div>
      <Slider label={<><Cloudy />{t('PM2.5 nền', 'Ambient PM2.5')}</>} name="ambient" min={10} max={180} unit=" µg/m³" />
      <Slider label={<><CarFront />{t('Mật độ xe', 'Traffic')}</>} name="density" min={0} max={200} unit="%" />
      <Slider label={<><Wind />{t('Tốc độ gió', 'Wind speed')}</>} name="wind" min={0} max={8} step={.1} unit=" m/s" />
      <Slider label={<><Compass />{t('Hướng gió', 'Wind from')}</>} name="heading" min={0} max={360} step={5} unit="°" />
    </section>
    <section>
      <h3><Cpu />{t('Điều khiển AI', 'AI control')}</h3>
      <div className="modes">{modes.map((m, i) => <button key={m} className={c.mode === m ? 'active' : ''} onClick={() => {
        for (const n of sim.nodes) { n.mode = m; n.fixed = c.fixed }
        patch({ mode: m })
      }}>{[t('Cố định', 'Fixed'), 'PI Edge', 'Cloud AI', 'Hybrid AI'][i]}</button>)}</div>
      {c.mode === 'Fixed' && <Slider label="PWM" min={0} max={100} unit="%" value={c.fixed} change={fixed => { sim.nodes.forEach(n => n.fixed = fixed); patch({ fixed }) }} />}
      <p>{[t('Tốc độ đặt trước cho toàn mạng.', 'Constant duty cycle.'), t('Bộ PI cục bộ theo PM2.5 đầu vào.', 'Local PI on inlet PM2.5.'), t('Dự báo GRU và tối ưu đa mục tiêu.', 'GRU forecast and multi-objective control.'), t('Cây CART + PI tại nút, kết hợp dự báo Cloud.', 'Local CART + PI with cloud forecasts.')][modes.indexOf(c.mode)]}</p>
    </section>
    <details><summary>{t('Trọng số tối ưu', 'Cost weights')}<ChevronDown /></summary>
      <Slider name="w1" label="w₁ · PM2.5" min={1} max={100} />
      <Slider name="w2" label={'w₂ · ' + t('Điện năng', 'Energy')} min={0} max={100} />
      <Slider name="w3" label={'w₃ · ' + t('Độ ồn', 'Noise')} min={0} max={100} />
    </details>
    <details><summary><RadioTower /> LoRa 433 MHz <ChevronDown /></summary>
      <Slider label={t('Số nút', 'Nodes')} value={sim.nodes.length} min={6} max={40} change={resizeNetwork} />
      <Slider label="SF" name="sf" min={7} max={12} />
      <Slider label="TX" name="tx" min={2} max={20} unit=" dBm" />
      <Slider label={t('Chu kỳ gửi', 'TX period')} name="interval" min={1} max={60} unit=" s" change={interval => { sim.nodes.forEach(n => n.next = sim.t + interval * ((n.id * .618) % 1)); patch({ interval }) }} />
      <label className="row">BW<select value={c.bw} onChange={e => patch({ bw: +e.target.value })}>{[125, 250, 500].map(v => <option key={v} value={v}>{v} kHz</option>)}</select></label>
      <label className="row">Sync word<select value={c.sync} onChange={e => patch({ sync: +e.target.value })}><option value="18">0x12</option><option value="52">0x34</option></select></label>
      <button className="action" onClick={() => { sim.radio.collisions = sim.radio.sent = sim.radio.received = sim.radio.busy = 0; sim.radio.since = sim.radio.lastEnd = sim.t; sim.radio.active = []; sim.radio.history = []; sim.radio.frames.clear(); sim.nodes.forEach(n => { n.ok = n.seq = n.collisions = 0 }); refresh() }}>{t('Đặt lại thống kê', 'Reset statistics')}</button>
    </details>
  </aside>
}
