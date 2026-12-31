import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { open } from './invoices.js';

const fresh = () => open(join(mkdtempSync(join(tmpdir(), 'invoices-')), 'invoices.json'));
const good = { customer: 'Ann', amount: 1999, due: '2027-01-31' };

test('a new invoice is saved and unpaid', () => {
  const i = fresh();
  assert.deepEqual(i.add(good), { id: 1, ...good, paid: null });
  assert.equal(i.list().length, 1);
});

test('bad input is refused and nothing is saved', () => {
  const i = fresh();
  for (const bad of [{ customer: ' ' }, { amount: 0 }, { amount: 10.5 }, { amount: '5' }, { due: '2027-02-30' }, { due: 'soon' }]) assert.throws(() => i.add({ ...good, ...bad }), { status: 400 });
  assert.deepEqual(i.list(), []);
});

test('an invoice is paid once', () => {
  const i = fresh();
  i.add(good);
  assert.equal(i.pay(1, '2027-01-02').paid, '2027-01-02');
  assert.throws(() => i.pay(1, '2027-01-03'), { status: 409 });
  assert.equal(i.list()[0].paid, '2027-01-02');
  assert.throws(() => i.pay(9, '2027-01-03'), { status: 404 });
});

test('the list is in order of due date', () => {
  const i = fresh();
  i.add({ ...good, due: '2027-03-01' });
  i.add({ ...good, due: '2027-01-01' });
  assert.deepEqual(i.list().map((x) => x.id), [2, 1]);
});
