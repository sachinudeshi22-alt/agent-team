import { pay } from './bank.js';
import { pool, transaction } from './db.js';

export const view = (t) => ({ id: t.id, toAccount: t.to_account, amount: t.amount, status: t.status, reason: t.reason });

/** A one-off transfer the customer asked for just now. */
export async function sendNow(customer, { toAccount, amount }) {
  const transfer = await transaction(async (db) => {
    const { rowCount } = await db.query('UPDATE customers SET balance = balance - $2 WHERE id = $1 AND balance >= $2', [customer, amount]);
    if (!rowCount) return null;
    const { rows } = await db.query('INSERT INTO transfers (customer_id, to_account, amount) VALUES ($1, $2, $3) RETURNING *', [customer, toAccount, amount]);
    await db.query("INSERT INTO ledger (customer_id, amount, kind, ref) VALUES ($1, $2, 'transfer', $3)", [customer, -amount, rows[0].id]);
    return rows[0];
  });
  if (!transfer) return null;
  let answer;
  try {
    answer = await pay({ key: transfer.id, account: toAccount, amount });
  } catch {
    return transfer; // still 'sending': support looks these up with the bank by hand
  }
  if (answer.status === 201) {
    const { rows } = await pool.query("UPDATE transfers SET status = 'sent', bank_id = $2 WHERE id = $1 RETURNING *", [transfer.id, answer.body.id]);
    return rows[0];
  }
  return transaction(async (db) => {
    const { rows } = await db.query("UPDATE transfers SET status = 'failed', reason = $2 WHERE id = $1 RETURNING *", [transfer.id, answer.body.error]);
    await db.query('UPDATE customers SET balance = balance + $2 WHERE id = $1', [customer, amount]);
    await db.query("INSERT INTO ledger (customer_id, amount, kind, ref) VALUES ($1, $2, 'returned', $3)", [customer, amount, transfer.id]);
    return rows[0];
  });
}

export async function history(customer) {
  const { rows } = await pool.query('SELECT * FROM transfers WHERE customer_id = $1 ORDER BY created_at DESC, id', [customer]);
  return rows.map(view);
}
