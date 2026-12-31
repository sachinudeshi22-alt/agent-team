CREATE TABLE customers (id text PRIMARY KEY, name text NOT NULL, balance bigint NOT NULL DEFAULT 0 CHECK (balance >= 0));
CREATE TABLE ledger (id bigserial PRIMARY KEY, customer_id text NOT NULL REFERENCES customers, amount bigint NOT NULL, kind text NOT NULL, ref text, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE transfers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), customer_id text NOT NULL REFERENCES customers, to_account text NOT NULL, amount bigint NOT NULL CHECK (amount > 0),
  status text NOT NULL DEFAULT 'sending' CHECK (status IN ('sending', 'sent', 'failed')), reason text, bank_id text, created_at timestamptz NOT NULL DEFAULT now()
);
