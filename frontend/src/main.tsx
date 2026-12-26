import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import './styles.css'

type Analysis = any
const nav = [
  ['/', 'Home'], ['/analyze', 'Analyze Resume'], ['/assistant', 'Talk to Resume'],
  ['/dashboard', 'Dashboard'], ['/builder', 'Resume Builder'], ['/jobs', 'Job Recommendations'],
  ['/roadmap', 'Skill Roadmap'], ['/interview', 'Mock Interview'], ['/recruiter', 'Recruiter Workspace'],
  ['/compare', 'Compare Versions'], ['/history', 'History'],
]

let lastAnalysis: Analysis = null

async function postJson(path: string, body: unknown) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) throw new Error((await response.json()).detail || 'Request failed')
  return response.json()
}

function Shell() {
  const [theme, setTheme] = React.useState(localStorage.getItem('resumelens-theme') || 'dark')
  React.useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('resumelens-theme', theme)
  }, [theme])
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">RL</span><span>ResumeLens</span></div>
        <nav>{nav.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>)}</nav>
        <button className="theme-toggle" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? '☀ Light mode' : '☾ Dark mode'}
        </button>
      </aside>
      <main><Routes>
        <Route path="/" element={<Home />} />
        <Route path="/analyze" element={<Analyze />} />
        <Route path="/assistant" element={<Assistant />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/builder" element={<Builder />} />
        <Route path="/jobs" element={<Jobs />} />
        <Route path="/roadmap" element={<Roadmap />} />
        <Route path="/interview" element={<Interview />} />
        <Route path="/recruiter" element={<Recruiter />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/history" element={<History />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes></main>
    </div>
  )
}

function Page({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return <section className="page"><header className="page-header"><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</header>{children}</section>
}

function Home() {
  return <Page title="Resume intelligence, made clear." subtitle="Upload a resume, compare it with a role, and make evidence-based improvements.">
    <div className="hero-grid">
      <div className="hero-card"><p className="eyebrow">ResumeLens</p><h2>Turn your resume into a focused, ATS-aware application.</h2>
        <NavLink className="primary" to="/analyze">Analyze a resume</NavLink></div>
      <div className="metric-card"><strong>{lastAnalysis?.ats_score ?? '—'}</strong><span>Latest ATS heuristic</span></div>
      <div className="metric-card"><strong>{lastAnalysis?.match_score ?? '—'}</strong><span>Latest job match</span></div>
    </div>
  </Page>
}

function Analyze() {
  const [file, setFile] = React.useState<File | null>(null)
  const [jd, setJd] = React.useState('')
  const [result, setResult] = React.useState<Analysis>(lastAnalysis)
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState('')
  async function run() {
    if (!file) { setError('Choose a PDF, DOCX or TXT resume.'); return }
    setLoading(true); setError('')
    const form = new FormData(); form.append('file', file); form.append('job_description', jd)
    const response = await fetch('/api/analyze', { method: 'POST', body: form })
    if (!response.ok) { setError((await response.json()).detail || 'Analysis failed'); setLoading(false); return }
    const data = await response.json(); lastAnalysis = data; setResult(data); setLoading(false)
  }
  return <Page title="Analyze Resume" subtitle="Your file stays local; results are application-defined heuristics.">
    <div className="panel">
      <label>Resume file<input type="file" accept=".pdf,.docx,.txt" onChange={e => setFile(e.target.files?.[0] || null)} /></label>
      <label>Target job description<textarea value={jd} onChange={e => setJd(e.target.value)} placeholder="Paste a job description (optional)" /></label>
      <button className="primary" disabled={loading} onClick={run}>{loading ? 'Analyzing…' : 'Run analysis'}</button>
      {error && <div className="error">{error}</div>}
    </div>
    {result && <div className="results">
      <div className="score-grid">
        <Score title="ATS compatibility" value={result.ats_score} />
        <Score title="Job match" value={result.match_score} />
        <Score title="Skill match" value={result.skill_match} />
      </div>
      <Card title="Strengths"><List items={result.strengths} /></Card>
      <Card title="Missing skills"><List items={result.missing_skills} /></Card>
      <Card title="Recommendations"><List items={result.suggestions} /></Card>
      <Card title="ATS breakdown"><Breakdown value={result.ats_breakdown} /></Card>
      <Card title="Bullet improvements"><div className="improvement-list">{result.improvements?.map((x: any, i: number) => <div key={i}><b>{x.original}</b><p>{x.suggestion}</p></div>)}</div></Card>
    </div>}
  </Page>
}

function Score({ title, value }: { title: string; value: number }) {
  return <div className="score-card"><strong>{value ?? '—'}<small>/100</small></strong><span>{title}</span></div>
}
function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return <article className="card"><h2>{title}</h2>{children}</article>
}
function List({ items }: { items?: string[] }) {
  return <ul>{(items || []).map((item, i) => <li key={i}>{item}</li>)}</ul>
}
function Breakdown({ value }: { value?: Record<string, number> }) {
  return <div>{Object.entries(value || {}).filter(([k]) => k !== 'overall').map(([k, v]) =>
    <div className="bar-row" key={k}><span>{k.replaceAll('_', ' ')}</span><div className="bar"><i style={{ width: `${v}%` }} /></div><b>{v}</b></div>)}</div>
}

function Assistant() {
  const [question, setQuestion] = React.useState('')
  const [messages, setMessages] = React.useState<{ role: string; text: string }[]>([])
  async function ask() {
    if (!question.trim() || !lastAnalysis?.resume_id) return
    const current = question; setMessages(m => [...m, { role: 'you', text: current }]); setQuestion('')
    const data = await postJson('/api/chat', { resume_id: lastAnalysis.resume_id, question: current })
    setMessages(m => [...m, { role: 'assistant', text: data.answer }])
  }
  return <Page title="Talk to Resume" subtitle="Answers are grounded in the uploaded resume and saved analysis.">
    <div className="assistant-layout">
      <Card title="Suggested questions"><div className="suggestions">
        {['What are my strongest skills?', 'What weaknesses should I improve?', 'Which projects should I highlight?', 'What skills am I missing?']
          .map(q => <button key={q} onClick={() => setQuestion(q)}>{q}</button>)}
      </div></Card>
      <div className="chat-panel"><div className="messages">
        {!lastAnalysis && <p className="empty">Analyze a resume first to enable resume-aware answers.</p>}
        {messages.map((m, i) => <div className={`message ${m.role}`} key={i}>{m.text}</div>)}
      </div><div className="chat-input"><input value={question} onChange={e => setQuestion(e.target.value)} onKeyDown={e => e.key === 'Enter' && ask()} placeholder="Ask about your resume…" /><button className="primary" onClick={ask}>Send</button></div></div>
    </div>
  </Page>
}

function Dashboard() {
  const historyPromise = fetch('/api/history').then(r => r.json())
  const [history, setHistory] = React.useState<any>(null)
  React.useEffect(() => { historyPromise.then(setHistory) }, [])
  const stats = history?.stats
  return <Page title="Dashboard" subtitle="Local analysis activity and score trends.">
    <div className="metric-grid">
      <div className="metric-card"><strong>{stats?.count ?? 0}</strong><span>Saved analyses</span></div>
      <div className="metric-card"><strong>{stats?.avg_ats ?? '—'}</strong><span>Average ATS score</span></div>
      <div className="metric-card"><strong>{stats?.avg_match ?? '—'}</strong><span>Average job match</span></div>
    </div>
    {lastAnalysis && <div className="score-grid"><Score title="Latest ATS" value={lastAnalysis.ats_score} /><Score title="Latest match" value={lastAnalysis.match_score} /></div>}
  </Page>
}

function Jobs() {
  const [data, setData] = React.useState<any>(null)
  React.useEffect(() => { if (lastAnalysis?.resume_id) fetch(`/api/jobs/${lastAnalysis.resume_id}`).then(r => r.json()).then(setData) }, [])
  return <Page title="Job Recommendations" subtitle="Sample role profiles are clearly separated from live listings.">
    {!data ? <div className="empty">Analyze a resume first.</div> : <>
      <div className="notice">{data.notice}</div>
      <div className="card-grid">{data.profiles.map((job: any) => <Card title={job['Job Role']} key={job['Job Role']}><Score title="match" value={job.Match} /><p><b>Required:</b> {job['Required Skills']}</p></Card>)}</div>
    </>}
  </Page>
}

function Roadmap() {
  const [data, setData] = React.useState<any>(null)
  React.useEffect(() => { if (lastAnalysis?.resume_id) fetch(`/api/roadmap/${lastAnalysis.resume_id}`).then(r => r.json()).then(setData) }, [])
  return <Page title="Skill Roadmap" subtitle="Learning phases are ordered from the actual gaps in your target job.">
    {!data ? <div className="empty">Analyze against a job description first.</div> : data.phases.map((phase: any) => <Card title={phase.title} key={phase.title}>
      {phase.steps.map((step: any) => <div className="roadmap-step" key={step.skill}><h3>{step.skill}</h3><p>{step.why}</p><ul>{step.what_to_learn.map((x: string) => <li key={x}>{x}</li>)}</ul>{step.resource && <a href={step.resource.url} target="_blank" rel="noreferrer">{step.resource.name}</a>}<p className="practice"><b>Practice:</b> {step.practice_idea}</p></div>)}
    </Card>)}
  </Page>
}

function Interview() {
  const [questions, setQuestions] = React.useState<any[]>([])
  const [index, setIndex] = React.useState(0)
  const [answer, setAnswer] = React.useState('')
  const [feedback, setFeedback] = React.useState<any>(null)
  const [role, setRole] = React.useState('AIML Engineer – Artificial Intelligence and Machine Learning')
  async function start() {
    if (!lastAnalysis?.resume_id) return
    const data = await postJson('/api/interview/questions', { resume_id: lastAnalysis.resume_id, role, categories: ['Technical', 'HR', 'Project', 'Experience'], per_category: 2 })
    setQuestions(data.questions); setIndex(0); setAnswer(''); setFeedback(null)
  }
  async function submit() {
    const data = await postJson('/api/interview/evaluate', { question: questions[index], answer }); setFeedback(data)
  }
  return <Page title="Mock Interview" subtitle="Practice feedback is heuristic and never a real hiring prediction.">
    <div className="panel"><label>Role<select value={role} onChange={e => setRole(e.target.value)}>{['AIML Engineer – Artificial Intelligence and Machine Learning','Machine Learning Engineer','Python Developer','Data Analyst','Full Stack Developer','Cybersecurity Analyst','Backend Developer','Cloud Engineer','General / Fresher'].map(r => <option key={r}>{r}</option>)}</select></label><button className="primary" onClick={start}>Start interview</button></div>
    {questions[index] && <Card title={`Question ${index + 1} of ${questions.length} · ${questions[index].category}`}>
      <h3>{questions[index].question}</h3><textarea value={answer} onChange={e => setAnswer(e.target.value)} /><button className="primary" onClick={submit}>Evaluate answer</button>
      {feedback && <div className="feedback"><strong>Score: {feedback.score}/100</strong><h4>Strengths</h4><List items={feedback.strengths} /><h4>Improvements</h4><List items={feedback.improvements} /></div>}
      <div className="button-row"><button disabled={index === 0} onClick={() => { setIndex(index - 1); setFeedback(null); setAnswer('') }}>Previous</button><button disabled={index === questions.length - 1} onClick={() => { setIndex(index + 1); setFeedback(null); setAnswer('') }}>Next</button></div>
    </Card>}
  </Page>
}

function Recruiter() {
  const [files, setFiles] = React.useState<File[]>([])
  const [jd, setJd] = React.useState('')
  const [rows, setRows] = React.useState<any[]>([])
  async function rank() {
    const form = new FormData(); form.append('job_description', jd); files.forEach(f => form.append('files', f))
    const response = await fetch('/api/recruiter/rank', { method: 'POST', body: form })
    if (response.ok) setRows((await response.json()).candidates)
  }
  return <Page title="Recruiter Workspace" subtitle="Rank resumes only for the skills and job requirements supplied.">
    <div className="panel"><label>Resumes<input type="file" multiple accept=".pdf,.docx,.txt" onChange={e => setFiles(Array.from(e.target.files || []))} /></label><label>Job description<textarea value={jd} onChange={e => setJd(e.target.value)} /></label><button className="primary" onClick={rank}>Rank candidates</button></div>
    {rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Job match</th><th>ATS</th><th>Skill match</th><th>Missing skills</th></tr></thead><tbody>{rows.map((r, i) => <tr key={i}><td>{r.candidate}</td><td>{r.match_score ?? 'Error'}</td><td>{r.ats_score ?? '—'}</td><td>{r.skill_match ?? '—'}</td><td>{r.missing_skills?.join(', ') || '—'}</td></tr>)}</tbody></table></div>}
  </Page>
}

function Builder() {
  const [doc, setDoc] = React.useState<any>(null)
  const [template, setTemplate] = React.useState('Classic')
  const [preview, setPreview] = React.useState('')
  React.useEffect(() => {
    if (!lastAnalysis?.resume_id) return
    fetch(`/api/builder/from-resume/${lastAnalysis.resume_id}`, { method: 'POST' }).then(r => r.json()).then(setDoc)
  }, [])
  async function refreshPreview() {
    const data = await postJson('/api/builder/preview', { document: doc, template })
    setPreview(data.html)
  }
  async function download(format: 'pdf' | 'docx') {
    const response = await fetch(`/api/builder/export/${format}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document: doc, template }) })
    if (!response.ok) return
    const blob = await response.blob(); const url = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = url; a.download = `ResumeLens.${format}`; a.click(); URL.revokeObjectURL(url)
  }
  if (!doc) return <Page title="Resume Builder" subtitle="Upload and analyze a resume to pre-fill the editor."><div className="empty">No resume loaded.</div></Page>
  return <Page title="Resume Builder" subtitle="Edit only information you have supplied; exports preserve your text.">
    <div className="builder-layout"><div className="editor panel">
      <label>Name<input value={doc.name || ''} onChange={e => setDoc({...doc, name: e.target.value})} /></label>
      <label>Email<input value={doc.email || ''} onChange={e => setDoc({...doc, email: e.target.value})} /></label>
      <label>Phone<input value={doc.phone || ''} onChange={e => setDoc({...doc, phone: e.target.value})} /></label>
      <label>Summary<textarea value={doc.summary || ''} onChange={e => setDoc({...doc, summary: e.target.value})} /></label>
      <label>Skills<textarea value={(doc.skills || []).join(', ')} onChange={e => setDoc({...doc, skills: e.target.value.split(',').map((x: string) => x.trim()).filter(Boolean)})} /></label>
      <label>Template<select value={template} onChange={e => setTemplate(e.target.value)}><option>Classic</option><option>Modern</option></select></label>
      <div className="button-row"><button className="primary" onClick={refreshPreview}>Preview</button><button onClick={() => download('pdf')}>Export PDF</button><button onClick={() => download('docx')}>Export DOCX</button></div>
    </div><div className="resume-preview" dangerouslySetInnerHTML={{ __html: preview }} /></div>
  </Page>
}

function Compare() {
  const [a, setA] = React.useState<File | null>(null)
  const [b, setB] = React.useState<File | null>(null)
  const [jd, setJd] = React.useState('')
  const [result, setResult] = React.useState<any>(null)
  async function compare() {
    if (!a || !b) return
    async function one(file: File) {
      const form = new FormData(); form.append('file', file); form.append('job_description', jd)
      const r = await fetch('/api/analyze', { method: 'POST', body: form }); return r.json()
    }
    const [ra, rb] = await Promise.all([one(a), one(b)])
    setResult({
      metrics: [
        ['ATS Score', ra.ats_score, rb.ats_score, rb.ats_score - ra.ats_score],
        ['Job Match', ra.match_score, rb.match_score, rb.match_score - ra.match_score],
        ['Skill Match', ra.skill_match, rb.skill_match, rb.skill_match - ra.skill_match],
        ['Keyword Coverage', ra.keyword_score, rb.keyword_score, rb.keyword_score - ra.keyword_score],
      ],
      added: rb.matched_skills.filter((x: string) => !ra.matched_skills.includes(x)),
      removed: ra.matched_skills.filter((x: string) => !rb.matched_skills.includes(x)),
    })
  }
  return <Page title="Compare Versions" subtitle="Compare two resumes against the same target job.">
    <div className="panel"><label>Original<input type="file" accept=".pdf,.docx,.txt" onChange={e => setA(e.target.files?.[0] || null)} /></label><label>Revised<input type="file" accept=".pdf,.docx,.txt" onChange={e => setB(e.target.files?.[0] || null)} /></label><label>Job description<textarea value={jd} onChange={e => setJd(e.target.value)} /></label><button className="primary" onClick={compare}>Compare</button></div>
    {result && <div className="table-wrap"><table><thead><tr><th>Metric</th><th>Version A</th><th>Version B</th><th>Difference</th></tr></thead><tbody>{result.metrics.map((row: any[]) => <tr key={row[0]}>{row.map((v, i) => <td key={i}>{v}</td>)}</tr>)}</tbody></table><Card title="Matched skill changes"><p><b>Added:</b> {result.added.join(', ') || 'None'}</p><p><b>Removed:</b> {result.removed.join(', ') || 'None'}</p></Card></div>}
  </Page>
}

function History() {
  const [data, setData] = React.useState<any>(null)
  async function load() { setData(await fetch('/api/history').then(r => r.json())) }
  React.useEffect(() => { load() }, [])
  async function remove(id: number) { await fetch(`/api/history/${id}`, { method: 'DELETE' }); load() }
  async function clear() { await fetch('/api/history', { method: 'DELETE' }); load() }
  return <Page title="History" subtitle="Saved analyses are stored locally in SQLite.">
    <div className="button-row"><button onClick={clear}>Delete all</button></div>
    {data && <div className="table-wrap"><table><thead><tr><th>Date</th><th>Candidate</th><th>File</th><th>Match</th><th>ATS</th><th></th></tr></thead><tbody>{data.items.map((r: any) => <tr key={r.ID}><td>{r['Analyzed At']}</td><td>{r.Candidate}</td><td>{r.File}</td><td>{r['Match Score']}</td><td>{r['ATS Score']}</td><td><button onClick={() => remove(r.ID)}>Delete</button></td></tr>)}</tbody></table></div>}
  </Page>
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><BrowserRouter><Shell /></BrowserRouter></React.StrictMode>,
)
