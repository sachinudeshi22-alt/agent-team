import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';

declare const __SITE__: boolean;
/** True in the read-only copy online: saved files instead of a server, and nothing can be changed. */
export const SITE = __SITE__;
export const file = (url: string) => (!SITE ? url : `.${url}${/\.\w+$/.test(url) ? '' : '.json'}`);

export type Role = 'product_manager' | 'architect' | 'backend' | 'frontend' | 'engineer' | 'qa' | 'reviewer' | 'coach';
export type Column = 'queued' | 'triage' | 'investigate' | 'implement' | 'verify' | 'pr' | 'done';
export type Act = { t: number; id?: string; verb?: string; what?: string; say?: string; problem?: 'blocked' | 'error'; why?: string };
export type Turn = { n: number; role: Role; start: number | null; seconds?: number; cost?: number; state: 'working' | 'done' | 'failed'; acts: Act[]; summary?: string; blocked?: number };
export type Need = { kind: 'question' | 'review' | 'failed' | 'stopped' | 'pr'; text: string };
export type Step = 'done' | 'now' | 'you' | 'skipped' | 'todo';
export type Job = {
  kind: 'bug' | 'feature' | null; steps: Step[]; watch: { state: 'OPEN' | 'MERGED' | 'CLOSED'; at: number; failing: { name: string }[]; waiting: number; passing: number; comments: number } | null;
  key: string; title: string; project: string; column: Column; stage: string | null; need: Need | null; verdict: { result: 'accepted' | 'rejected'; why: string } | null;
  live: boolean; updated: number; pr: string | null; round: number; cost: number; seconds: number; tested: boolean; passed: number; criteria: number; bugs: number; source: 'file' | 'jira'; changes: number;
  now: { role: Role; since: number; act: Act | null } | null;
};
export type Mark = { t: number; kind: 'stage' | 'checks' | 'sent_back' | 'run_start' | 'stopped' | 'finished'; name?: string; round?: number; text?: string; words?: string; how?: string; results?: { name: string; ok: boolean }[] };
export type JobDetail = Job & {
  description: string; summary: string; turns: Turn[]; recorded: boolean; marks: Mark[]; owner: string[]; judge: string[]; cause: string; repo: string | null; unpublished: boolean; assumptions: string[]; notes: string[];
  requirements: { id: string; text: string; quote: string; result?: 'pass' | 'fail' | 'untestable'; evidence: string; shot?: string }[];
  checks: { name: string; ok: boolean }[]; bugList: { title: string; expected: string; actual: string; fixed: boolean; from: 'team' | 'owner' | 'ticket' }[];
};
export type Member = {
  role: Role; turns: number; seconds: number; cost: number;
  working: { key: string; title: string; since: number; acts: Act[]; count: number } | null;
  last: { key: string; title: string; at: number; summary: string; seconds?: number; state: Turn['state'] } | null;
};
export type Lesson = { id: number; status: 'proposed' | 'approved' | 'dropped'; ticket: string; role: string; rule: string; evidence: string };
export type Project = { name: string; prefix: string; about: string; checks: string[]; kept: number; lessons: Lesson[] };
export type State = { time: number; jobs: Job[]; team: Member[]; projects: Project[] };
export type Changes = { files: { path: string; added: string; removed: string; patch: string }[] };

/** Fetch now, then again every `every` ms while the tab is visible. A failed refresh keeps the last good data. */
export function usePoll<T>(url: string | null, every: number) {
  const [got, setGot] = useState<{ url: string; data: T } | null>(null);
  const [error, setError] = useState('');
  const text = useRef('');
  const load = useCallback(async () => {
    if (!url) return;
    try {
      const r = await fetch(file(url));
      const body = await r.text();
      if (!r.ok) throw new Error(JSON.parse(body).error);
      setError('');
      if (text.current !== url + body) { text.current = url + body; setGot({ url, data: JSON.parse(body) }); }
    } catch (e) { setError(e instanceof TypeError ? 'The control room is closed. Start it again with python3 team.py panel.' : String((e as Error).message)); }
  }, [url]);
  useEffect(() => {
    let stop = false, timer = 0;
    const tick = async () => { if (!document.hidden) await load(); if (!stop && every && !SITE) timer = window.setTimeout(tick, every); };
    void tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [load, every]);
  return { data: got && got.url === url ? got.data : null, error, reload: load };
}

export async function send(action: string, body: object): Promise<{ key?: string }> {
  if (SITE) throw new Error('This is a recorded run, so nothing here can be changed.');
  const token = document.querySelector<HTMLMetaElement>('meta[name=panel-token]')!.content;
  const r = await fetch(`/api/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Panel-Token': token }, body: JSON.stringify(body) });
  const out = await r.json();
  if (!r.ok) throw new Error(out.error);
  return out;
}

const listen = (f: () => void) => { const on = SITE ? 'hashchange' : 'popstate'; addEventListener(on, f); return () => removeEventListener(on, f); };
export const useUrl = () => useSyncExternalStore(listen, () => (SITE ? location.hash.slice(1) || '/inbox' : location.pathname + location.search));
export function go(url: string) { if (SITE) { location.hash = url; return; } if (url !== location.pathname + location.search) { history.pushState(null, '', url); dispatchEvent(new PopStateEvent('popstate')); } }

export function useNow(on: boolean) {
  const [now, set] = useState(() => Date.now() / 1000);
  useEffect(() => { if (!on) return; set(Date.now() / 1000); const t = setInterval(() => set(Date.now() / 1000), 1000); return () => clearInterval(t); }, [on]);
  return now;
}

export const money = (v: number) => `$${v.toFixed(2)}`;
export const span = (s: number) => { s = Math.max(0, Math.round(s)); return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`; };
export const clock = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' });
export const ago = (t: number) => {
  const s = Date.now() / 1000 - t;
  return s < 60 ? 'now' : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : s < 604800 ? `${Math.floor(s / 86400)}d` : new Date(t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
};
export const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;
