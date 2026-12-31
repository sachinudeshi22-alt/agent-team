import { ClipboardList, Database, DraftingCompass, Eye, FlaskConical, GraduationCap, type LucideIcon, Paintbrush, Wrench } from 'lucide-react';
import type { MouseEvent, ReactNode } from 'react';
import { type Act, SITE, go, type Job, type Role } from './data';

export const ROLES: Record<Role, { name: string; job: string; icon: LucideIcon }> = {
  product_manager: { name: 'Product manager', job: 'Turns a ticket into requirements', icon: ClipboardList },
  architect: { name: 'Architect', job: 'Designs bigger changes before code', icon: DraftingCompass },
  backend: { name: 'Backend', job: 'Builds servers, scripts and data', icon: Database },
  frontend: { name: 'Frontend', job: 'Builds what people see', icon: Paintbrush },
  engineer: { name: 'Engineer', job: 'Handles small tickets alone', icon: Wrench },
  qa: { name: 'QA tester', job: 'Uses the app and proves bugs', icon: FlaskConical },
  reviewer: { name: 'Reviewer', job: 'Reads the code for real defects', icon: Eye },
  coach: { name: 'Coach', job: 'Suggests lessons after fixes', icon: GraduationCap },
};

/** Agents write light Markdown. Show its bold and code, and nothing else. */
export function Rich({ children }: { children: string }) {
  return <>{children.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((x, i) => (i % 2 ? x[0] === '`' ? <code key={i}>{x.slice(1, -1)}</code> : <b key={i}>{x.slice(2, -2)}</b> : x))}</>;
}

/** The agent's line colour. Its name always stands beside it. */
export function Swatch({ role }: { role: Role }) { return <span className="swatch" data-role={role} aria-hidden />; }

/** The agent's picture: its icon on its own tint. */
export function Face({ role }: { role: Role }) { const Icon = ROLES[role].icon; return <span className="face" data-role={role} aria-hidden><Icon /></span>; }

export const STEPS = [
  { id: 'triage', name: 'Triage', does: 'Understand the ask' }, { id: 'investigate', name: 'Investigate', does: 'Find the cause' }, { id: 'implement', name: 'Implement', does: 'Write the code' },
  { id: 'verify', name: 'Verify', does: 'Test it' }, { id: 'pr', name: 'Pull request', does: 'Hand it over' },
];
const SAID = { done: 'done', now: 'happening now', you: 'waiting on you', skipped: 'not needed', todo: 'not started' };

/** The five steps every ticket goes through, and where this one is. */
export function Steps({ job }: { job: Job }) {
  const detail = (id: string, s: string) => {
    if (s === 'skipped') return 'Not needed';
    if (id === 'triage' && job.kind) return job.kind === 'bug' ? 'Bug' : 'Feature';
    if (s === 'you') return id === 'pr' ? (job.pr ? 'Open' : 'Ready to open') : 'Needs you';
    if (id === 'implement' && job.round > 1) return `Round ${job.round}`;
    if (id === 'verify' && s === 'done' && job.tested) return `${job.passed} of ${job.criteria} passed`;
    return { done: 'Done', now: 'Working', todo: '' }[s] ?? '';
  };
  return <div className="route"><ol className="steps">{STEPS.map(({ id, name, does }, i) => (
    <li key={id} className={job.steps[i]} aria-current={job.steps[i] === 'now' || job.steps[i] === 'you' ? 'step' : undefined} aria-label={`${name}, ${SAID[job.steps[i]]}`}>
      <b>{name}</b><small>{detail(id, job.steps[i]) || does}</small></li>))}</ol></div>;
}

/** The same five steps on one line, with the name of the one that matters now. */
export function Meter({ job }: { job: Job }) {
  const at = job.steps.findIndex((x) => x === 'now' || x === 'you'), done = job.steps.every((x) => x === 'done' || x === 'skipped');
  const word = at >= 0 ? `Step ${at + 1} of 5: ${STEPS[at].name}` : done ? 'All steps done' : job.column === 'queued' ? 'Not started' : 'Paused';
  return <span className="meter"><span aria-hidden>{job.steps.map((x, i) => <i key={STEPS[i].id} className={x} />)}</span>{word}</span>;
}

export function A({ to, children, ...rest }: { to: string; children: ReactNode } & Omit<React.ComponentProps<'a'>, 'href' | 'onClick'>) {
  const click = (e: MouseEvent) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); go(to); };
  return <a href={SITE ? `#${to}` : to} onClick={click} {...rest}>{children}</a>;
}

export function ActLine({ act }: { act: Act }) {
  if (act.say) return <p className="say"><Rich>{act.say}</Rich></p>;
  return (
    <p className={`act ${act.problem ?? ''}`} title={act.problem ? act.why : act.what}>
      <span>{act.verb}</span> {act.what && <code>{act.what}</code>}
      {act.problem === 'blocked' && <em>Blocked by the safety rules</em>}
      {act.problem === 'error' && <em>Did not work</em>}
    </p>
  );
}

export function Blank({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="page"><div className="blank"><h1>{title}</h1>{children && <div>{children}</div>}</div></div>;
}
