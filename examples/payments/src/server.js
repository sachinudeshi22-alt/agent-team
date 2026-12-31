import http from 'node:http';
import { pool } from './db.js';
import { history, sendNow, view } from './transfers.js';

const bad = (error) => ({ status: 400, body: { error } });
const routes = {
  'GET /health': async () => ({ status: 200, body: { ok: true } }),
  'GET /balance': async ({ customer }) => {
    const { rows } = await pool.query('SELECT balance FROM customers WHERE id = $1', [customer]);
    return { status: 200, body: { balance: rows[0].balance } };
  },
  'GET /transfers': async ({ customer }) => ({ status: 200, body: { transfers: await history(customer) } }),
  'POST /transfers': async ({ customer, body }) => {
    if (typeof body.toAccount !== 'string' || !body.toAccount.trim()) return bad('toAccount is required');
    if (!Number.isSafeInteger(body.amount) || body.amount <= 0) return bad('amount must be a whole number of cents above zero');
    const transfer = await sendNow(customer, body);
    return transfer ? { status: 201, body: view(transfer) } : { status: 409, body: { error: 'not enough money' } };
  },
};

async function read(req) {
  let text = '';
  for await (const chunk of req) text += chunk;
  return text ? JSON.parse(text) : {};
}

http.createServer(async (req, res) => {
  let answer;
  try {
    const route = routes[`${req.method} ${req.url.split('?')[0]}`];
    const customer = req.headers['x-customer'];
    if (!route) answer = { status: 404, body: { error: 'not found' } };
    else if (req.url !== '/health' && !(await pool.query('SELECT 1 FROM customers WHERE id = $1', [customer ?? ''])).rowCount) answer = { status: 401, body: { error: 'sign in' } };
    else answer = await route({ customer, body: await read(req) });
  } catch (e) {
    answer = e instanceof SyntaxError ? bad('not JSON') : { status: 500, body: { error: 'something went wrong' } };
    if (answer.status === 500) console.error(e);
  }
  res.writeHead(answer.status, { 'content-type': 'application/json' }).end(JSON.stringify(answer.body));
}).listen(Number(process.env.PORT ?? 4100));
