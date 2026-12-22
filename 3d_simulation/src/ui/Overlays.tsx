import { useEffect, useState } from 'react'
import { Camera, X, Upload, Download, RadioTower, Usb, Server, Database, Monitor, Cpu, Map as MapIcon, Navigation2 } from 'lucide-react'
import { views } from '../scene/views'
import { parseCSV, Replay, serialize } from '../sim/logs.ts'
import { sim, patch, refresh } from '../store/useSimStore'
import { clock, idText, isInspection } from '../sim/scenarios.ts'
import { useLive, useText, Slider, Toggle } from './common'
const nodePhoto = new URL('../../modules/3d_node.png', import.meta.url).href
const sectionDrawing = new URL('../../modules/2d_node.png', import.meta.url).href
const collage = new URL('../../06f33cf0-1e2b-4ed3-b157-d28cb384e714.jpeg', import.meta.url).href
const map = new URL('../../e849838f-5d5d-4c5e-bcde-52eedb014f7b.jpeg', import.meta.url).href
export function MiniMap() {
  const c = useLive(), t = useText(), [big, set] = useState(false)
  return <div className={'minimap glass ' + (big ? 'big' : '')}>
    <button title={t('Bản đồ tham chiếu', 'Reference map')} onClick={() => set(!big)}><MapIcon size={14} />Trần Phú {big && <X size={13} />}</button>
    {big ? <><img src={map} alt="Ao Sen – Trần Phú – Đại An" /><Slider label={t('Góc Bắc', 'North')} name="north" min={0} max={360} step={5} unit="°" /></> :
      <svg viewBox="-46 -25 92 50">
        <path stroke="#42546b" strokeWidth="11" d="M0 -28V28" /><path stroke="#42546b" strokeWidth="22" d="M-46 0H46" />
        <path stroke="#8495a9" strokeWidth="1.3" strokeDasharray="2 1" d="M-46 0H46" />
        <rect x="-18" y="-33" width="10" height="16" fill="#d29526" />
        {sim.traffic.vehicles.filter(v => v.active && Math.abs(v.x) < 46 && Math.abs(v.z) < 25).map(v => <circle key={v.index} cx={v.x} cy={v.z} r={v.kind === 2 ? 1.1 : .54} fill="#d5dce6" />)}
        {sim.nodes.map(n => <circle key={n.id} cx={n.x} cy={n.z} r={n.id === c.selected ? 2.8 : 1.9} stroke="#08202c" strokeWidth=".6" fill={n.status !== 'online' ? '#ff4750' : n.id === c.selected ? 'white' : '#45e5ff'} onClick={() => patch({ selected: n.id })} />)}
      </svg>}
    <span><Navigation2 size={16} fill="#ff664c" style={{ transform: 'rotate(' + c.north + 'deg)' }} /> N</span>
  </div>
}
export function PhotoOverlay({ close }: { close: () => void }) {
  const c = useLive(), t = useText(), [opacity, set] = useState(45), [url, load] = useState('')
  useEffect(() => () => { if (url) URL.revokeObjectURL(url) }, [url])
  const inspection = isInspection(c.cam), street = views[c.cam].photo
  const [x, y, w, h] = [[782, 16, 362, 270], [396, 304, 361, 270], [780, 304, 361, 270]][c.cam - 1] ?? [0, 0, 1154, 586]
  return <>
    <div className={inspection ? 'photo prototype' : street ? 'photo street' : 'photo'} style={{ opacity: opacity / 100 }}>
      {url || inspection || street ? <img src={url || street || (c.cam === 5 ? sectionDrawing : nodePhoto)} alt={t('Tư liệu đối chiếu', 'Reference')} /> : <svg width="100%" height="100%" viewBox={[x, y, w, h].join(' ')} preserveAspectRatio="xMidYMid slice"><image href={collage} width={1154} height={586} /></svg>}
    </div>
    <div className="photoControls glass"><Camera size={18} /><Slider label={inspection ? t('Ảnh đối chiếu', 'Reference') : t('Ảnh thực địa', 'Photo opacity')} value={opacity} min={0} max={100} unit="%" change={set} />
      <label className="click"><Upload size={16} /><input hidden type="file" accept="image/*" onChange={e => { const f = e.target.files?.[0]; if (f) load(URL.createObjectURL(f)) }} /></label>
      <button aria-label="Close" onClick={close}><X size={17} /></button></div>
  </>
}
function download(json: boolean) {
  const data = serialize(sim.logs, json), ext = json ? 'json' : 'csv'
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([data], { type: json ? 'application/json' : 'text/csv' })); a.download = 'AirTwin-' + sim.nodes.length + '.' + ext
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
export function PipelineModal({ close }: { close: () => void }) {
  const c = useLive(), t = useText(), [error, set] = useState('')
  const steps = [[RadioTower, 'Nodes', 'LoRa 433 MHz'], [Usb, 'Gateway', 'USB Serial'], [Server, 'MQTT', c.tls ? 'TLS · 8883' : 'TCP · 1883'], [Cpu, 'FastAPI', 'controller.py / app.py'], [Database, c.db, 'Telemetry'], [Monitor, 'Dashboard', 'Web']] as const
  async function load(file?: File) {
    try {
      const rows = parseCSV(file ? await file.text() : await (await fetch(new URL('data/sample_node01_log.csv', document.baseURI))).text())
      sim.startReplay(new Replay(rows, file?.name ?? 'sample_node01_log.csv', sim.t))
      patch({ paused: false, selected: 1 }); close()
    } catch { set(t('CSV không hợp lệ. Cần cột pm25_in hoặc pm25 cho nút 1.', 'Invalid CSV. Include pm25_in or pm25 for node 1.')) }
  }
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    window.addEventListener('keydown', key); return () => window.removeEventListener('keydown', key)
  }, [close])
  const r = sim.radio
  return <div className="shade" onClick={close}><article className="glass" onClick={e => e.stopPropagation()} role="dialog" aria-modal="true">
    <h2><Database />{t('Luồng dữ liệu mô phỏng', 'Simulated pipeline')}<button aria-label="Close" onClick={close}><X /></button></h2>
    <section>
      <div className="flow">{steps.map(([Icon, name, detail], i) => <div key={name} className={!c.paused && r.history.find(m => m.result === 'OK' && sim.t - m.t < 5) && Math.floor(sim.t * 3) % 6 === i ? 'active' : ''}><Icon size={22} />{name}<small>{detail}</small></div>)}</div>
      <div className="row"><Toggle on={c.tls} change={() => patch({ tls: !c.tls })}>MQTT TLS</Toggle>
        <select aria-label="Database" value={c.db} onChange={e => patch({ db: e.target.value })}><option>SQLite</option><option>TimescaleDB</option></select></div>
      <p>WebGL2 · {sim.performance.fps} FPS · {sim.performance.calls} draw calls · {sim.performance.triangles.toLocaleString()} △</p>
      <pre>{r.history.slice(0, 4).map(m => clock(sim.time - sim.t + m.t) + '   ' + idText(m.id) + '  #' + m.seq + '   ' + (m.result === 'OK' ? 'cotloc/' + m.id + '/telemetry  →  ' + c.db : m.result)).join('\n')}</pre>
    </section>
    <section><h3>{t('Phát lại dữ liệu NODE-01', 'Replay NODE-01')}</h3>
      <label className="drop" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (e.dataTransfer.files[0]) void load(e.dataTransfer.files[0]) }}>
        <Upload size={21} />{t('Thả tệp CSV vào đây hoặc chọn tệp', 'Drop a CSV here or browse')}
        <input type="file" hidden accept=".csv" onChange={e => { if (e.target.files?.[0]) void load(e.target.files[0]) }} />
        <small>ts, node, pm25_in, pm25_out, pwm, rpm, power_w</small></label>
      {error && <p role="alert" className="red">{error}</p>}
      {sim.replay && <p>{sim.replay.name} · {sim.replay.index + 1}/{sim.replay.rows.length} · {clock(sim.replay.rows[sim.replay.index].ts)}</p>}
      <div className="row"><button className="action" onClick={() => void load()}>{t('Chạy CSV mẫu 24 giờ', 'Play 24h sample')}</button>
        {sim.replay && !sim.replay.name.startsWith('WebSocket') && <button className="action" onClick={() => { sim.replay = undefined; refresh() }}>{t('Dừng phát lại', 'Stop replay')}</button>}</div></section>
    <details><summary>{t('So sánh từng nút với PWM 100%', 'Compare nodes with 100% PWM')} · A/B</summary>
      <table className="comparison"><thead><tr><th>Node</th><th>Mode</th><th>PM2.5 in → out</th><th>W</th><th>Wh</th><th>ΔWh</th></tr></thead>
        <tbody>{sim.nodes.map(n => <tr key={n.id}><td>{idText(n.id)}</td><td>{n.fallback ? 'CART + PI' : n.mode}</td><td>{n.pm.toFixed(1)} → {n.out.toFixed(1)}</td><td>{n.power.toFixed(1)}</td><td>{n.energy.toFixed(2)}</td><td className="mint">{(n.baseline - n.energy).toFixed(2)}</td></tr>)}</tbody>
      </table></details>
    <section className="row"><b>{t('Xuất nhật ký', 'Export logs')} · {sim.logs.length}</b>
      <button onClick={() => download(false)}><Download size={16} /> CSV</button><button onClick={() => download(true)}><Download size={16} /> JSON</button></section>
  </article></div>
}
