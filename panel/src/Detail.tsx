import { ExternalLink, Maximize2, Minimize2, X } from 'lucide-react';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import { file, SITE, ago, type Changes, clock, count, go, type JobDetail, type Mark, money, send, span, type Turn, useNow, usePoll } from './data';
import { ActLine, Rich, ROLES, Steps, Swatch } from './parts';

export const NEED = { question: 'Question for you', review: 'Ready for your review', failed: 'Something went wrong', stopped: 'Stopped', pr: 'Your pull request needs work' } as const;
const RESULT = { pass: 'Passed', fail: 'Failed', untestable: 'Could not test' } as const;
const COST = 'Uses your own plan.';

function Ask({ label, button, onSend, onCancel, hint }: { label: string; button: string; hint?: string; onSend: (t: string) => Promise<unknown>; onCancel?: () => void }) {
  const [text, setText] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const submit = async (e: FormEvent) => { e.preventDefault(); setBusy(true); setError(''); try { await onSend(text); setText(''); onCancel?.(); } catch (x) { setError((x as Error).message); } setBusy(false); };
  return (
    <form className="ask" onSubmit={submit}>
      <label>{label}<textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} autoFocus={!!onCancel} /></label>
      {hint && <p className="hint">{hint}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="buttons"><button className="primary" disabled={busy || !text.trim()}>{busy ? 'Starting…' : button}</button>{onCancel && <button type="button" onClick={onCancel}>Cancel</button>}</div>
    </form>
  );
}

type Choice = { ask: string; more: string; options: string[]; pick: string; risk: string };
/** The product manager's questions as choices. Null when the text is not in that shape, so it is shown as written. */
function choices(text: string): Choice[] | null {
  const parts = text.split(/^\d+\. /m).slice(1), out: Choice[] = [];
  for (const x of parts) {
    const m = /^([\s\S]*?)\n\s*Options: (.*)\n\s*Suggested: (.*)\n\s*If we guess wrong: (.*)\s*$/.exec(x);
    const options = m?.[2].split(' / ').map((o) => o.trim()), pick = m?.[3].trim();
    if (!m || !options || !pick || !options.includes(pick)) return null;
    const q = m[1].trim(), end = q.lastIndexOf('?');
    const start = end < 0 ? 0 : Math.max(q.lastIndexOf('. ', end), q.lastIndexOf('? ', end - 1)) + 1;
    const ask = end < 0 ? q : q.slice(start, end + 1).trim();
    out.push({ ask, more: end < 0 ? '' : `${q.slice(0, start)} ${q.slice(end + 1)}`.trim(), options, pick, risk: m[4].trim().replace(/\.$/, '') });
  }
  return out.length ? out : null;
}

function Questions({ list, onSend }: { list: Choice[]; onSend: (t: string) => Promise<unknown> }) {
  const [picked, setPicked] = useState<Record<number, string>>({}), [note, setNote] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const ready = list.every((_, i) => picked[i]) || !!note.trim();
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError('');
    const text = [...list.map((q, i) => picked[i] && `${i + 1}. ${q.ask}\n   ${picked[i]}`), note.trim()].filter(Boolean).join('\n');
    try { await onSend(text); } catch (x) { setError((x as Error).message); } setBusy(false);
  };
  return (
    <form className="choices" onSubmit={submit}>
      {list.map((q, i) => (
        <fieldset key={i}>
          <legend>{q.more && <small className="before">{q.more}</small>}{q.ask}<small>A wrong guess could mean {q.risk}.</small></legend>
          {q.options.map((o) => <label key={o} className="choice"><input type="radio" name={`q${i}`} checked={picked[i] === o} onChange={() => setPicked((x) => ({ ...x, [i]: o }))} /><span><span>{o[0].toUpperCase() + o.slice(1)}</span>{o === q.pick && <span className="tag">Suggested</span>}</span></label>)}
        </fieldset>))}
      <label>Anything to add? (optional)<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="buttons"><button className="primary" disabled={busy || !ready}>{busy ? 'Starting…' : 'Send answers and continue'}</button><span className="hint">{COST}</span></div>
    </form>
  );
}

function Actions({ job, refresh }: { job: JobDetail; refresh: () => void }) {
  const [asking, setAsking] = useState(false), [busy, setBusy] = useState(''), [error, setError] = useState('');
  const run = (action: string) => async () => { setBusy(action); setError(''); try { await send(action, { key: job.key }); } catch (e) { setError((e as Error).message); } setBusy(''); refresh(); };
  const say = (action: string) => async (text: string) => { await send(action, { key: job.key, text }); refresh(); };
  const problem = error && <p className="error" role="alert">{error}</p>;
  if (SITE) return job.column === 'queued' ? <div className="need plain"><p>{job.description}</p></div> : null;
  if (job.live) return <div className="buttons"><button onClick={run('stop')} disabled={!!busy}>{busy ? 'Stopping…' : 'Stop this run'}</button>{problem}</div>;
  if (job.column === 'queued') return <div className="need plain"><p>{job.description}</p><div className="buttons"><button className="primary" onClick={run('run')} disabled={!!busy}>{busy ? 'Starting…' : 'Start work'}</button></div><p className="hint">{COST}</p>{problem}</div>;
  if (asking) return <div className="need"><Ask label="What should change?" button="Send back to the team" hint={`${COST} QA proves the problem first where a script can, then the team fixes it.`} onSend={say('revise')} onCancel={() => setAsking(false)} /></div>;
  if (job.verdict) return <div className="need plain"><p>{job.verdict.result === 'accepted' ? 'You accepted this.' : 'You rejected this.'}{job.verdict.why && ` ${job.verdict.why}`}</p><div className="buttons"><button onClick={() => setAsking(true)}>Ask for changes</button></div></div>;
  if (!job.need) return null;
  const kind = job.need.kind, asked = kind === 'question' && job.source === 'file' ? choices(job.need.text) : null;
  if (kind === 'pr') return <div className="need stopped"><h3>{NEED.pr}</h3><p>{job.need.text}</p><div className="buttons"><button className="primary" onClick={run('fix')} disabled={!!busy}>{busy ? 'Starting…' : 'Have the team fix it'}</button></div><p className="hint">{COST}</p>{problem}</div>;
  return (
    <div className={`need ${kind}`}>
      <h3>{asked ? `${count(asked.length, 'question')} before work starts` : NEED[kind]}</h3>
      {asked ? <Questions list={asked} onSend={say('answer')} /> : <p>{job.need.text}</p>}
      {job.judge.length > 0 && kind === 'review' && <><p>Only you can judge:</p><ul>{job.judge.map((x) => <li key={x}>{x}</li>)}</ul></>}
      {kind === 'question' && !asked && job.source === 'file' && <Ask label="Your answer" button="Answer and continue" hint={COST} onSend={say('answer')} />}
      {kind === 'review' && <div className="buttons"><button className="primary" onClick={run('accept')} disabled={!!busy}>{busy ? 'Saving…' : 'Accept'}</button><button onClick={() => setAsking(true)}>Ask for changes</button></div>}
      {(kind === 'failed' || kind === 'stopped' || (kind === 'question' && job.source === 'jira')) && <div className="buttons"><button className="primary" onClick={run('run')} disabled={!!busy}>{busy ? 'Starting…' : 'Continue'}</button></div>}
      {problem}
    </div>
  );
}

/** Putting work on GitHub is always the owner's click, after seeing where it goes and who can see it. */
function Publish({ job, refresh }: { job: JobDetail; refresh: () => void }) {
  const [ask, setAsk] = useState<{ repo: string; visibility: string } | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const w = job.watch;
  if (SITE || job.live || job.column === 'queued' || (job.need && job.need.kind !== 'review' && job.need.kind !== 'pr')) return null;
  const open = async () => { setBusy(true); setError(''); try { const r = await fetch(`/api/jobs/${job.key}/repo`), d = await r.json(); if (!r.ok) throw new Error(d.error); setAsk(d); } catch (e) { setError((e as Error).message); } setBusy(false); };
  const yes = async () => { setBusy(true); setError(''); try { await send('publish', { key: job.key, ...ask }); setAsk(null); } catch (e) { setError((e as Error).message); } setBusy(false); refresh(); };
  const word = job.pr ? 'Update the pull request' : 'Open a pull request';
  return (
    <div className="publish">
      {w?.state === 'OPEN' && <p>{w.failing.length ? `${count(w.failing.length, 'GitHub check')} failed` : w.waiting ? 'GitHub checks are running' : w.passing ? 'All GitHub checks passed' : 'Open on GitHub. This repository has no checks of its own'}. Looked {ago(w.at) === 'now' ? 'just now' : `${ago(w.at)} ago`}. Merging is up to you, on GitHub.</p>}
      {w?.state === 'MERGED' && <p>Merged.</p>}
      {!job.repo && !job.pr && <p>This project is not connected to a GitHub repository yet, so the work stays on this Mac.</p>}
      {job.repo && job.unpublished && (!w || w.state === 'OPEN') && (ask
        ? <div className="need plain"><p>This sends the code{job.requirements.some((r) => r.shot) && ' and screenshots'} to {ask.repo}. {ask.visibility === 'public' ? 'Anyone on the internet can see it.' : `The repository is ${ask.visibility}.`}</p><div className="buttons"><button className="primary" onClick={yes} disabled={busy}>{busy ? 'Sending…' : word}</button><button onClick={() => setAsk(null)} disabled={busy}>Cancel</button></div></div>
        : <div className="buttons"><button onClick={open} disabled={busy}>{busy ? 'Checking…' : word}</button></div>)}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

function TurnCard({ turn, open, onToggle, now, recorded }: { turn: Turn; open: boolean; onToggle: () => void; now: number; recorded: boolean }) {
  const working = turn.state === 'working', list = useRef<HTMLDivElement>(null);
  useEffect(() => { if (working && list.current) list.current.scrollTop = list.current.scrollHeight; }, [turn.acts.length, working]);
  return (
    <section className={`turn ${turn.state}`} id={`turn-${turn.n}`}>
      <button type="button" className="head" aria-expanded={open} onClick={onToggle}>
        <Swatch role={turn.role} />
        <b>{ROLES[turn.role].name}</b>
        <span className="meta">{working ? `Working, ${span(now - (turn.start ?? now))}` : turn.state === 'failed' ? 'Did not finish' : span(turn.seconds ?? 0)}</span>
      </button>
      {turn.summary && <p className={`summary ${open ? '' : 'clip'}`}><Rich>{turn.summary}</Rich></p>}
      {open && (turn.acts.length ? <div className="acts" ref={list}>{turn.acts.map((a, i) => <div key={i} className="step"><time>{clock(a.t)}</time><ActLine act={a} /></div>)}</div>
        : <p className="hint">{working ? 'Reading the task.' : recorded ? 'No steps were recorded.' : 'This turn ran before the control room existed, so only its result was saved.'}</p>)}
    </section>
  );
}

function MarkLine({ m, first }: { m: Mark; first: boolean }) {
  if (m.kind === 'checks') return <p className="mark"><time>{clock(m.t)}</time>Checks: {m.results!.map((c) => <span key={c.name} className={c.ok ? 'good' : 'bad'}>{c.name} {c.ok ? 'passed' : 'failed'}</span>)}</p>;
  if (m.kind === 'sent_back') return <details className="mark warn"><summary><time>{clock(m.t)}</time>Sent back for round {m.round}</summary><pre>{m.text}</pre></details>;
  if (m.kind === 'run_start') return m.words ? <p className="mark warn"><time>{clock(m.t)}</time>You asked for changes: {m.words}</p> : <p className="mark"><time>{clock(m.t)}</time>{first ? 'Work started' : 'Work continued'}</p>;
  if (m.kind === 'stopped') return <p className="mark warn"><time>{clock(m.t)}</time>Stopped</p>;
  if (m.kind === 'finished') return <p className="mark"><time>{clock(m.t)}</time>Handed to you</p>;
  return null;
}

function Activity({ job, pick }: { job: JobDetail; pick: number | null }) {
  const now = useNow(job.live), last = job.turns.at(-1)?.n;
  const [open, setOpen] = useState<Record<number, boolean>>({});
  const isOpen = (n: number) => open[n] ?? (n === pick || (job.live && n === last));
  const show = (n: number) => { setOpen((o) => ({ ...o, [n]: true })); requestAnimationFrame(() => document.getElementById(`turn-${n}`)?.scrollIntoView({ block: 'nearest' })); };
  useEffect(() => { if (pick !== null) show(pick); }, [pick]);
  const items = [...job.turns.map((t) => ({ t: t.start ?? 0, turn: t, mark: null as Mark | null })), ...job.marks.filter((m) => m.kind !== 'stage').map((m) => ({ t: m.t, turn: null as Turn | null, mark: m }))].sort((a, b) => a.t - b.t);
  if (!items.length) return <p className="hint pad">{job.live ? 'Checking that the app is healthy before anyone starts.' : 'Nothing has happened yet.'}</p>;
  return (
    <>
      <div className="turns">{items.map((x) => x.turn ? <TurnCard key={`t${x.turn.n}`} turn={x.turn} now={now} recorded={job.recorded} open={isOpen(x.turn.n)} onToggle={() => setOpen((o) => ({ ...o, [x.turn!.n]: !isOpen(x.turn!.n) }))} /> : <MarkLine key={`m${x.mark!.t}${x.mark!.kind}`} m={x.mark!} first={x.mark === job.marks.find((m) => m.kind === 'run_start')} />)}</div>
      {job.seconds > 0 && <p className="hint pad">{span(job.seconds)} of work in total.{job.cost > 0 && ` Worth about ${money(job.cost)} at API prices, already covered by your plan.`}</p>}
    </>
  );
}

function Result({ job }: { job: JobDetail }) {
  const list = (title: string, xs: string[]) => xs.length > 0 && <section className="pad"><h3>{title}</h3><ul>{xs.map((x) => <li key={x}><Rich>{x}</Rich></li>)}</ul></section>;
  return (
    <>
      {job.summary && <p className="pad"><Rich>{job.summary}</Rich></p>}
      {!job.requirements.length && <p className="hint pad">Requirements appear here once the product manager has written them.</p>}
      <ol className="reqs">{job.requirements.map((r) => (
        <li key={r.id}>
          <p><b>{r.text}</b></p>
          <span className={`tag ${r.result === 'pass' ? 'good' : r.result === 'fail' ? 'bad' : ''}`}>{r.result ? RESULT[r.result] : 'Not tested yet'}</span>
          <details className="more"><summary>How it was checked</summary><p>{r.evidence ? <Rich>{r.evidence}</Rich> : 'Not checked yet.'}</p><p>From your ticket: “{r.quote}”</p></details>
          {r.shot && <a href={file(`/api/shots/${job.key}/${r.shot}`)} target="_blank" rel="noreferrer"><img loading="lazy" src={file(`/api/shots/${job.key}/${r.shot}`)} alt={`Screenshot showing: ${r.text}`} /></a>}
        </li>))}</ol>
      {job.checks.length > 0 && <section className="pad"><h3>Checks</h3><p className="chips">{job.checks.map((c) => <span key={c.name} className={c.ok ? 'good' : 'bad'}>{c.name} {c.ok ? 'passed' : 'failed'}</span>)}</p></section>}
      {job.bugList.length > 0 && <section className="pad"><h3>Bugs proven with a script</h3>{job.cause && <p>Likely cause: <Rich>{job.cause}</Rich></p>}<ul>{job.bugList.map((b) => <li key={b.title}><b>{b.title}</b> {b.fixed ? <span className="good">Fixed</span> : <span className="bad">Not fixed yet</span>}<br />{b.expected}</li>)}</ul></section>}
      {list('Changes you asked for', job.owner)}
      {list('Assumptions to confirm', job.assumptions)}
      {job.notes.length > 0 && <details className="more pad"><summary>{count(job.notes.length, 'technical note')} for engineers</summary><ul>{job.notes.map((x) => <li key={x}><Rich>{x}</Rich></li>)}</ul></details>}
    </>
  );
}

function Code({ job }: { job: JobDetail }) {
  const { data, error } = usePoll<Changes>(`/api/jobs/${job.key}/changes`, job.live ? 5000 : 0);
  if (error) return <p className="error pad">{error}</p>;
  if (!data) return <p className="hint pad">Loading the code changes.</p>;
  if (!data.files.length) return <p className="hint pad">{job.live ? 'Changes appear here once the team finishes and saves them.' : 'No code has been saved for this ticket.'}</p>;
  return <div className="files">{data.files.map((f, i) => (
    <details key={f.path} open={i === 0 && data.files.length < 4}>
      <summary><code>{f.path}</code><span className="good">+{f.added}</span><span className="bad">−{f.removed}</span></summary>
      <pre>{f.patch ? f.patch.split('\n').map((l, n) => <span key={n} className={l[0] === '+' ? 'plus' : l[0] === '-' ? 'minus' : l.startsWith('@@') ? 'at' : ''}>{l || ' '}{'\n'}</span>) : 'Nothing to show for this file.'}</pre>
    </details>))}</div>;
}

const TABS = ['Result', 'Activity', 'Code'] as const;

export function Detail({ jobKey, live, page, turn, full, changed }: { jobKey: string; live: boolean; page: string; turn: number | null; full: boolean; changed: () => void }) {
  const { data: job, error, reload } = usePoll<JobDetail>(`/api/jobs/${jobKey}`, live ? 1200 : 4000);
  const [tab, setTab] = useState<(typeof TABS)[number] | null>(turn !== null ? 'Activity' : null);
  useEffect(() => { if (turn !== null) setTab('Activity'); }, [turn]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape' && !(e.target instanceof HTMLTextAreaElement) && !document.querySelector('dialog[open]')) go(page); };
    addEventListener('keydown', key); return () => removeEventListener('keydown', key);
  }, [page]);
  const at = tab ?? (job && !job.live && job.tested ? 'Result' : 'Activity');
  const url = `${page}?job=${jobKey}`;
  return (
    <aside className={`detail ${full ? 'full' : ''}`} aria-label={`${jobKey} details`}>
      <div className="scroll"><div className="inner">
        <header>
          <div className="bar"><span>{jobKey}</span><span>
            <button className="icon wide" onClick={() => go(full ? url : `${url}&full=1`)} aria-label={full ? 'Show as side panel' : 'Fill the page'}>{full ? <Minimize2 /> : <Maximize2 />}</button>
            <button className="icon" onClick={() => go(page)} aria-label="Close"><X /></button></span></div>
          {job ? <>
            <h2>{job.title}</h2>
            <p className="facts"><span>{job.project}</span>{job.criteria > 0 && <span>{job.tested ? `${job.passed} of ${count(job.criteria, 'requirement')} passed` : count(job.criteria, 'requirement')}</span>}
              {job.pr && <a href={job.pr} target="_blank" rel="noreferrer">Pull request <ExternalLink aria-hidden /></a>}</p>
            <Steps job={job} />
            <Actions key={job.key + job.column} job={job} refresh={() => { void reload(); changed(); }} />
            <Publish job={job} refresh={() => { void reload(); changed(); }} />
          </> : <p className={error ? 'error' : 'hint'}>{error || 'Loading.'}</p>}
        </header>
        {job && job.column !== 'queued' && <>
          <div className="tabs" role="tablist">{TABS.map((t) => <button key={t} role="tab" aria-selected={t === at} onClick={() => setTab(t)}>{t}</button>)}</div>
          <div role="tabpanel" aria-label={at}>{at === 'Activity' ? <Activity job={job} pick={turn} /> : at === 'Result' ? <Result job={job} /> : <Code job={job} />}</div>
        </>}
      </div></div>
    </aside>
  );
}
