import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';
import pg from 'pg';

const { API_URL, BANK_URL, DATABASE_URL } = process.env;
const db = new pg.Pool({ connectionString: DATABASE_URL });
const call = async (url, method = 'GET', body, customer = 'ann') => {
  const res = await fetch(url, { method, headers: { 'x-customer': customer }, body: body && JSON.stringify(body) });
  return { status: res.status, body: await res.json() };
};
beforeEach(async () => {
  await call(`${BANK_URL}/_reset`, 'POST');
  await db.query("TRUNCATE customers, ledger, transfers CASCADE; INSERT INTO customers VALUES ('ann', 'Ann', 10000), ('bob', 'Bob', 5000); INSERT INTO ledger (customer_id, amount, kind) VALUES ('ann', 10000, 'opening'), ('bob', 5000, 'opening')");
});
after(() => db.end());

test('a transfer reaches the bank and leaves the balance', async () => {
  const sent = await call(`${API_URL}/transfers`, 'POST', { toAccount: 'NL01', amount: 2500 });
  assert.equal(sent.body.status, 'sent');
  assert.equal((await call(`${API_URL}/balance`)).body.balance, 7500);
  assert.equal((await call(`${BANK_URL}/_payments`)).body.payments.length, 1);
});
test('a refused transfer gives the money back', async () => {
  await call(`${BANK_URL}/_mode`, 'POST', { account: 'NL02', mode: 'refuse' });
  const sent = await call(`${API_URL}/transfers`, 'POST', { toAccount: 'NL02', amount: 2500 });
  assert.deepEqual([sent.body.status, sent.body.reason], ['failed', 'account closed']);
  assert.equal((await call(`${API_URL}/balance`)).body.balance, 10000);
});
test('nobody can send more than they have, or see someone else\'s transfers', async () => {
  assert.equal((await call(`${API_URL}/transfers`, 'POST', { toAccount: 'NL01', amount: 10001 })).status, 409);
  await call(`${API_URL}/transfers`, 'POST', { toAccount: 'NL01', amount: 100 });
  assert.equal((await call(`${API_URL}/transfers`, 'GET', undefined, 'bob')).body.transfers.length, 0);
});
