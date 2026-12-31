import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

export class Refused extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

const isDate = (s) => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s)) && new Date(s).toISOString().startsWith(s);

/** Invoices kept in one JSON file. */
export function open(file) {
  const read = () => {
    try { return JSON.parse(readFileSync(file, 'utf8')); } catch (e) { if (e.code === 'ENOENT') return []; throw e; }
  };
  const write = (all) => {
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(`${file}.new`, JSON.stringify(all, null, 1)); // then swap, so a crash never leaves half a file
    renameSync(`${file}.new`, file);
  };
  return {
    list: () => read().sort((a, b) => a.due.localeCompare(b.due) || a.id - b.id),
    add({ customer, amount, due } = {}) {
      if (typeof customer !== 'string' || !customer.trim()) throw new Refused(400, 'Enter a customer name.');
      if (!Number.isSafeInteger(amount) || amount <= 0) throw new Refused(400, 'Enter an amount above zero.');
      if (!isDate(due)) throw new Refused(400, 'Enter a due date.');
      const all = read();
      const invoice = { id: Math.max(0, ...all.map((i) => i.id)) + 1, customer: customer.trim(), amount, due, paid: null };
      write([...all, invoice]);
      return invoice;
    },
    pay(id, today) {
      const all = read();
      const invoice = all.find((i) => i.id === id);
      if (!invoice) throw new Refused(404, 'There is no such invoice.');
      if (invoice.paid) throw new Refused(409, 'This invoice is already paid.');
      invoice.paid = today;
      write(all);
      return invoice;
    },
  };
}
