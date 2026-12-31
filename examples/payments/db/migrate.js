import { readdirSync, readFileSync } from 'node:fs';
import { pool } from '../src/db.js';

const dir = new URL('.', import.meta.url);
await pool.query('CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY)');
for (const name of readdirSync(dir).filter((f) => f.endsWith('.sql')).sort()) {
  const { rowCount } = await pool.query('SELECT 1 FROM migrations WHERE name = $1', [name]);
  if (rowCount) continue;
  await pool.query(`BEGIN; ${readFileSync(new URL(name, dir), 'utf8')}; INSERT INTO migrations VALUES ('${name}'); COMMIT;`);
  console.log(`applied ${name}`);
}
await pool.end();
