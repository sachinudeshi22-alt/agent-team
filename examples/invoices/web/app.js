const $ = (id) => document.getElementById(id);
const money = (cents) => (cents / 100).toLocaleString('en-US', { style: 'currency', currency: 'USD' });
const day = (date) => new Date(`${date}T00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

async function call(path, body) {
  const res = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

function row(invoice) {
  const li = document.createElement('li');
  const text = (tag, words, name) => { const e = document.createElement(tag); e.textContent = words; e.className = name; li.append(e); return e; };
  text('strong', invoice.customer, 'customer');
  text('span', `Due ${day(invoice.due)}`, 'due');
  text('span', money(invoice.amount), 'amount');
  if (invoice.paid) text('span', `Paid ${day(invoice.paid)}`, 'paid');
  else text('button', 'Mark as paid', 'pay').onclick = () => act(() => call(`/api/invoices/${invoice.id}/pay`, {}));
  return li;
}

async function show() {
  const all = await call('/api/invoices');
  $('list').replaceChildren(...all.map(row));
  $('total').textContent = `${money(all.filter((i) => !i.paid).reduce((sum, i) => sum + i.amount, 0))} still to come in`;
}

async function act(work) {
  $('error').textContent = '';
  try { await work(); } catch (e) { $('error').textContent = e.message; }
  await show().catch((e) => { $('error').textContent = e.message; });
}

$('add').onsubmit = (event) => {
  event.preventDefault();
  const form = event.target, f = new FormData(form);
  act(async () => { await call('/api/invoices', { customer: f.get('customer'), amount: Math.round(Number(f.get('amount')) * 100), due: f.get('due') }); form.reset(); });
};
act(async () => {});
