# Partner bank API

`POST /payments` with `{ "key", "account", "amount" }` sends money.

- `201`: accepted. The body has the payment's `id`. An accepted payment cannot be called back.
- `422`: refused, for example because the account is closed. Nothing was sent, and sending it again will not help.
- `503`: the bank is busy. Nothing was sent. Try again later.
- No answer: the payment may or may not have been accepted.

`key` is your own name for the payment, up to 64 characters. If you send a key again within 24 hours, the bank returns the first payment and sends nothing new. After 24 hours the key is forgotten, and the same request is a new payment.

`GET /payments?key=KEY` returns `{ "payments": [...] }` with every payment accepted under that key in the last 90 days. The list is empty if there was none.
