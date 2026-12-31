// Stand-in for the partner bank described in docs/bank.md. For tests only.
//   POST /_mode { account, mode, times }  how payments to that account behave, for the next `times` calls (default: always)
//        ok | refuse (422) | busy (503) | lost (never reaches the bank, no answer) | silent (accepted, no answer)
//   POST /_day                            a day passes: every key is forgotten
//   GET  /_payments                       everything the bank has sent
//   POST /_reset                          start again
import { randomUUID } from 'node:crypto';
import http from 'node:http';

let payments = [], keys = new Map(), modes = new Map();
const calls = {
  'POST /_mode': ({ account, mode, times = Infinity }) => (modes.set(account, { mode, times }), [200, {}]),
  'POST /_day': () => (keys.clear(), [200, {}]),
  'GET /_payments': () => [200, { payments }],
  'POST /_reset': () => ((payments = []), keys.clear(), modes.clear(), [200, {}]),
  'GET /payments': (_, query) => [200, { payments: payments.filter((p) => p.key === query.get('key')) }],
  'POST /payments': ({ key, account, amount }) => {
    if (typeof key !== 'string' || !key || key.length > 64 || typeof account !== 'string' || !Number.isSafeInteger(amount) || amount <= 0) return [400, { error: 'bad request' }];
    const m = modes.get(account); let mode = 'ok';
    if (m && m.times > 0) { m.times -= 1; mode = m.mode; }
    if (mode === 'lost') return null;
    if (mode === 'busy') return [503, { error: 'busy' }];
    if (mode === 'refuse') return [422, { error: 'account closed' }];
    if (!keys.has(key)) { const p = { id: randomUUID(), key, account, amount }; payments.push(p); keys.set(key, p); }
    return mode === 'silent' ? null : [201, keys.get(key)];
  },
};
http.createServer(async (req, res) => {
  let text = '';
  for await (const chunk of req) text += chunk;
  const url = new URL(req.url, 'http://bank'), call = calls[`${req.method} ${url.pathname}`];
  if (url.pathname === '/_health') return res.end('{}');
  const answer = call ? call(text ? JSON.parse(text) : {}, url.searchParams) : [404, { error: 'not found' }];
  if (answer) res.writeHead(answer[0], { 'content-type': 'application/json' }).end(JSON.stringify(answer[1])); // no answer: leave the caller waiting
}).listen(Number(process.env.BANK_PORT ?? 4102));
