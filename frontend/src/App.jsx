import React, { useEffect, useRef, useState } from 'react'
import { Page } from './screens.jsx'
import ringLogo from './assets/board/ring_logo.png'

// The UI only draws what the backend says (UI events) and sends back taps or typed text.
// It never decides a gate: every rule lives in the backend journey.

const fresh = () => ({ screen: 'splash', fields: {}, popup: null, enabled: [], ended: null, phase: '' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

function apply(s, e) {
  switch (e.type) {
    case 'show_screen':
      if (e.screen === 'splash') return fresh()  // start over: clear the old form values too, not just the screen
      return { ...s, screen: e.screen, popup: null, phase: '', ended: e.screen === 'splash' ? null : s.ended }
    case 'fill':
      return { ...s, fields: { ...s.fields, [e.field]: e.value } }
    case 'popup':
      return { ...s, popup: e, fields: e.code ? { ...s.fields, otp_heard: '' } : s.fields }
    case 'enable':
      return { ...s, enabled: [...s.enabled, e.target] }
    case 'end':
      return { ...s, ended: e.outcome, popup: null }
    default:
      return s
  }
}

export default function App() {
  const [app, setApp] = useState(fresh())
  const [log, setLog] = useState([])
  const [meta, setMeta] = useState({ sid: null, status: 'connecting', online: false })
  const ws = useRef(null)
  const chain = useRef(Promise.resolve())
  const logEnd = useRef(null)

  useEffect(() => {
    let stop = false
    const connect = () => {
      const sock = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
      ws.current = sock
      sock.onopen = () => setMeta((m) => ({ ...m, online: true }))
      sock.onclose = () => {
        setMeta((m) => ({ ...m, online: false, status: 'offline' }))
        if (!stop) setTimeout(connect, 1500)
      }
      // messages run one after another, so the auto screens (Hold On, eligibility) stay visible for a moment
      sock.onmessage = (ev) => {
        const { kind, payload } = JSON.parse(ev.data)
        chain.current = chain.current.then(() => handle(kind, payload))
      }
    }
    connect()
    return () => { stop = true; ws.current?.close() }
  }, [])

  useEffect(() => { logEnd.current?.scrollIntoView({ behavior: 'smooth' }) }, [log])  // braces: newer Chrome returns a Promise here, which React would call as a cleanup

  async function handle(kind, payload) {
    if (kind === 'session') {
      setApp(fresh())
      setMeta((m) => ({ ...m, sid: payload, hushed: false }))
      setLog((l) => [...l, { who: 'sys', text: `New session ${payload}` }])
    } else if (kind === 'events') {
      for (const e of payload) {
        setApp((s) => apply(s, e))
        if (e.type === 'show_screen' && e.screen === 'hold') await sleep(1800)
        if (e.type === 'show_screen' && e.screen === 'eligibility') {
          await sleep(2200)
          setApp((s) => ({ ...s, phase: 'generating' }))
          await sleep(1800)
        }
      }
    } else if (kind === 'agent' || kind === 'you') {
      setLog((l) => [...l, { who: kind, text: payload }])
    } else if (kind === 'status') {
      setMeta((m) => ({ ...m, status: payload }))
    } else if (kind === 'hushed') {
      setMeta((m) => ({ ...m, hushed: payload }))
    }
  }

  const send = (msg) => ws.current?.readyState === 1 && ws.current.send(JSON.stringify(msg))
  const tap = (target) => send({ type: 'tap', target })
  const say = (text) => send({ type: 'text', text })

  const [open, setOpen] = useState(false)
  const last = (who) => [...log].reverse().find((m) => m.who === who)?.text ?? ''
  const step = STEP[app.screen] ?? 0
  return (
    <div className="site">
      <header className="topbar">
        <img src={ringLogo} alt="RING" />
        <ol className="steps4">{STEPS.map((t, i) => <li key={t} className={i < step ? 'done' : i === step ? 'cur' : ''}>{t}</li>)}</ol>
        <span className="step-short">Step {step + 1}/4</span>
      </header>
      <main className="main"><Page app={app} tap={tap} say={say} input={(field, value) => send({ type: 'input', field, value })} /></main>
      <footer className="subs" aria-live="polite">
        <div className="subs-text">
          <div><b>Agent:</b> {last('agent')}</div>
          <div><b>You:</b> {last('you')}</div>
        </div>
        <span className="subs-status">{STATUS[meta.online ? meta.status : 'offline'] ?? meta.status}</span>
        <div className="toggle-wrap">
          {meta.hushed && meta.status !== 'stopped' && <div className="hush-tip" role="status">🔇 Agent paused · say <b>“start”</b> to continue</div>}
          <VoiceToggle paused={meta.status === 'stopped'} send={send} />
        </div>
        <button className={`fab fab-${meta.online ? meta.status : 'offline'}`} onClick={() => setOpen(!open)} aria-label="Conversation history">🎙</button>
      </footer>
      {open && <Side log={log} meta={meta} say={say} restart={() => send({ type: 'new_session' })} logEnd={logEnd} close={() => setOpen(false)} />}
    </div>
  )
}

function VoiceToggle({ paused, send }) {
  return paused
    ? <button className="stopbtn resume" onClick={() => send({ type: 'resume' })} title="Turn the voice agent back on">▶ Start voice agent</button>
    : <button className="stopbtn" onClick={() => send({ type: 'stop' })} title="Silence the agent and fill the form yourself">⏸ Pause · manual mode</button>
}

const STATUS = { listening: '🎙 Listening', thinking: '… Thinking', speaking: '🔊 Speaking', stopped: '⌨ Manual mode', text: '⌨ Text only', offline: '⚠ Offline', connecting: 'Connecting…' }
const STEPS = ['Basic Details', 'Offer', 'KYC', 'Disbursal']
const STEP = { eligibility: 1, offers: 1, verify_income: 1, aa: 1 }  // the 15 board screens only reach Basic Details and Offer

function Side({ log, meta, say, restart, logEnd, close }) {
  const [text, setText] = useState('')
  const status = STATUS
  return (
    <aside className="side">
      <div className="side-head">
        <div>
          <div className="side-title">RING voice agent</div>
          <div className="side-sub">Demo · dummy data only · session {meta.sid ?? '–'}</div>
        </div>
        <span className={`pill ${meta.online ? '' : 'pill-off'}`}>{status[meta.status] ?? meta.status}</span>
        <button className="x" onClick={close} aria-label="Close">✕</button>
      </div>
      <div className="log">
        {log.map((m, i) => (
          <div key={i} className={`msg msg-${m.who}`}>
            {m.who !== 'sys' && <b>{m.who === 'agent' ? 'Agent' : 'You'}</b>}
            <span>{m.text}</span>
          </div>
        ))}
        <div ref={logEnd} />
      </div>
      <form className="say" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { say(text); setText('') } }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type instead of speaking, then Enter" />
        <button type="button" className="ghost" onClick={restart}>New session</button>
      </form>
    </aside>
  )
}
