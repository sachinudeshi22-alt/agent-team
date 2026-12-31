import '@fontsource-variable/instrument-sans';
import '@fontsource-variable/schibsted-grotesk';
import '@fontsource-variable/chivo-mono';
import './styles.css';
import { FolderGit2, Inbox as InboxIcon, Kanban, Moon, Plus, Sun, UsersRound } from 'lucide-react';
import { type FormEvent, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { SITE, ago, count, go, type Job, type Member, type Project, send, span, type State, useNow, usePoll, useUrl } from './data';
import { Detail, NEED } from './Detail';
import { A, Blank, Face, Meter, Rich, ROLES, Steps, Swatch } from './parts';

const DOING: Record<string, string> = { Ran: 'Running a command', Read: 'Reading a file', 'Searched for': 'Searching the code', Edited: 'Editing a file', Wrote: 'Writing a file' };

const PAGES = [['/inbox', 'Needs you', InboxIcon], ['/jobs', 'Tickets', Kanban], ['/team', 'Team', UsersRound], ['/projects', 'Projects', FolderGit2]] as const;
const when = (t: number) => (ago(t) === 'now' ? 'Just now' : /[mhd]$/.test(ago(t)) ? `${ago(t)} ago` : ago(t));

function TeamPage({ state, page }: { state: State; page: string }) {
  const live = state.jobs.find((j) => j.live), shown = live ?? state.jobs.find((j) => j.seconds > 0), now = useNow(!!live);
  const team = [...state.team].sort((a, b) => Number(!!b.working) - Number(!!a.working));
  return (
    <div className="page">
      <header><h1>{live ? live.now ? `${ROLES[live.now.role].name} is working` : 'Work is under way' : 'Nobody is working right now'}</h1></header>
      {shown && <section className="now-card"><div><p>{live ? 'Working on' : `Last worked on, ${when(shown.updated).toLowerCase()}`}</p><h2><A to={`${page}?job=${shown.key}`}>{shown.title}</A></h2></div><Steps job={shown} /></section>}
      <section className="group crew"><h2>Your team</h2><ul className="list">{team.map((m) => <MemberRow key={m.role} m={m} now={now} page={page} />)}</ul></section>
    </div>
  );
}

function MemberRow({ m, now, page }: { m: Member; now: number; page: string }) {
  const r = ROLES[m.role], w = m.working, to = w ?? m.last, act = w?.acts.at(-1);
  const body = (
    <>
      <span className="who"><Face role={m.role} /><b>{r.name}</b><small>{r.job}</small></span>
      {w ? <span className="did">Working on {w.title}<small>{(act?.verb && DOING[act.verb]) ?? act?.verb ?? 'Reading the task'}, {span(now - w.since)} so far</small></span>
        : m.last ? <span className="did">{m.last.state === 'failed' ? 'Did not finish' : 'Last worked on'} {m.last.title}</span> : <span className="did idle">Not needed yet</span>}
      <span className="when">{w ? <span className="tag live">Working</span> : m.last && when(m.last.at)}</span>
    </>
  );
  return <li>{to ? <A className="line" to={`${page}?job=${to.key}`}>{body}</A> : <div className="line">{body}</div>}</li>;
}

function InboxPage({ jobs, open, page }: { jobs: Job[]; open: string | null; page: string }) {
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.key !== 'j' && e.key !== 'k') || e.metaKey || e.ctrlKey || typing(e)) return;
      const rows = [...(list.current?.querySelectorAll('a') ?? [])], i = rows.indexOf(document.activeElement as HTMLAnchorElement);
      rows[Math.max(0, Math.min(rows.length - 1, i + (e.key === 'j' ? 1 : -1)))]?.focus();
    };
    addEventListener('keydown', key); return () => removeEventListener('keydown', key);
  }, []);
  const items = jobs.filter((j) => j.need);
  if (!items.length) return <Blank title="Nothing needs you">Questions, finished work and failed runs show up here.</Blank>;
  const groups = ([['Questions to answer', ['question'], 'Answer'], ['Problems to look at', ['failed', 'stopped', 'pr'], 'Open'], ['Finished work to review', ['review'], 'Review']] as const)
    .map(([name, kinds, verb]) => ({ name, verb, list: items.filter((j) => (kinds as readonly string[]).includes(j.need!.kind)) })).filter((g) => g.list.length);
  return <div className="page inbox" ref={list}><header><h1>{count(items.length, 'ticket')} {items.length === 1 ? 'needs' : 'need'} you</h1></header>{groups.map((g) => (
    <section className="group" key={g.name}><h2>{g.name}</h2><ul className="list">{g.list.map((j) => (
      <li key={j.key}><A className="line" to={`${page}?job=${j.key}`} aria-current={open === j.key || undefined}>
        <span className="what"><b>{j.title}</b><small>{why(j)}</small></span><span className="when">{when(j.updated)}</span><span className={`go ${j.need!.kind === 'review' ? '' : 'primary'}`}>{g.verb}</span>
      </A></li>))}</ul></section>))}</div>;
}

/** One plain sentence on what this ticket is waiting for. */
function why(j: Job) {
  if (j.need!.kind === 'question') return 'The product manager needs an answer before work starts.';
  if (j.need!.kind !== 'review') return `${NEED[j.need!.kind]}.`;
  return j.criteria && j.passed === j.criteria ? `Built and tested. ${j.criteria === 1 ? 'Its one requirement' : `All ${j.criteria} requirements`} passed.` : `Built. ${j.passed} of ${count(j.criteria, 'requirement')} passed.`;
}

function JobsPage({ jobs, open, page }: { jobs: Job[]; open: string | null; page: string }) {
  if (!jobs.length) return <Blank title="No tickets yet">Press New ticket to give the team its first one.</Blank>;
  const place = (j: Job) => (j.live ? 'Being worked on' : j.need ? 'Waiting on you' : j.column === 'queued' ? 'Not started' : j.column === 'done' ? 'Done' : 'Paused');
  return <div className="page tickets"><header><h1>{count(jobs.length, 'ticket')}</h1></header>{['Being worked on', 'Waiting on you', 'Paused', 'Not started', 'Done'].map((name) => {
    const mine = jobs.filter((j) => place(j) === name);
    return mine.length > 0 && <section className="group" key={name}><h2>{name}<span>{mine.length}</span></h2><ul className="list">{mine.map((j) => (
      <li key={j.key}><A to={`${page}?job=${j.key}`} className="line" aria-current={open === j.key || undefined}>
        <span className="what"><b>{j.title}</b><small>{j.project}</small></span><Meter job={j} /><span className="state"><Status job={j} /></span>
      </A></li>))}</ul></section>;
  })}</div>;
}

function Status({ job }: { job: Job }) {
  if (job.live) return <span className="tag live">{job.now ? `${ROLES[job.now.role].name} working` : 'Working'}</span>;
  if (job.need) return <span className={`tag ${job.need.kind}`}>{{ question: 'Answer needed', review: 'Ready to review', failed: 'Problem', stopped: 'Stopped', pr: 'Needs a fix' }[job.need.kind]}</span>;
  if (job.verdict) return <span className={`tag ${job.verdict.result === 'accepted' ? 'good' : 'bad'}`}>{job.verdict.result === 'accepted' ? 'Accepted' : 'Rejected'}</span>;
  return null;
}

function ProjectsPage({ projects, changed }: { projects: Project[]; changed: () => void }) {
  const [error, setError] = useState('');
  const decide = (project: string, id: number, what: string) => async () => { setError(''); try { await send('lesson', { project, id, do: what }); } catch (e) { setError((e as Error).message); } changed(); };
  return <div className="page projects"><header><h1>{count(projects.length, 'project')}</h1></header>{error && <p className="error" role="alert">{error}</p>}{projects.map((p) => (
    <section key={p.name}>
      <div><h2>{p.name}</h2><p className="hint">Tickets start with {p.prefix}</p></div>
      <dl><dt>Checked on every ticket</dt><dd>{p.checks.join(', ')}</dd><dt>Old bugs being watched</dt><dd>{p.kept || 'None yet. Proven bugs are added when you accept a ticket.'}</dd>
        <dt>Lessons</dt><dd>{p.lessons.filter((l) => l.status !== 'dropped').map((l) => (
          <div className="lesson" key={l.id}><p>{l.rule}</p><p className="hint">For the {l.role.replaceAll('_', ' ')}, from {l.ticket}. {l.evidence}</p>
            <div className="buttons">{l.status === 'proposed' && <button className="primary" onClick={decide(p.name, l.id, 'approve')}>Use this lesson</button>}<button onClick={decide(p.name, l.id, 'drop')}>{l.status === 'proposed' ? 'Ignore' : 'Stop using it'}</button></div></div>))}
          {!p.lessons.some((l) => l.status !== 'dropped') && 'None yet. The coach suggests one when a ticket had to be fixed, and you decide.'}</dd></dl>
      <details className="more"><summary>What the team knows about the code</summary><p><Rich>{p.about}</Rich></p></details>
    </section>))}</div>;
}

function NewTicket({ projects, close }: { projects: Project[]; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), [error, setError] = useState('');
  useEffect(() => { ref.current?.showModal(); }, []);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); setError('');
    try { const { key } = await send('ticket', Object.fromEntries(new FormData(e.currentTarget))); close(); go(`/jobs?job=${key}`); } catch (x) { setError((x as Error).message); }
  };
  return (
    <dialog ref={ref} onClose={close} aria-labelledby="new-title"><form onSubmit={submit}>
      <h2 id="new-title">New ticket</h2>
      <label>Project<select name="project">{projects.map((p) => <option key={p.name}>{p.name}</option>)}</select></label>
      <label>Title<input name="title" maxLength={200} required autoFocus /></label>
      <label>What should people be able to do, and what should happen?<textarea name="description" rows={7} required /></label>
      <p className="hint">The team only builds what you write here. Nothing starts until you press Start work on the ticket.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="buttons"><button className="primary">Create ticket</button><button type="button" onClick={close}>Cancel</button></div>
    </form></dialog>
  );
}

const typing = (e: KeyboardEvent) => e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
const saved = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const save = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

function LiveStatus({ job, page }: { job: Job | undefined; page: string }) {
  const now = useNow(!!job);
  if (!job) return null;
  return <A className="status" to={`${page}?job=${job.key}`}>{job.now && <Swatch role={job.now.role} />}<span>{job.now ? `${ROLES[job.now.role].name} is working, ${span(now - job.now.since)}` : 'Running checks'}</span></A>;
}

function App() {
  const url = new URL(useUrl(), location.origin), page = PAGES.some(([p]) => p === url.pathname) ? url.pathname : '/inbox';
  const { data: state, error, reload } = usePoll<State>('/api/state', 1500);
  const [adding, setAdding] = useState(false);
  const [dark, setDark] = useState(() => (saved('theme') ?? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark')) === 'dark');
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light'; }, [dark]);
  const open = url.searchParams.get('job'), turn = url.searchParams.get('turn'), full = url.searchParams.has('full'), waiting = state?.jobs.filter((j) => j.need).length ?? 0;
  const name = PAGES.find(([p]) => p === page)![1];
  useEffect(() => { document.title = `${waiting ? `(${waiting}) ` : ''}${name}, Agent Team`; }, [name, waiting]);
  return (
    <div className="shell">
      <div className="top">
        <div className="brand">Agent Team</div>
        <nav aria-label="Main">{PAGES.map(([to, label, Icon]) => <A key={to} to={to} aria-current={page === to ? 'page' : undefined}><Icon aria-hidden /><span>{label}</span>{to === '/inbox' && waiting > 0 && <em aria-label={`${waiting} tickets`}>{waiting}</em>}</A>)}</nav>
        <div className="end"><LiveStatus job={state?.jobs.find((j) => j.live)} page={page} />
          <button className="icon" aria-label={dark ? 'Use light colors' : 'Use dark colors'} onClick={() => { save('theme', dark ? 'light' : 'dark'); setDark(!dark); }}>{dark ? <Sun /> : <Moon />}</button>
          {!SITE && <button className="primary" aria-label="New ticket" onClick={() => setAdding(true)} disabled={!state?.projects.length}><Plus aria-hidden /><span>New ticket</span></button>}</div>
      </div>
      <main>
        {SITE && <p className="recorded">A recorded run. Look at anything you like; nothing can be changed here. <a href="../">About Agent Team</a></p>}
        {error && <p className="lost" role="alert">{error}</p>}
        <div className={`split ${open ? 'open' : ''} ${full ? 'full' : ''}`}>
          <div className="view">{!state ? !error && <p className="hint pad">Loading.</p> : page === '/team' ? <TeamPage state={state} page={page} /> : page === '/inbox' ? <InboxPage jobs={state.jobs} open={open} page={page} /> : page === '/jobs' ? <JobsPage jobs={state.jobs} open={open} page={page} /> : <ProjectsPage projects={state.projects} changed={reload} />}</div>
          {open && <Detail key={open} jobKey={open} live={!!state?.jobs.find((j) => j.key === open)?.live} page={page} turn={turn === null ? null : Number(turn)} full={full} changed={reload} />}
        </div>
      </main>
      {adding && state && <NewTicket projects={state.projects} close={() => setAdding(false)} />}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
