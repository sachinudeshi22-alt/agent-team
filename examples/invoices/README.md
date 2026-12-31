# Invoices

A small business sends invoices and marks them paid. Plain Node, no packages.

- `server/invoices.js` holds the rules, `server/index.js` the API and the web server.
- `web/` is the page.
- Amounts are whole cents. Dates are `YYYY-MM-DD`. `paid` is the date it was paid, or `null`.
- An invoice can be paid once. Paying it again answers 409 and changes nothing.

`npm start` opens it on port 4200. `npm test` runs the tests.
