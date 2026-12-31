import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { open, Refused } from './invoices.js';

const invoices = open(process.env.INVOICES_FILE ?? 'data/invoices.json');
const PAGES = { '/': ['index.html', 'text/html'], '/app.js': ['app.js', 'text/javascript'], '/style.css': ['style.css', 'text/css'] };
const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD, local time

async function body(req) {
  let text = '';
  for await (const chunk of req) { text += chunk; if (text.length > 10_000) throw new Refused(413, 'Too long.'); }
  try { return JSON.parse(text); } catch { throw new Refused(400, 'Send JSON.'); }
}

async function answer(req) {
  const { pathname } = new URL(req.url, 'http://localhost');
  const pay = pathname.match(/^\/api\/invoices\/(\d+)\/pay$/);
  if (req.method === 'GET' && pathname === '/api/invoices') return [200, invoices.list()];
  if (req.method === 'POST' && pathname === '/api/invoices') return [201, invoices.add((await body(req)) ?? {})];
  if (req.method === 'POST' && pay) return [200, invoices.pay(Number(pay[1]), today())];
  throw new Refused(404, 'Not found.');
}

const server = http.createServer(async (req, res) => {
  const page = req.method === 'GET' && Object.hasOwn(PAGES, req.url) && PAGES[req.url];
  try {
    if (page) return res.writeHead(200, { 'content-type': `${page[1]}; charset=utf-8` }).end(await readFile(new URL(`../web/${page[0]}`, import.meta.url)));
    const [status, data] = await answer(req);
    res.writeHead(status, { 'content-type': 'application/json' }).end(JSON.stringify(data));
  } catch (e) {
    if (!(e instanceof Refused)) console.error(e);
    res.writeHead(e.status ?? 500, { 'content-type': 'application/json' }).end(JSON.stringify({ error: e instanceof Refused ? e.message : 'Something went wrong.' }));
  }
});
server.listen(Number(process.env.PORT ?? 4200), '127.0.0.1');
