import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, ArrowDownRight, ArrowUpRight, Bell, CarFront, Check, ChevronDown, CircleHelp, Clock3, CloudSun, Gauge, LayoutDashboard, Moon, Play, RefreshCw, Settings2, Square, Sun, Upload, Users, Video, Wifi, WifiOff } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './styles.css';

const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const LIVE_NAME = 'Live camera';
const RANGES = [
  { label: 'Full history', sec: null },
  { label: 'Last 30 minutes', sec: 1800 },
  { label: 'Last 10 minutes', sec: 600 },
  { label: 'Last 5 minutes', sec: 300 },
];
const DEFAULT_HORIZONS = [2, 5, 15, 30, 60].map(m => ({ minutes: m, allowed: true }));
const demoSeries = [
  { time: '09:00', traffic: 28, crowd: 18 }, { time: '09:10', traffic: 34, crowd: 24 },
  { time: '09:20', traffic: 31, crowd: 21 }, { time: '09:30', traffic: 42, crowd: 29 },
  { time: '09:40', traffic: 47, crowd: 33 }, { time: '09:50', traffic: 40, crowd: 28 },
  { time: '10:00', traffic: 53, crowd: 37 }, { time: '10:10', traffic: 49, crowd: 34 },
  { time: '10:20', traffic: 58, crowd: 42 }, { time: '10:30', traffic: 52, crowd: 39 },
];
const demoDashboard = {
  source_name: 'Demo source', source_status: 'connected', last_updated: new Date().toISOString(),
  traffic: { count: 128, level: 'Moderate', change_pct: 8.2, forecast_count: 146 },
  crowd: { count: 64, level: 'Low', change_pct: -3.4, forecast_count: 72 },
  series: demoSeries,
  alerts: [
    { id: 1, type: 'traffic', level: 'Moderate', message: 'Traffic volume is gradually increasing.', time: '10:28 AM' },
    { id: 2, type: 'crowd', level: 'Info', message: 'Crowd activity remains within the usual range.', time: '10:22 AM' },
    { id: 3, type: 'system', level: 'Info', message: 'Camera stream is connected and receiving frames.', time: '10:15 AM' },
  ]
};

function formatTime(value) {
  if (!value) return 'Waiting for update';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}
function StatusPill({ level = 'Low' }) {
  const cls = String(level).toLowerCase().replace(/\s+/g, '-');
  return <span className={`status-pill ${cls}`}>{level}</span>;
}
function MetricCard({ title, value, unit, level, change, icon: Icon, forecast, forecastLevel, forecastTitle, accent }) {
  const positive = Number(change) >= 0;
  return <article className="metric-card">
    <div className="metric-top"><div className={`metric-icon ${accent}`}><Icon size={19}/></div><StatusPill level={level || 'Unknown'}/></div>
    <p className="metric-label">{title}</p>
    <div className="metric-value-row"><strong>{value ?? '—'}</strong><span>{unit}</span></div>
    <div className="metric-bottom"><span className={`change ${positive ? 'up' : 'down'}`}>{positive ? <ArrowUpRight size={14}/> : <ArrowDownRight size={14}/>} {Math.abs(Number(change || 0)).toFixed(1)}%</span><span className="muted">vs. previous interval</span></div>
    <div className="forecast-line"><span>{forecastTitle || 'Forecast'}</span><strong>{forecast ?? '—'} <small>{unit}</small> {forecastLevel && forecast != null && <StatusPill level={forecastLevel}/>}</strong></div>
  </article>;
}
function App() {
  const [dark, setDark] = useState(() => localStorage.getItem('flowsight-theme') === 'dark');
  const [section, setSection] = useState('Overview');
  const [range, setRange] = useState('Full history');
  const [horizon, setHorizon] = useState(15);
  const [dashboard, setDashboard] = useState(demoDashboard);
  const [connected, setConnected] = useState(false);
  const [loading, setLoading] = useState(false);
  const [sources, setSources] = useState([]);
  const [source, setSource] = useState('');
  const [showSourceMenu, setShowSourceMenu] = useState(false);
  const [toast, setToast] = useState('');
  const [liveEnabled, setLiveEnabled] = useState(false);
  const [upload, setUpload] = useState(null);
  const [showLive, setShowLive] = useState(false);
  const [liveInput, setLiveInput] = useState('0');
  const fileRef = useRef(null);
  const wsRef = useRef(null);

  function flash(message) {
    setToast(message);
    window.setTimeout(() => setToast(''), 4200);
  }

  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light'; localStorage.setItem('flowsight-theme', dark ? 'dark' : 'light'); }, [dark]);
  useEffect(() => { init(); }, []);

  useEffect(() => {
    if (!liveEnabled) return;
    let active = true;
    let ws;
    try {
      ws = new WebSocket(`${API.replace(/^http/, 'ws')}/ws/live?source=${encodeURIComponent(source)}&horizon=${horizon}`);
      wsRef.current = ws;
      ws.onopen = () => { if (active) setConnected(true); };
      ws.onmessage = (event) => { try { if (active) setDashboard(prev => ({ ...prev, ...JSON.parse(event.data) })); } catch {} };
      ws.onerror = () => { if (active) setConnected(false); };
      ws.onclose = () => { if (active) setLiveEnabled(false); };
    } catch { setConnected(false); setLiveEnabled(false); }
    return () => { active = false; wsRef.current = null; ws?.close(); };
  }, [liveEnabled, source]);

  useEffect(() => {
    if (!upload || upload.status !== 'processing') return;
    const id = setInterval(async () => {
      try {
        const res = await fetch(`${API}/api/upload/status`);
        const job = await res.json();
        if (job.status === 'done') {
          setUpload(null);
          const sres = await fetch(`${API}/api/sources`);
          const sdata = await sres.json();
          setSources(sdata.sources || []);
          setSource(job.name);
          await loadDashboard(job.name, horizon);
          flash('Video processed. The forecast after the last frame is shown. Press Start monitoring to replay it.');
        } else if (job.status === 'error') {
          setUpload(null);
          flash(job.message || 'Processing failed');
        } else {
          setUpload({ status: 'processing', progress: job.progress, message: job.message });
        }
      } catch {}
    }, 1500);
    return () => clearInterval(id);
  }, [upload?.status]);

  async function init() {
    setLoading(true);
    try {
      const res = await fetch(`${API}/api/sources`, { signal: AbortSignal.timeout(2500) });
      if (!res.ok) throw new Error('Sources endpoint unavailable');
      const data = await res.json();
      const first = source || data.default || data.sources?.[0] || '';
      setSources(data.sources || []);
      setSource(first);
      await loadDashboard(first, horizon);
    } catch { setConnected(false); }
    finally { setLoading(false); }
  }
  async function loadDashboard(name, h = horizon) {
    setLoading(true);
    try {
      const query = `?source=${encodeURIComponent(name || '')}&horizon=${h}`;
      const res = await fetch(`${API}/api/dashboard${query}`, { signal: AbortSignal.timeout(6000) });
      if (!res.ok) throw new Error('Dashboard endpoint unavailable');
      const data = await res.json();
      setDashboard(prev => ({ ...prev, ...data }));
      setConnected(true);
    } catch { setConnected(false); }
    finally { setLoading(false); }
  }
  async function startMonitoring() {
    if (liveEnabled) {
      setLiveEnabled(false);
      if (source === LIVE_NAME) fetch(`${API}/api/live/stop`, { method: 'POST' }).catch(() => {});
      flash('Monitoring stopped');
      return;
    }
    try {
      const res = await fetch(`${API}/api/monitoring/start`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source_name: source }) });
      if (!res.ok) throw new Error('Could not start monitoring');
      flash('Monitoring started');
      setLiveEnabled(true);
    } catch { flash('Demo preview: connect your FastAPI endpoints to start live monitoring.'); }
  }
  async function selectSource(name) {
    setShowSourceMenu(false);
    if (name === source) return;
    setLiveEnabled(false);
    setSource(name);
    await loadDashboard(name, horizon);
  }
  function changeHorizon(value) {
    setHorizon(value);
    if (wsRef.current && wsRef.current.readyState === 1) wsRef.current.send(JSON.stringify({ horizon: value }));
    else loadDashboard(source, value);
  }
  function pickFile() {
    setShowSourceMenu(false);
    fileRef.current?.click();
  }
  function openLivePanel() {
    setShowSourceMenu(false);
    setShowLive(true);
  }
  async function connectLive() {
    try {
      const res = await fetch(`${API}/api/live/start`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source: liveInput.trim() }) });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Could not start the live camera');
      }
      setShowLive(false);
      setSources(prev => (prev.includes(LIVE_NAME) ? prev : [...prev, LIVE_NAME]));
      setLiveEnabled(false);
      setSource(LIVE_NAME);
      window.setTimeout(() => setLiveEnabled(true), 200);
      flash('Live camera started. Forecasts appear once enough history is collected.');
    } catch (err) { flash(err.message || 'Could not start the live camera'); }
  }
  async function onFileChosen(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setLiveEnabled(false);
    setUpload({ status: 'uploading', progress: 5, message: 'Uploading video to the server' });
    try {
      const res = await fetch(`${API}/api/upload`, { method: 'POST', headers: { 'x-filename': encodeURIComponent(file.name), 'Content-Type': 'application/octet-stream' }, body: file });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Upload failed');
      }
      setUpload({ status: 'processing', progress: 0, message: 'Starting' });
    } catch (err) {
      setUpload(null);
      flash(err.message || 'Upload failed. Is the backend running?');
    }
  }

  const series = connected ? (dashboard.series || []) : demoSeries;
  const isDemo = !connected;
  const title = section === 'Overview' ? 'Monitoring overview' : section;
  const horizonList = dashboard.horizons?.length ? dashboard.horizons : DEFAULT_HORIZONS;
  const future = dashboard.future;
  const chartData = useMemo(() => {
    const win = RANGES.find(r => r.label === range)?.sec;
    let hist = series;
    if (win && series.length && series[0].t !== undefined) {
      const last = series[series.length - 1].t;
      hist = series.filter(p => p.t >= last - win);
    }
    const pts = connected ? (future?.points || []) : [];
    if (!pts.length || !hist.length) return hist;
    const joined = hist.map((p, i) => (i === hist.length - 1 ? { ...p, forecast: p.traffic, band: [p.traffic, p.traffic] } : p));
    return [...joined, ...pts.map(p => ({ time: p.time, t: p.t, forecast: p.forecast, band: [p.lo, p.hi] }))];
  }, [series, range, future, connected]);
  const alertList = dashboard.alerts || demoDashboard.alerts;
  const alertCount = alertList.filter(a => a.type !== 'system').length;
  const forecastTitle = (block) => (block?.forecast_horizon_minutes ? `Forecast in ${block.forecast_horizon_minutes} min` : 'Forecast');
  const backtestText = future ? Object.entries(future.backtest_mae || {}).map(([k, v]) => `${k} ${v}`).join(' | ') : '';

  return <div className="app-shell">
    <input ref={fileRef} type="file" accept="video/*" style={{ display: 'none' }} onChange={onFileChosen}/>
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Activity size={21}/></div><div><strong>Anmora</strong><span>TRAFFIC INTELLIGENCE</span></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="nav-list">
        <button className={`nav-item ${section === 'Overview' ? 'active' : ''}`} onClick={() => setSection('Overview')}><LayoutDashboard size={18}/> Overview</button>
        <button className={`nav-item ${section === 'Road traffic' ? 'active' : ''}`} onClick={() => setSection('Road traffic')}><CarFront size={18}/> Road traffic <span className="nav-dot traffic-dot"/></button>
        <button className={`nav-item ${section === 'Crowd density' ? 'active' : ''}`} onClick={() => setSection('Crowd density')}><Users size={18}/> Crowd density <span className="nav-dot crowd-dot"/></button>
      </nav>
      <div className="sidebar-divider"/><div className="workspace-label">SYSTEM</div>
      <nav className="nav-list"><button className={`nav-item ${section === 'Alerts' ? 'active' : ''}`} onClick={() => setSection('Alerts')}><Bell size={18}/> Alerts <span className="alert-count">{alertCount}</span></button><button className={`nav-item ${section === 'Settings' ? 'active' : ''}`} onClick={() => setSection('Settings')}><Settings2 size={18}/> Settings</button></nav>
      <div className="sidebar-bottom"><div className="help-card"><div className="help-icon"><CircleHelp size={17}/></div><strong>Need a hand?</strong><p>Check your API connection and camera source settings.</p><button onClick={() => setSection('Settings')}>View setup <span>↗</span></button></div><div className="user-profile"><div className="avatar">FS</div><div className="user-meta"><strong>Operator</strong><span>Monitoring workspace</span></div><ChevronDown size={16}/></div></div>
    </aside>

    <main className="main-content">
      <header className="topbar"><div className="breadcrumbs"><span>Workspace</span><span className="crumb-sep">/</span><strong>{section}</strong></div><div className="top-actions"><span className={`connection-label ${connected ? 'online' : ''}`}><span className="connection-dot"/>{connected ? 'API connected' : 'Demo mode'}</span><button className="icon-button" title="Toggle theme" onClick={() => setDark(v => !v)}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button><button className="icon-button notification-button" title="Notifications" onClick={() => setSection('Alerts')}><Bell size={18}/><i/></button><div className="top-avatar">OP</div></div></header>
      <div className="page-wrap">
        <section className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line"/> SMART CITY MONITORING</div><h1>{title}</h1><p>Track road activity and crowd levels in one clear view.</p></div><div className="heading-actions"><button className="secondary-button" onClick={() => loadDashboard(source, horizon)} disabled={loading}><RefreshCw size={15} className={loading ? 'spin' : ''}/>{loading ? 'Refreshing' : 'Refresh data'}</button><button className="primary-button" onClick={startMonitoring}>{liveEnabled ? <Square size={15} fill="currentColor"/> : <Play size={15} fill="currentColor"/>} {liveEnabled ? 'Stop monitoring' : 'Start monitoring'}</button></div></section>

        {isDemo && <div className="demo-banner"><div className="demo-banner-icon"><WifiOff size={17}/></div><div><strong>Showing sample dashboard data</strong><span>Connect your FastAPI backend to replace these example values with live predictions.</span></div><button onClick={init}>Try connection <ArrowUpRight size={14}/></button></div>}

        {upload && <section className="panel" style={{ padding: '14px 18px', marginBottom: 16 }}><strong>{upload.status === 'uploading' ? 'Uploading video' : 'Processing video'}</strong><p style={{ margin: '4px 0 10px' }}>{upload.message}</p><div style={{ height: 8, borderRadius: 6, background: 'var(--border)', overflow: 'hidden' }}><div style={{ height: '100%', width: `${upload.progress}%`, background: '#4c7ff0', transition: 'width 0.4s' }}/></div></section>}

        {showLive && <section className="panel" style={{ padding: '14px 18px', marginBottom: 16 }}><strong>Connect a live camera</strong><p style={{ margin: '4px 0 10px' }}>Enter 0 for the laptop webcam, or the rtsp:// or http:// stream URL of a CCTV camera.</p><div style={{ display: 'flex', gap: 8 }}><input value={liveInput} onChange={e => setLiveInput(e.target.value)} placeholder="0 or rtsp://user:password@ip:554/stream" style={{ flex: 1, padding: '8px 10px', borderRadius: 8, border: '1px solid var(--border)', background: 'var(--panel)', color: 'var(--text)' }}/><button className="primary-button" onClick={connectLive}>Connect</button><button className="secondary-button" onClick={() => setShowLive(false)}>Cancel</button></div></section>}

        <section className="source-strip"><div className="source-left"><div className="source-icon"><Video size={19}/></div><div className="source-details"><span>ACTIVE VIDEO SOURCE</span><button className="source-select" onClick={() => setShowSourceMenu(v => !v)}>{source || 'Select source'}<ChevronDown size={15}/></button>{showSourceMenu && <div className="source-menu">{sources.map(s => <button key={s} onClick={() => selectSource(s)}>{s}{source === s && <Check size={14}/>}</button>)}<button onClick={pickFile}><Upload size={14}/> Upload recorded video</button><button onClick={openLivePanel}><Wifi size={14}/> Connect live camera</button></div>}</div></div><div className="source-right"><span className={`live-state ${connected ? 'live' : ''}`}><span/> {connected ? 'Connected' : 'Not connected'}</span><span className="source-separator"/><span className="updated-at"><Clock3 size={14}/> Updated {formatTime(dashboard.last_updated)}</span></div></section>

        {(section === 'Overview' || section === 'Road traffic' || section === 'Crowd density') && <>
          <div className="section-heading"><div><h2>{section === 'Road traffic' ? 'Road traffic metrics' : section === 'Crowd density' ? 'Crowd density metrics' : 'Live snapshot'}</h2><p>Current observations and forecast outlook</p></div><div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}><div className="period-select"><Clock3 size={14}/><select value={horizon} onChange={e => changeHorizon(Number(e.target.value))}>{horizonList.map(h => <option key={h.minutes} value={h.minutes} disabled={!h.allowed}>{`Forecast ${h.minutes} min ahead${h.allowed ? '' : ' (needs more history)'}`}</option>)}</select><ChevronDown size={13}/></div><div className="period-select"><Clock3 size={14}/><select value={range} onChange={e => setRange(e.target.value)}>{RANGES.map(r => <option key={r.label}>{r.label}</option>)}</select><ChevronDown size={13}/></div></div></div>
          <div className={`metrics-grid ${section !== 'Overview' ? 'single-focus' : ''}`}>
            {section !== 'Crowd density' && <MetricCard title={dashboard.traffic?.label || 'Vehicles detected'} value={dashboard.traffic?.count ?? '—'} unit={dashboard.traffic?.unit || 'vehicles'} level={dashboard.traffic?.level || 'Unknown'} change={dashboard.traffic?.change_pct ?? 0} forecast={dashboard.traffic?.forecast_count} forecastLevel={dashboard.traffic?.forecast_level} forecastTitle={forecastTitle(dashboard.traffic)} icon={CarFront} accent="blue"/>}
            {section !== 'Road traffic' && <MetricCard title="People detected" value={dashboard.crowd?.count ?? '—'} unit="people" level={dashboard.crowd?.level || 'Unknown'} change={dashboard.crowd?.change_pct ?? 0} forecast={dashboard.crowd?.forecast_count} forecastLevel={dashboard.crowd?.forecast_level} forecastTitle={forecastTitle(dashboard.crowd)} icon={Users} accent="violet"/>}
            {section === 'Overview' && <article className="metric-card summary-card"><div className="metric-top"><div className="metric-icon amber"><Gauge size={19}/></div><span className="summary-tag">SYSTEM STATUS</span></div><p className="metric-label">Monitoring status</p><div className="summary-status"><span className={`status-orb ${connected ? 'connected' : ''}`}/><strong>{!connected ? 'Ready to connect' : liveEnabled ? 'Running' : 'Connected'}</strong></div><p className="summary-description">{!connected ? 'The dashboard is ready. Connect the API to enable live metrics.' : liveEnabled ? 'Streaming updates from your API.' : 'Press Start monitoring to replay the selected video or follow the live camera.'}</p><div className="forecast-line"><span>Forecast horizon</span><strong>{horizon} <small>minutes</small></strong></div></article>}
          </div>

          <div className="content-grid"><section className="panel chart-panel"><div className="panel-header"><div><h3>Activity over time</h3><p>Observed density and forecast with uncertainty range</p></div><div className="chart-legend"><span><i className="legend-blue"/> Traffic</span><span><i className="legend-violet"/> Crowd</span></div></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 12, right: 8, left: -18, bottom: 0 }}><defs><linearGradient id="trafficFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#4c7ff0" stopOpacity={0.18}/><stop offset="100%" stopColor="#4c7ff0" stopOpacity={0}/></linearGradient><linearGradient id="crowdFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#9b83ed" stopOpacity={0.14}/><stop offset="100%" stopColor="#9b83ed" stopOpacity={0}/></linearGradient></defs><CartesianGrid strokeDasharray="3 5" vertical={false} stroke="var(--border)"/><XAxis dataKey="time" tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} dy={9} minTickGap={28}/><YAxis tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }}/><Tooltip contentStyle={{ background: 'var(--panel)', border: '1px solid var(--border)', borderRadius: 10, color: 'var(--text)', fontSize: 12 }} /><Area type="monotone" dataKey="band" name="Forecast range (80%)" stroke="none" fill="#e5484d" fillOpacity={0.12} connectNulls/><Area type="monotone" dataKey="traffic" name="Traffic" stroke="#4c7ff0" strokeWidth={2.3} fill="url(#trafficFill)" activeDot={{ r: 4 }}/><Area type="monotone" dataKey="crowd" name="Crowd" stroke="#9b83ed" strokeWidth={2.3} fill="url(#crowdFill)" activeDot={{ r: 4 }}/><Area type="monotone" dataKey="forecast" name="Forecast" stroke="#e5484d" strokeWidth={2} strokeDasharray="5 4" fill="none" connectNulls/></AreaChart></ResponsiveContainer></div>
            {future && <div className="chart-footnote"><span className="tiny-info">i</span> Forecast {future.horizon_min} min ahead from {future.history_min} min of history. Model chosen by backtest: {future.model}. Backtest MAE over the last {future.backtest_min} min: {backtestText}.{future.confidence === 'low' ? ' Low confidence: the horizon is longer than half of the available history.' : ''}</div>}
            {!future && dashboard.note && <div className="chart-footnote"><span className="tiny-info">i</span> {dashboard.note}</div>}
            <div className="chart-footnote"><span className="tiny-info">i</span> Density is the average number of detected objects per frame in each interval. The shaded band is an 80 percent range, and it widens further into the future.</div></section>

          <section className="panel alerts-panel"><div className="panel-header"><div><h3>Recent activity</h3><p>Latest system updates</p></div><button className="text-button" onClick={() => setSection('Alerts')}>View all <ArrowUpRight size={14}/></button></div><div className="activity-list">{alertList.slice(0, 4).map((alert, i) => <div className="activity-item" key={alert.id ?? i}><div className={`activity-icon ${String(alert.type).toLowerCase()}`}>{alert.type === 'traffic' ? <CarFront size={16}/> : alert.type === 'crowd' ? <Users size={16}/> : <Wifi size={16}/>}</div><div className="activity-copy"><div><strong>{alert.type === 'traffic' ? 'Road traffic' : alert.type === 'crowd' ? 'Crowd density' : 'System update'}</strong><span className="activity-time">{alert.time || formatTime(alert.timestamp)}</span></div><p>{alert.message}</p></div></div>)}</div><div className="panel-footer"><span className="footer-status"><span/> All systems checked</span><span>{connected ? (dashboard.kind === 'live' ? 'Live feed' : 'Replay feed') : 'Sample feed'}</span></div></section></div>
          <section className="bottom-note"><div className="note-icon"><CloudSun size={18}/></div><div><strong>Keep context in mind</strong><p>Predictions are estimates based on recent observations. Longer forecast horizons are less certain, and they need more history. Camera angle, lighting, and occlusion can also affect the result.</p></div><button onClick={() => setSection('Settings')}>Configuration <ArrowUpRight size={14}/></button></section>
        </>}

        {section === 'Alerts' && <section className="panel full-panel"><div className="panel-header"><div><h3>Alerts & activity</h3><p>Warnings and updates from the monitoring pipeline</p></div></div>{alertList.map((a, i) => <div className="alert-row" key={a.id ?? i}><div className={`activity-icon ${a.type}`}><Bell size={16}/></div><div><strong>{a.message}</strong><p>{a.time || formatTime(a.timestamp)} · {a.type}</p></div><StatusPill level={a.level || 'Info'}/></div>)}</section>}
        {section === 'Settings' && <section className="panel settings-panel"><div className="panel-header"><div><h3>Connection & preferences</h3><p>Basic dashboard setup</p></div></div><div className="setting-row"><div><strong>FastAPI server</strong><p>Base URL configured through VITE_API_BASE_URL</p></div><code>{API}</code></div><div className="setting-row"><div><strong>REST dashboard endpoint</strong><p>Metrics, history and forecast for a source and horizon</p></div><code>GET /api/dashboard</code></div><div className="setting-row"><div><strong>Streaming updates</strong><p>WebSocket for replay and live camera updates</p></div><code>/ws/live</code></div><div className="setting-row"><div><strong>Video upload</strong><p>Uploaded videos are processed with YOLOv8 and ByteTrack on the server</p></div><code>POST /api/upload</code></div><div className="setting-row"><div><strong>Live camera</strong><p>Webcam number or RTSP stream, processed in real time</p></div><code>POST /api/live/start</code></div><div className="setting-row"><div><strong>Theme</strong><p>Choose the appearance that works for you</p></div><button className="secondary-button" onClick={() => setDark(v => !v)}>{dark ? <Sun size={15}/> : <Moon size={15}/>} Switch to {dark ? 'light' : 'dark'} mode</button></div></section>}
        <footer className="page-footer"><span>Anmora <b>·</b> Traffic & crowd density predictor</span><span><span className={`footer-dot ${connected ? 'good' : ''}`}/>{connected ? 'Connected to FastAPI' : 'Demo data · API not connected'}</span></footer>
      </div>
    </main>
    {toast && <div className="toast"><Check size={16}/>{toast}</div>}
  </div>;
}

createRoot(document.getElementById('root')).render(<React.StrictMode><App/></React.StrictMode>);