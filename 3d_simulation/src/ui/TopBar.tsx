import { Wind, Layers3, Clock3, Activity, RadioTower, ChevronDown, Camera, MapPin, Database, Scan, Plus, Network, Languages, Tags, X, Waypoints } from 'lucide-react'
import { sim, patch } from '../store/useSimStore'
import { mainLights, sideLights } from '../sim/trafficEngine.ts'
import { clock, rush } from '../sim/scenarios.ts'
import { views } from '../scene/views'
import { fmt, KPIs, useLive, useText } from './common'
export function TopBar({ open }: { open: () => void }) {
  const c = useLive(), t = useText(), k = KPIs()
  return <header>
    <div className="brand"><div className="brand-icon"><Wind size={26} /></div><div><strong>AirTwin</strong><small><MapPin size={11} /> Hà Đông, Hà Nội</small></div></div>
    <div className="kpis">
      <div><small>PM2.5 {t('vào / ra', 'in / out')}</small><b className="amber">{fmt(k.pm)}</b> <span>→</span> <b className="mint">{fmt(k.out)}</b> <em>µg/m³</em></div>
      <div><small>{t('Hiệu suất', 'Efficiency')} η</small><b>{fmt(k.eta)}</b> <em>%</em></div>
      <div><small>{t('Công suất', 'Power')}</small><b>{fmt(k.watts)}</b> <em>W</em></div>
      <div><small><RadioTower size={13} /> PDR</small><b className="mint">{fmt(k.pdr)}</b> <em>%</em></div>
      <div><small>{t('Điều khiển', 'Control')}</small><b className="cyan">{sim.nodes.every(n => n.mode === c.mode) ? c.mode : 'A/B'}</b></div>
    </div>
    <div className="timer"><small><Clock3 size={13} />{sim.replay ? (sim.replay.name.startsWith('WebSocket') ? 'WebSocket' : 'Replay') : rush(sim.time / 3600) > .69 ? t('Cao điểm', 'Rush hour') : t('Bình thường', 'Off-peak')}</small><b>{clock(sim.time)}</b></div>
    <button className="lang" onClick={() => patch({ en: !c.en })}><Languages size={15} />{c.en ? 'EN' : 'VI'}</button>
    <button className="dataBtn" title={t('Dữ liệu & kết nối', 'Data & network')} onClick={open}><Database size={16} /><span>{t('Dữ liệu', 'Data')}</span></button>
  </header>
}
export function Toolbar({ open, photo }: { open: () => void, photo: () => void }) {
  const c = useLive(), t = useText()
  const names = views.map(v => c.en ? v.en : v.vi)
  const tools = [
    [Layers3, t('Bản đồ PM2.5', 'PM2.5 layer'), c.heat, () => patch({ heat: !c.heat })],
    [Waypoints, 'LoRa', c.arcs, () => patch({ arcs: !c.arcs })],
    [Tags, t('Nhãn', 'Labels'), c.labels, () => patch({ labels: !c.labels })],
    [Camera, t('Ảnh thực địa', 'Field photo'), false, photo],
    [Network, t('Luồng dữ liệu', 'Pipeline'), false, open],
    [Scan, t('Toàn màn hình', 'Fullscreen'), false, () => { if (document.fullscreenElement) void document.exitFullscreen(); else void document.documentElement.requestFullscreen().catch(() => { }) }]
  ] as const
  return <><div className="toolbar glass">
    <label><Camera size={16} /><select aria-label="Camera" value={c.cam} onChange={e => patch({ cam: +e.target.value, placing: false })}>{names.map((v, i) => <option value={i} key={v}>{v}</option>)}</select><ChevronDown size={14} /></label>
    {tools.map(([Icon, label, on, act]) => <button title={label} aria-label={label} key={label} onClick={act} className={on ? 'active' : ''}><Icon size={17} /></button>)}
  </div>
    {c.cam === 6 && <div className="signals glass">
      {[mainLights, sideLights].map((lights, i) => <span key={i}>
        {i ? 'Ao Sen ↔ Đại An' : 'Trần Phú'}
        <b style={{ color: ['#ff797d', '#ffbd45', '#56e4b1'][lights.color(sim.time)] }}>● {lights.remaining(sim.time)}s</b>
      </span>)}
    </div>}
    {c.heat && <div className="heatScale glass">0 <i /> 140+ µg/m³</div>}
    {c.placing && <button className="hint glass" onClick={() => patch({ placing: false })}><X size={15} />{t('Chọn vỉa hè hoặc dải phân cách • Hủy', 'Pick sidewalk or median • Cancel')}</button>}
    <div className="bottomTools">
      <span className="live"><Activity size={15} />{c.paused ? t('Đã dừng', 'Paused') : sim.replay ? (sim.replay.name.startsWith('WebSocket') ? 'WebSocket' : 'Replay') : t('Đang mô phỏng', 'Simulating')}</span>
      <button className="glass" disabled={sim.nodes.length >= 40} onClick={() => patch({ placing: !c.placing, cam: 0 })}><Plus size={16} />{t('Thêm nút', 'Add node')}</button>
    </div></>
}
