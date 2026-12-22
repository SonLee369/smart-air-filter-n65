import { connectTelemetry } from './store/telemetry'
import { createRoot } from 'react-dom/client'
import { useState, useEffect } from 'react'
import '@fontsource-variable/manrope'
import './style.css'
import { views } from './scene/views'
import { IntersectionScene } from './scene/IntersectionScene'
import { patch, sim, useSim } from './store/useSimStore'
import { TopBar, Toolbar } from './ui/TopBar'
import { ControlDrawer } from './ui/ControlDrawer'
import { NodeInspector } from './ui/NodeInspector'
import { LiveCharts } from './ui/LiveCharts'
import { MiniMap, PhotoOverlay, PipelineModal } from './ui/Overlays'
function App() {
  const [modal, setModal] = useState(false), [photo, setPhoto] = useState(false)
  const [left, hideLeft] = useState(innerWidth < 990), [right, hideRight] = useState(innerWidth < 990)
  const en = useSim(s => s.cfg.en), placing = useSim(s => s.cfg.placing)
  useEffect(() => { document.documentElement.lang = en ? 'en' : 'vi' }, [en])
  useEffect(() => { const url = import.meta.env.VITE_TELEMETRY_WS; if (url) return connectTelemetry(url) }, [])
  const open = () => setModal(true)
  return <main className={(left ? 'lOff ' : '') + (right ? 'rOff ' : '') + (placing ? 'placing' : '')}>
    <div className="scene"><IntersectionScene /></div>
    <div id="markers" />
    <TopBar open={open} />
    <Toolbar open={open} photo={() => { if (!views[sim.cfg.cam].photo && ![1, 2, 3, 5, 7].includes(sim.cfg.cam)) patch({ cam: 1 }); setPhoto(!photo) }} />
    <MiniMap />
    <ControlDrawer hidden={left} close={() => { hideLeft(!left); if (innerWidth < 990) hideRight(true) }} />
    <NodeInspector hidden={right} close={() => { hideRight(!right); if (innerWidth < 990) hideLeft(true) }} />
    <LiveCharts />
    {photo && <PhotoOverlay close={() => setPhoto(false)} />}
    {modal && <PipelineModal close={() => setModal(false)} />}
  </main>
}
createRoot(document.getElementById('root')!).render(<App />)
