const url = () => process.env.BANK_URL;
const wait = () => AbortSignal.timeout(Number(process.env.BANK_TIMEOUT_MS ?? 10_000));

/** Resolves to { status: 201 | 422 | 503, body }. Throws when the bank does not answer. */
export async function pay({ key, account, amount }) {
  const res = await fetch(`${url()}/payments`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ key, account, amount }), signal: wait() });
  return { status: res.status, body: await res.json() };
}
