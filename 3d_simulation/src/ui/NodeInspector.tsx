import { useEffect, useRef, useState } from 'react'
import { ArrowRight, PanelRightClose, PanelRightOpen, Radio, MapPin, Fan, Zap, Volume2, Gauge, Box, LockKeyhole, LockKeyholeOpen, Thermometer, Droplets, ChevronDown, ScanLine } from 'lucide-react'
import { drawTft } from '../scene/DustColumnNode'
import { sim, selected, patch, refresh } from '../store/useSimStore'
import { isInspection, idText, modes, type Mode, type Status } from '../sim/scenarios.ts'
import { decode, hex } from '../sim/packetCodec.ts'
import { airtime } from '../sim/loraModel.ts'
import { fmt, Slider, Toggle, useLive, useText } from './common'

function TftPreview() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useLive()
  useEffect(() => {
    const ctx = canvas.current?.getContext('2d')
    if (ctx) drawTft(ctx, selected(), sim.time)
  })
  return <canvas ref={canvas} className="tft" aria-label="TFT ST7735" width={480} height={384} />
}

function RadioInfo() {
  const c = sim.cfg, n = selected(), r = sim.radio, frame = r.frames.get(n.id), t = useText()
  const duty = Math.min(100, 100 * r.busy / Math.max(.1, sim.t - r.since)), collision = r.collisions * 100 / (r.sent || 1)
  return <>
    <div className="metrics">{[
      ['RSSI', fmt(n.rssi) + ' dBm'], ['SNR', fmt(n.snr) + ' dB'], ['Path loss', fmt(n.loss) + ' dB'], ['ToA', fmt(1000 * airtime(c)) + ' ms'], ['PDR', fmt(100 * n.ok / (n.seq || 1)) + '%'], ['NLOS', n.nlos || 'LOS']
    ].map(([l, v]) => <div key={l}><small>{l}</small><b>{v}</b></div>)}</div>
    <section><h3>Pure ALOHA</h3>
      <div className="row">{t('Kênh bận', 'Channel busy')}<b>{fmt(duty)}%</b></div><meter min="0" max="100" value={duty} />
      <div className="row">{t('Va chạm', 'Collisions')}<b className="amber">{fmt(collision)}%</b></div><meter className="loss" min="0" max="100" value={collision} />
      <p className="linkLegend"><span className="cyan">● ↑ Uplink</span> <span className="mint">● ↓ Class C</span> <span className="red">● Drop</span></p>
      <p>↓ target_pwm {fmt(n.command, 0)}% · {n.mode}</p></section>
    <section><div className="row">SX1278<select value={c.bytes} onChange={e => patch({ bytes: +e.target.value })}><option value={24}>24 B</option><option value={30}>30 B</option></select></div>
      {frame && frame.length === c.bytes ? <><p>TX · {n.result} · CRC16</p><pre>{hex(frame)}</pre><pre>{JSON.stringify(decode(frame), null, 2)}</pre></> : <p>{t('Đang chờ khung tiếp theo', 'Awaiting next frame')}</p>}</section>
  </>
}
function AIInfo() {
  const n = selected(), f = sim.forecasts[n.id - 1], t = useText()
  const max = Math.max(1, ...f.curve.flatMap(p => [p.gru, p.xgb]))
  return <section>
    <h3>{t('Dự báo PM2.5', 'PM2.5 forecast')} · µg/m³</h3>
    <div className="row">+10m / 30m / 1h <b>{[0, 2, 5].map(i => fmt(f.curve[i].gru, 0)).join(' / ')}</b></div>
    <svg viewBox="0 0 240 78" width="100%">{(['gru', 'xgb'] as const).map((key, i) => <polyline key={key} fill="none" stroke={i ? '#ffc06e' : '#4de0ff'} strokeWidth="2" points={f.curve.map((v, j) => j * 8.5 + ',' + (75 - v[key] * 68 / max)).join(' ')} />)}</svg>
    <small>+10m → +1h → +24h</small>
    <p>RMSE +30m · {t('Mô hình thay thế', 'Surrogates')}</p>
    <div className="row"><span className="cyan">GRU / LSTM {fmt(f.rmse[0], 2)}</span><span className="amber">XGBoost {fmt(f.rmse[1], 2)}</span></div>
    <div className="row">{t('Tối ưu Cloud', 'Cloud optimum')} <b>{n.cloud}% PWM</b></div>
    <h3 className="mt-4">CART · ESP32-S3</h3>
    <p>ΔPM {fmt(n.trend, 1)} µg/m³/min</p>
    {['PM > 75 ∧ ΔPM > 4', 'PM > 75', 'PM > 45', 'PM > 25', 'PM ≤ 25'].map((v, i) => <div key={v} className={'branch ' + (n.branch === i ? 'active' : '')}>{v}<b>{[82, 74, 58, 38, 12][i]}%</b></div>)}
    <div className="row">{t('PWM mục tiêu', 'Target PWM')} <b>{fmt(n.target)}%</b></div>
    <p>{t('Mô phỏng cửa sổ 24 giờ, bước 10 phút.', '24 hour simulated window, 10 min steps.')}</p>
  </section>
}
export function NodeInspector({ hidden, close }: { hidden: boolean, close: () => void }) {
  const c = useLive(), n = selected(), t = useText(), [tab, setTab] = useState(0)
  if (hidden) return <button className="glass right reopen" aria-label="Node" onClick={close}><PanelRightOpen size={18} /></button>
  const status: Status[] = ['online', 'fault', 'jam', 'drift']
  return <aside className="glass right">
    <h2><Radio /><select value={n.id} aria-label="Node" onChange={e => patch({ selected: +e.target.value })}>{sim.nodes.map(n => <option key={n.id} value={n.id}>{idText(n.id)}</option>)}</select>
      <span className={'badge ' + (n.status === 'online' ? '' : 'error')}>{n.status === 'online' ? 'Online' : n.status}</span>
      <button aria-label={t('Thu gọn', 'Collapse')} onClick={close}><PanelRightClose /></button></h2>
    <small className="location"><MapPin size={13} />{['Thế Giới Di Động · 20 Trần Phú', 'Phố Ao Sen', 'ĐH Kiến trúc · Đại An', 'Trần Phú • ' + t('Cuối gió', 'Downstream'), 'Trần Phú • ' + t('Đầu gió', 'Upstream'), t('Dưới cầu Metro', 'Metro median')][n.id - 1] ?? ('x ' + fmt(n.x) + ' · z ' + fmt(n.z))}</small>
    <div className="tabs">{[t('Thông số', 'Telemetry'), 'LoRa', t('Mô hình AI', 'AI model')].map((v, i) => <button key={v} onClick={() => setTab(i)} className={tab === i ? 'current' : ''}>{v}</button>)}</div>
    {n.fallback && <p className="warning">{t('Mất liên kết • Dự phòng CART + PI', 'Link lost • CART + PI fallback')}</p>}
    {tab === 1 ? <RadioInfo /> : tab === 2 ? <AIInfo /> : <>
      <section className="airRead">
        <div className="flex items-center justify-between">
          <div><small>PM2.5 {t('vào', 'in')}</small><strong className="amber">{fmt(n.pm)}</strong></div><ArrowRight className="muted" size={20} />
          <div><small>PM2.5 {t('ra', 'out')}</small><strong className="mint">{fmt(n.out)}</strong></div><em>µg/m³</em>
        </div>
        <div className="row">{t('Hiệu suất lọc', 'Efficiency')} η <b className="mint">{fmt(n.eta)}%</b></div>
        <meter min="0" max="100" value={n.eta} />
      </section>
      <div className="metrics">{([
        [Fan, t('Tốc độ quạt', 'Fan speed'), fmt(n.rpm, 0), 'rpm'], [Gauge, 'PWM', fmt(n.pwm, 0), '%'],
        [Zap, t('Công suất', 'Power'), fmt(n.power), 'W'], [Volume2, t('Độ ồn', 'Noise'), fmt(n.noise), 'dBA'],
        [Thermometer, t('Nhiệt độ', 'Temperature'), fmt(n.temp), '°C'], [Droplets, t('Độ ẩm', 'Humidity'), fmt(n.rh, 0), '%']
      ] as const).map(([Icon, label, v, u]) => <div key={label}><small><Icon size={14} />{label}</small><b>{v}</b> <em>{u}</em></div>)}</div>
      <section>
        <label className="row">{t('Chế độ nút', 'Node mode')}<select value={n.mode} onChange={e => { n.mode = e.target.value as Mode; refresh() }}>{modes.map(m => <option key={m}>{m}</option>)}</select></label>
        {n.mode === 'Fixed' && <Slider label="PWM" value={n.fixed} min={0} max={100} unit="%" change={v => { n.fixed = v; refresh() }} />}
        <label className="row">{t('Trạng thái', 'Status')}<select value={n.status} onChange={e => { n.status = e.target.value as Status; refresh() }}>{status.map((s, i) => <option key={s} value={s}>{['Online', t('Lỗi quạt', 'Fault'), t('Nhiễu LoRa', 'LoRa jammed'), t('Trôi cảm biến', 'Sensor drift')][i]}</option>)}</select></label>
        <div className="nodeViews">
          <button className={c.cam === 7 ? 'active' : ''} onClick={() => patch({ cam: 7, placing: false })}><Box size={16} />{t('Cận cảnh', 'Close-up')}</button>
          <button className={c.cam === 5 ? 'active' : ''} onClick={() => patch({ cam: 5, placing: false })}><ScanLine size={16} />{t('X-quang', 'X-Ray')}</button>
        </div>
        {isInspection(c.cam) && <button className="action" onClick={() => patch({ cam: 0 })}>{t('Về toàn cảnh', 'Overview')}</button>}
      </section>
      <details open={isInspection(c.cam)}><summary><Box />{t('Phần cứng', 'Hardware')}<ChevronDown /></summary>
        {isInspection(c.cam) && <TftPreview />}
        <div className="row">MQ-7 • CO<b>{fmt(n.co, 2)} ppm</b></div>
        <p>ESP32-S3 · TFT ST7735 · {c.dht11 ? 'DHT11' : 'SHT31'}<br />2 × PMS5003 · Ra-02 (SX1278)<br />DS1307 · LM2596 · BLDC 24 V</p>
        <Toggle on={c.zoom} change={() => patch({ zoom: !c.zoom })}>Zoom 1.5×</Toggle>
        <Toggle on={c.dht11} change={() => patch({ dht11: !c.dht11 })}>DHT11 {t('(nguyên mẫu)', '(prototype)')}</Toggle>
        {n.id !== 1 && <button className="row" onClick={() => { n.locked = !n.locked; refresh() }}>{n.locked ? <LockKeyhole size={14} /> : <LockKeyholeOpen size={14} />}{n.locked ? t('Đã khóa', 'Locked') : t('Kéo nhãn để di chuyển', 'Drag label to move')}</button>}
      </details>
    </>}
  </aside>
}
