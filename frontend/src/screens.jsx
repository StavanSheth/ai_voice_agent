import React, { createContext, useContext, useEffect, useState } from 'react'
import ringLogo from './assets/board/ring_logo.png'
import holdOn from './assets/board/hold_on.png'
import creditPulse from './assets/board/credit_pulse.png'
import eligibilityImg from './assets/board/eligibility.png'
import offerImg from './assets/board/offer.png'
import panCard from './assets/board/pan_card.png'
import smfg from './assets/board/lender_smfg.png'
import aditya from './assets/board/lender_aditya_birla.png'
import sicreva from './assets/board/lender_sicreva.png'
import hero from './assets/board/lender_hero.png'
import hdfc from './assets/board/bank_hdfc.png'
import sbi from './assets/board/bank_sbi.png'
import icici from './assets/board/bank_icici.png'
import bob from './assets/board/bank_bob.png'
import axis from './assets/board/bank_axis.png'
import pnb from './assets/board/bank_pnb.png'
import kotak from './assets/board/bank_kotak.png'
import union from './assets/board/bank_union.png'

// Screens copied from the "Conversion Flows Board" (PL Journeys). Mock app: dummy data only.

const inr = (n) => '₹' + Number(n).toLocaleString('en-IN')
const emi = (p, rate, n) => { const r = rate / 1200; return Math.round(p * r * (1 + r) ** n / ((1 + r) ** n - 1)) }
const LENDER_LOGO = { 'SMFG India Credit Co Ltd': smfg, 'SiCreva Capital Service Pvt Ltd': sicreva, 'Aditya Birla Finance Capital': aditya, 'Northern Arc Capital': hero }
const POPULAR = [['HDFC Bank', hdfc], ['State Bank of India', sbi], ['ICICI Bank', icici], ['Bank of Baroda', bob],
  ['Axis Bank', axis], ['Punjab National Bank', pnb], ['Kotak Mahindra Bank', kotak], ['Union Bank Of India', union]]
const OTHER_BANKS = ['AU Small Finance Bank', 'Bank Of India', 'Bank of Maharashtra', 'City Union Bank', 'Canara Bank']
const EMPLOYMENT = ['Salaried', 'Self employed', 'Student', 'Housewife', 'Unemployed']
const BANK_LOGO = Object.fromEntries(POPULAR)

const Say = createContext(() => {})

export function Page({ app, tap, say, input }) {
  const S = SCREENS[app.screen] ?? Splash
  return (
    <Say.Provider value={{ say, input }}>
      <div className={`page page-${app.screen}`}>
        <S f={app.fields} app={app} tap={tap} say={say} on={(t) => app.enabled.includes(t)} />
        {app.popup?.code && <SmsBanner popup={app.popup} />}
        {app.popup?.popup === 'os_permissions' && !app.ended && <OsDialog tap={tap} />}
        {app.ended && <Ended outcome={app.ended} say={say} />}
      </div>
    </Say.Provider>
  )
}

// ---- shared pieces ----
const Status = ({ time = '9:41' }) => <div className="statusbar"><span>{time}</span><span>▂▄▆ ᯤ ▮</span></div>
const Blobs = () => <><div className="blob-blue" /><div className="blob-green" /><div className="blob-yellow" /><div className="blob-arc" /></>
const Header = ({ title, plain }) => (
  <div className={`header ${plain ? 'header-plain' : ''}`}>
    {!plain && <Blobs />}<Status />
    <div className="header-row"><span className="back">←</span><span className="header-title">{title}</span></div>
  </div>
)
// Every field can be typed into; Enter sends it to the same journey checks as speech.
function Field({ label, value, icon, check, name, mode = 'text' }) {
  const { input } = useContext(Say)
  const [v, setV] = useState(null)  // null = not editing, show the backend value
  useEffect(() => setV(null), [value])  // the backend accepted (or reset) the value
  const send = () => { if (v != null && v.trim() && v.trim() !== String(value ?? '')) input(name, v.trim()) }
  const shown = v ?? (value ?? '')
  return (
    <label className={`field ${shown ? 'field-filled' : ''}`}>
      {shown !== '' && <small>{label}</small>}
      <input value={shown} placeholder={label} inputMode={mode} aria-label={label}
        onChange={(e) => setV(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()} onBlur={send} />
      {icon && <span className="field-icon">{icon}</span>}
      {check && value && <span className="field-check">✓</span>}
    </label>
  )
}

// Typed OTP: digits then "yes", so it skips the spoken read-back step.
function OtpType({ n }) {
  const { say } = useContext(Say)
  const [v, setV] = useState('')
  const change = (x) => { x = x.replace(/\D/g, '').slice(0, n); setV(x); if (x.length === n) { say(x); say('yes'); setV('') } }
  return <input className="otp-type" value={v} inputMode="numeric" autoComplete="one-time-code" placeholder={`Type the ${n}-digit OTP`} aria-label="OTP" onChange={(e) => change(e.target.value)} />
}
const Btn = ({ children, onClick, off, ghost }) => (
  <button className={`btn ${ghost ? 'btn-ghost' : ''}`} disabled={off} onClick={onClick}>{children}</button>
)
const Secure = () => <div className="secure">🛡 Secure &amp; Encrypted Process</div>

function SmsBanner({ popup }) {
  const who = popup.popup === 'otp_aa' ? 'Finvu' : 'RING'
  return (
    <div className="sms">
      <div className="sms-app">💬 Messages · now</div>
      <b>{who}</b>
      <div>{popup.code} is your one-time password. Do not share it with anyone. (demo)</div>
    </div>
  )
}

function OsDialog({ tap }) {
  const [step, setStep] = useState(0)
  const dialogs = [
    { p: 'sms', icon: '💬', q: <>Allow <b>Ring</b> to send and view SMS messages?</>, allow: ['Allow'] },
    { p: 'location', icon: '📍', q: <>Allow <b>Ring</b> to access this device's approximate location?</>, allow: ['While using the app', 'Only this time'] },
    { p: 'phone', icon: '📞', q: <>Allow <b>Ring</b> to make and manage phone calls?</>, allow: ['Allow'] },
  ]
  const d = dialogs[step]
  if (!d) return null
  const go = (t) => { tap(t); setStep(step + 1) }
  return (
    <div className="scrim">
      <div className="osdialog">
        <div className="os-icon">{d.icon}</div>
        <div className="os-q">{d.q}</div>
        {d.allow.map((a) => <button key={a} onClick={() => go(`allow_${d.p}`)}>{a}</button>)}
        <button onClick={() => { tap(`deny_${d.p}`) }}>Don't allow</button>
      </div>
    </div>
  )
}

function Ended({ outcome, say }) {
  const text = {
    complete: ['🎉', 'Application submitted', 'Your selected lenders will review your application.'],
    handoff: ['🎧', 'Connecting you to an agent', 'A RING expert will continue from here.'],
    permission_denied: ['🔒', 'Permissions needed', 'The application cannot continue without the required permissions.'],
    stopped: ['👋', 'Session ended', 'You can start again any time.'],
  }[outcome] ?? ['ℹ', outcome, '']
  return (
    <div className="scrim">
      <div className="sheet center">
        <div className="big-emoji">{text[0]}</div>
        <h3>{text[1]}</h3>
        <p className="muted">{text[2]}</p>
        <Btn onClick={() => say('start over')}>Start over</Btn>
      </div>
    </div>
  )
}

function Countdown({ from }) {
  const [n, setN] = useState(from)
  useEffect(() => { const t = setInterval(() => setN((x) => Math.max(0, x - 1)), 1000); return () => clearInterval(t) }, [])
  return <>{`0:${String(n).padStart(2, '0')}`}</>
}

// ---- 1 Splash ----
function Splash() {
  return <div className="screen splash"><Blobs /><img src={ringLogo} className="logo-big" alt="RING, powered by Kissht" />
    <div className="splash-foot">Trusted by 40 million users</div></div>
}

// ---- 2 Let's get started ----
function Mobile({ f, tap, on }) {
  return (
    <div className="screen">
      <Blobs /><div className="top-gap" />
      <img src={ringLogo} className="logo" alt="RING" />
      <h2>Let's get started!</h2>
      <Field label="Enter mobile number (+91)" name="mobile" value={f.mobile} mode="numeric" />
      <a className="link">Mobile Number changed?</a>
      <div className="grow" />
      <p className="fine">By submitting, I override my NDNC registration and authorise RING to communicate through call, WhatsApp, SMS or Email &amp; agree to RING's <a>Terms of Service</a> &amp; <a>Privacy Policy</a></p>
      <Btn off={!f.mobile} onClick={() => tap('submit')}>Submit</Btn>
    </div>
  )
}

// ---- 3 Enter OTP ----
function Otp({ f, app, tap }) {
  const n = app.popup?.length ?? 4
  const heard = f.otp_heard ?? ''
  return (
    <div className="screen">
      <Blobs /><div className="top-gap" />
      <img src={ringLogo} className="logo" alt="RING" />
      <h2>Enter OTP</h2>
      <p>Code sent to <b>+91 {f.mobile}</b> <a className="link">Edit</a></p>
      <div className="otp-boxes">{Array.from({ length: n }, (_, i) => <div key={i} className="otp-box">{heard[i] ?? ''}</div>)}</div>
      <div className="row-between muted"><span>⟳ Auto-Fetching OTP</span><span><Countdown from={20} key={app.popup?.code} /></span></div>
      <a className="link" onClick={() => tap('resend')}>Resend OTP</a>
      <OtpType n={n} />
    </div>
  )
}

// ---- 4 Personal Details ----
function Personal({ f, say }) {
  const [wa, setWa] = useState(false)
  return (
    <div className="screen">
      <Header title="Personal Details" plain />
      <p className="warn-text">All fields are mandatory*</p>
      <Field label="First Name (as per PAN)" name="first_name" value={f.first_name} />
      <Field label="Last Name (as per PAN)" name="last_name" value={f.last_name} />
      <Field label="Father's Name" name="father_name" value={f.father_name} />
      <Field label="Email ID" name="email" value={f.email} icon="✉" />
      <Field label="Date Of Birth" name="dob" value={f.dob} icon="📅" />
      <div className="grow" />
      <label className="check"><input type="checkbox" checked={wa} onChange={() => setWa(!wa)} /> Yes, I would like to receive notification via 🟢 WhatsApp</label>
      <Btn off={!f.first_name} onClick={() => say('yes')}>Proceed</Btn>
    </div>
  )
}

// ---- 5 Home ----
function Home({ f, tap }) {
  return (
    <div className="screen home">
      <div className="home-top"><Status /><div className="home-hi"><img src={ringLogo} alt="" /><span>Hi {f.first_name || 'there'}!</span></div></div>
      <div className="loan-card">
        <div className="loan-title">🛡 <b>Power Loan</b></div>
        <div className="row-between">
          <div><small className="muted">Get Up To</small><div className="loan-amt">₹2,00,000</div></div>
          <div className="loan-side"><div>📅 Up to <b>24 months</b></div><div>% Attractive ROI</div></div>
        </div>
        <div className="loan-note">Only <b>PAN card &amp; Address Proof</b> required</div>
        <div className="row-between"><a className="link">Terms and Conditions</a><button className="btn-small" onClick={() => tap('apply_now')}>Apply Now →</button></div>
      </div>
      <div className="divider-text">Explore more</div>
      <div className="pulse"><div><b>Credit Pulse</b><div className="muted small">Monitor &amp; boost your credit score</div></div><img src={creditPulse} alt="" /></div>
      <div className="divider-text">Our financing partners</div>
      <div className="partners"><img src={sicreva} alt="Si Creva" /><img src={smfg} alt="SMFG" /><img src={aditya} alt="Aditya Birla" /></div>
      <div className="grow" />
      <div className="tabs"><span className="tab-on">⌂<br />Home</span><span>🕘<br />History</span><span>▦<br />Xtras</span></div>
    </div>
  )
}

// ---- 6 Permissions ----
const PERMS = [
  ['💬', 'SMS', "RING collects and transmits only non-personal financial and transactional SMS's sent by 6 - digit alphanumeric senders to assess the income, financial expenses and determine the creditworthiness only for the purpose of your loan application. The assessment is automated, and the SMSs are encrypted. RING does not read or store any of your personal SMS data. Also, it does not share your SMSs with any third party."],
  ['📍', 'Location', 'RING accesses the current location only once during the loan application journey to verify your location for the purpose of on-boarding/ Video - KYC requirements only'],
  ['📞', 'Phone', 'We collect device and your phone information, such as your device hardware model, operating system and version, unique device identifiers, user profiles, WIFI information, and mobile network information. We assess these to uniquely identify your devices and protect you from fraud by preventing unauthorized devices from misrepresenting you or misusing your information.'],
]
function Permissions({ tap, on }) {
  return (
    <div className="screen">
      <Header title="Permissions" />
      <div className="scroll">
        {PERMS.map(([i, t, d]) => <div key={t} className="perm"><div className="perm-t">{i} {t}</div><p>{d}</p></div>)}
      </div>
      <p className="fine center">Your data is collected on behalf of<br />SI CREVA CAPITAL SERVICES PRIVATE LIMITED</p>
      <Btn off={!on('read_accept')} onClick={() => tap('read_accept')}>Read &amp; accept</Btn>
    </div>
  )
}

// ---- 7 Hold On! ----
function Hold() {
  return <div className="screen center-col"><Status time="12:30" /><div className="grow" /><img src={holdOn} className="illus" alt="" />
    <h2>Hold On!</h2><p className="muted">We are analysing the Offer</p><div className="grow" /><Secure /></div>
}

// ---- 8 Income Details ----
function Income({ f, say }) {
  const { input } = useContext(Say)
  return (
    <div className="screen">
      <Header title="Income Details" />
      <h4>Employment status</h4>
      <div className="chips">{EMPLOYMENT.map((e) => <span key={e} className={`chip ${f.employment === e ? 'chip-on' : ''}`} onClick={() => input('employment', e)}>{e}</span>)}</div>
      <Field label="Select Your Profession" name="profession" value={f.profession} icon="⌄" />
      <h4>Personal Income</h4>
      <Field label="Monthly Income (₹)" name="monthly_income" value={f.monthly_income} mode="numeric" />
      <Field label="Salary credit mode" name="salary_mode" value={f.salary_mode} icon="⌄" />
      <Field label="No. of earning members" name="earning_members" value={f.earning_members} mode="numeric" />
      <Field label="Purpose of Loan" name="purpose" value={f.purpose} icon="⌄" />
      <div className="grow" />
      <Btn off={!f.purpose} onClick={() => say('yes')}>Continue</Btn>
    </div>
  )
}

// ---- 9 Consent ----
const CONSENT_DOCS = {
  ckyc: ['CKYC Consent', 'I/We hereby provide my/our consent and authorize the lender/associate lending partners and/ or its affiliate partners of PaywithRing applications to access my/our KYC records/information from the Central KYC Registry (CKYCR), download my "Know your Customer" records/ information from CKYCR, run credit checks on my behalf, obtain a credit report, and share the report with other lending partners for the purpose of performing customer due diligence in relation to the loan application. I/We further declare that the records/ information on the Central KYC Registry are updated and have not been subjected to any changes as of the date of this loan application.'],
  bureau: ['Credit Bureau Consent', 'I/We hereby agree and give consent to the lender/associate lending partners and/ or its affiliate partners of PaywithRing to check my credit bureau information and use it for the purpose of evaluating my creditworthiness in relation to the loan application submitted to the Lender or its lending partners. I understand that the Lender may also report necessary information to credit bureaus as and when required.'],
}
function Consent({ f, tap }) {
  const [doc, setDoc] = useState(null)
  const ticked = (k) => !!f[`consent_${k}`]
  const all = [1, 2, 3, 4].every(ticked)
  const items = [
    <>I allow RING to run credit <a className="link" onClick={() => setDoc('bureau')}>bureau checks</a> and provide <a className="link" onClick={() => setDoc('ckyc')}>consent for CKYC</a></>,
    <>I hereby certify that my yearly household income, encompassing the combined earnings of my family unit, including my spouse and unmarried children, exceeds ₹ 3,00,000/- (Rupees Three Lakhs Only).</>,
    <>I hereby affirm my understanding of the English language and the details provided are true and correct.</>,
    <>I have read and agree to the Lender's <a className="link">Terms &amp; Conditions</a> and IT Act, 2000 and <a className="link">Privacy Policy</a>.</>,
  ]
  return (
    <div className="screen">
      <Header title="" />
      <h2>Hi, {f.first_name || 'there'}</h2>
      <p className="lead">Give us your consent to start the journey</p>
      {items.map((t, i) => (
        <label key={i} className="check consent"><input type="checkbox" checked={ticked(i + 1)} onChange={() => tap(`consent_${i + 1}`)} /><span>{t}</span></label>
      ))}
      <div className="grow" />
      <Btn off={!all} onClick={() => tap('continue')}>Continue</Btn>
      {doc && (
        <div className="scrim"><div className="sheet">
          <div className="row-between"><span className="doc-icon">📝</span><span className="x" onClick={() => setDoc(null)}>✕</span></div>
          <h3>{CONSENT_DOCS[doc][0]}</h3><p className="muted small">{CONSENT_DOCS[doc][1]}</p>
          <Btn onClick={() => setDoc(null)}>Okay</Btn>
        </div></div>
      )}
    </div>
  )
}

// ---- 10 PAN Details ----
function Pan({ f, tap, on }) {
  const [ok, setOk] = useState(false)
  return (
    <div className="screen">
      <Header title="PAN Details" />
      <h2>Let's Verify Your PAN</h2>
      <Field label="PAN Number" name="pan" value={f.pan} check />
      <div className="pan-box"><img src={panCard} alt="Sample PAN card" />
        <p className="muted small">PAN Card Number is a unique <b>10-digit</b> alphanumeric identity allotted to each tax payer by the Income Tax Department.</p></div>
      <div className="note">ⓘ PAN details cannot be changed later. Make sure you get this right!</div>
      <label className="check tiny"><input type="checkbox" checked={ok} onChange={() => setOk(!ok)} />I confirm the above PAN belongs to me. I authorize the lender/associate lending partners and/ or its affiliate partners of PaywithRing to make any inquiry(ies) with NSDL/ Service Providers</label>
      <Btn off={!ok} onClick={() => tap('authorise')}>Verify and Proceed</Btn>
    </div>
  )
}

// ---- 11 Add Address ----
function Address({ f, say }) {
  const a = f.address ?? {}
  return (
    <div className="screen">
      <Header title="Add Address" />
      <Field label="Flat/Room No. & Building name" name="flat" value={a.flat} />
      <Field label="Address line 1" name="line1" value={a.line1} />
      <Field label="Address line 2 (optional)" name="line2" value={a.line2} />
      <Field label="Landmark" name="landmark" value={a.landmark} />
      <Field label="Pincode" name="pincode" value={a.pincode} mode="numeric" />
      <Field label="Residing since" name="residing_since" value={a.residing_since} icon="⌄" />
      {a.flat && (
        <div className="scrim"><div className="sheet">
          <h3>Confirm your address</h3>
          <p className="addr">📍 <span>{a.flat}<br />{a.line1}, {a.line2}<br /><b>Pincode: {a.pincode}</b></span></p>
          <div className="row-gap"><Btn ghost onClick={() => say('no')}>Cancel</Btn><Btn onClick={() => say('yes')}>Confirm</Btn></div>
        </div></div>
      )}
    </div>
  )
}

// ---- 12 Verify Income ----
function VerifyIncome({ say }) {
  const [pick, setPick] = useState('verify')
  return (
    <div className="screen">
      <Status time="12:30" /><div className="header-row"><span className="back">←</span></div>
      <div className="stepper"><span className="done">Basic Details</span><span className="cur">Offer</span><span>KYC</span><span>Disbural</span></div>
      <div className={`choice ${pick === 'verify' ? 'choice-on' : ''}`} onClick={() => setPick('verify')}>
        <div className="row-between"><h3>Verify Income</h3><span className="radio" /></div>
        <p className="muted">via <b>salary account</b> to unlock premium offer</p>
        <div className="perks"><span>%<br />Better offer</span><span>🛡<br />100% Secure</span><span>📄<br />Paper less</span></div>
        <b>Just 3 Simple Steps</b>
        <div className="steps"><div>🏛 Choose Your Bank</div><div>✓ Verify Your Salary Account</div><div>₹ Unlock Offer</div></div>
      </div>
      <div className="divider-text">OR</div>
      <div className={`choice ${pick === 'skip' ? 'choice-on' : ''}`} onClick={() => setPick('skip')}>
        <div className="row-between"><h3>Skip Verification</h3><span className="radio" /></div>
        <p className="muted">Continue with basic offer</p>
      </div>
      <div className="grow" />
      <Btn onClick={() => say(pick === 'verify' ? 'verify income' : 'skip verification')}>Proceed</Btn>
    </div>
  )
}

// ---- 13 Account Aggregator (bank, OTP, consent) ----
function Aa({ f, app, say, tap }) {
  if (app.popup?.popup === 'aa_consent') {
    return (
      <div className="screen aa">
        <div className="header-row"><span className="back">‹</span></div>
        <h2 className="aa-h">Choose your bank account</h2>
        <p className="muted small">We found 1 accounts linked with - +91 {f.mobile ?? '9876543210'}</p>
        <div className="acct"><img src={BANK_LOGO[f.bank] ?? sbi} alt="" /><div><b>{f.bank}</b><div className="muted small">SAVINGS A/c – xx 0517</div></div><span className="radio radio-on" /></div>
        <div className="grow" />
        <p className="small">I authorize Si Creva to retrieve my last 6 month(s) bank information, for income verification and to review the aggregated statement, in order to process my application. This data remains active for 1 month(s). <u>Know more</u></p>
        <div className="row-gap"><Btn ghost onClick={() => tap('decline')}>Decline</Btn><Btn onClick={() => tap('approve')}>Approve</Btn></div>
        <p className="fine center">🛡 Powered by RBI authorized AA <b>finvu</b></p>
      </div>
    )
  }
  if (f.bank) {
    const heard = f.otp_heard ?? ''
    return (
      <div className="screen aa">
        <div className="header-row"><span className="back">✕</span></div>
        <h2 className="aa-h">Enter OTP to fetch your account</h2>
        <p className="muted small">{app.popup?.length ?? 4} digit OTP has been sent to your mobile number by Finvu</p>
        <div className="field">📞 +91-{f.mobile ?? '9876543210'}</div>
        <div className="otp-boxes">{Array.from({ length: app.popup?.length ?? 4 }, (_, i) => <div key={i} className="otp-box sq">{heard[i] ?? ''}</div>)}</div>
        <OtpType n={app.popup?.length ?? 4} />
        <p className="right small">Resend in 00:56</p>
        <div className="grow" />
        <p className="small">By proceeding, you agree to Finvu <u>terms and conditions</u></p>
        <Btn off={heard.length < (app.popup?.length ?? 4)} onClick={() => say('yes')}>Verify OTP</Btn>
        <p className="fine center">🛡 Powered by RBI authorized AA <b>finvu</b></p>
      </div>
    )
  }
  return (
    <div className="screen aa">
      <div className="header-row"><span className="back">←</span></div>
      <h2 className="aa-h">Select your Primary Bank</h2>
      <p className="muted">Popular Banks</p>
      <div className="banks">{POPULAR.map(([n, img]) => <div key={n} onClick={() => say(n)}><img src={img} alt="" /><span>{n}</span></div>)}</div>
      <p className="muted">Other Banks</p>
      <div className="search">🔍 Search Bank...</div>
      <div className="scroll">{OTHER_BANKS.map((n) => <div key={n} className="bank-row" onClick={() => say(n)}><span>🏦 {n}</span><span>›</span></div>)}</div>
    </div>
  )
}

// ---- 14 Checking eligibility / Generating offer ----
function Eligibility({ app }) {
  const gen = app.phase === 'generating'
  return (
    <div className="screen center-col"><Status time="12:30" /><div className="grow" />
      <img src={gen ? offerImg : eligibilityImg} className="illus" alt="" />
      <h2>{gen ? 'Generating offer' : 'Checking your eligibility'}</h2>
      <p className="muted">{gen ? 'We are getting the best offers for you' : 'We are evaluating your loan eligibility'}</p>
      <div className="progress"><div style={{ width: gen ? '70%' : '25%' }} /></div>
      <p className="muted small">{gen ? '20 sec left' : '25 sec left'}</p>
      <div className="grow" /><Secure /></div>
  )
}

// ---- 15 Available Loan Offers ----
function Offers({ f, say, tap }) {
  const [open, setOpen] = useState(null)
  const [edit, setEdit] = useState(false)
  const offers = f.offers ?? []
  const sel = f.selection ?? { lenders: [], amount: 100000, tenure: 12 }
  const matched = offers.filter((o) => o.matched)
  const unmatched = offers.filter((o) => !o.matched)
  const allOn = matched.length > 0 && matched.every((o) => sel.lenders.includes(o.lender))
  return (
    <div className="screen offers">
      <div className="offers-top"><Status /><div className="header-row"><span className="back">←</span><span className="header-title">Available Loan Offers</span></div></div>
      <div className="offers-sum">
        <div><small>Loan Amount</small><b>{inr(sel.amount)}</b></div><div><small>Tenure</small><b>{sel.tenure} months</b></div>
        <a className="link" onClick={() => setEdit(true)}>✎ Edit</a>
      </div>
      <div className="scroll">
        <h4>Top offers for you</h4>
        <label className="select-all"><span>Select all lenders for higher approval</span><input type="checkbox" checked={allOn} onChange={() => say('select all lenders')} /></label>
        {matched.map((o) => ({ ...o, amount: Math.min(sel.amount, o.amount), tenure: sel.tenure })).map((o) => (
          <div key={o.lender} className="offer">
            <div className="row-between"><div><span className="offer-amt">{inr(o.amount)}</span> <span className="muted small">Loan Amount</span></div>
              <input type="checkbox" checked={sel.lenders.includes(o.lender)} onChange={() => say(o.lender)} /></div>
            <div className="offer-grid"><div><small>Interest Rate</small>{o.rate}%</div><div><small>Tenure</small>{o.tenure} months</div><div><small>Monthly EMI</small>{inr(emi(o.amount, o.rate, o.tenure))}</div></div>
            <div className="row-between lender"><span><img src={LENDER_LOGO[o.lender]} alt="" />{o.lender}</span>
              <a className="link" onClick={() => setOpen(open === o.lender ? null : o.lender)}>{open === o.lender ? 'Hide Details ⌃' : 'View Details ⌄'}</a></div>
            {open === o.lender && <div className="details small"><div className="row-between"><span>APR</span><span>{o.rate + 8}%</span></div>
              <div className="row-between"><span>Processing Fees</span><span><s>6%</s> <b className="green">4%</b></span></div>
              <div className="row-between"><span>KFS Document</span><a className="link">View</a></div>
              <p>✅ Penal charges, if applicable, are mentioned in the KFS document</p><p>✅ This KFS document is tentative.</p></div>}
          </div>
        ))}
        {unmatched.length > 0 && <details className="unmatched"><summary>Unmatched offers by {unmatched.length} lenders</summary>
          {unmatched.map((o) => <div key={o.lender} className="row-between small"><span>{o.lender}</span><span className="muted">{o.reason}</span></div>)}</details>}
      </div>
      <Btn off={!sel.lenders.length} onClick={() => tap('select_lenders')}>Select Lenders</Btn>
      {edit && <AdjustSheet sel={sel} close={() => setEdit(false)} say={say} />}
    </div>
  )
}

function AdjustSheet({ sel, close, say }) {
  const [amt, setAmt] = useState(sel.amount)
  const [ten, setTen] = useState(sel.tenure)
  return (
    <div className="scrim"><div className="sheet">
      <div className="row-between"><h3>Adjust your preferences</h3><span className="x" onClick={close}>✕</span></div>
      <p className="muted small">Loan amount</p><div className="adj-amt">{inr(amt)}</div>
      <input type="range" min={60000} max={200000} step={10000} value={amt} onChange={(e) => setAmt(+e.target.value)} />
      <div className="row-between muted small"><span>₹60,000</span><span>₹2,00,000</span></div>
      <p className="muted small">Tenure</p>
      <div className="chips">{[6, 12, 18].map((t) => <span key={t} className={`chip ${ten === t ? 'chip-on' : ''}`} onClick={() => setTen(t)}>{t} months</span>)}</div>
      <Btn onClick={() => { say(`${amt} for ${ten} months`); close() }}>Apply</Btn>
    </div></div>
  )
}

const SCREENS = { splash: Splash, mobile: Mobile, otp: Otp, personal: Personal, home: Home, permissions: Permissions, hold: Hold,
  income: Income, consent: Consent, pan: Pan, address: Address, verify_income: VerifyIncome, aa: Aa, eligibility: Eligibility, offers: Offers }
