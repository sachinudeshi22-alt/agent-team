# Transfers

Customers hold a balance with us and send money to outside bank accounts. Node, Postgres, no framework.

- `src/server.js` is the API. The gateway in front of it signs people in and sets the `x-customer` header. A customer must never see or change another customer's records: answer 404, as if they did not exist.
- `src/bank.js` talks to our partner bank. Read `docs/bank.md` before using it.
- `db/` holds numbered SQL files. `npm run migrate` applies the new ones in order. Never edit one that has shipped.
- `sim/bank.js` is a stand-in for the bank, for tests. The top of the file says how to make it fail.

## Money

- Amounts are whole cents.
- `customers.balance` always equals the sum of that customer's `ledger` rows, and is never below zero. Change both in one database transaction.
- Money leaves the balance before we call the bank. If the bank refuses, it goes back with a second ledger row. Ledger rows are never edited or deleted.
- A transfer is `sending` until we know what the bank did, then `sent` or `failed`. `failed` has a `reason`.

`npm test` starts the API and the stand-in bank, runs `test/*.test.js` and stops them. It needs `DATABASE_URL` and empties that database.
