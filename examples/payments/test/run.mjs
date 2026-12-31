// Starts the API and the stand-in bank on test ports, runs the tests, and stops both.
import { spawn, spawnSync } from 'node:child_process';
const env = { ...process.env, PORT: '4103', BANK_PORT: '4101', API_URL: 'http://localhost:4103', BANK_URL: 'http://localhost:4101', BANK_TIMEOUT_MS: '500' };
let code = spawnSync('node', ['db/migrate.js'], { env, stdio: 'inherit' }).status;
if (!code) {
  const servers = ['sim/bank.js', 'src/server.js'].map((f) => spawn('node', [f], { env, stdio: 'inherit' }));
  for (const u of [`${env.BANK_URL}/_health`, `${env.API_URL}/health`]) for (let i = 0; i < 50; i++) { try { await fetch(u); break; } catch { await new Promise((r) => setTimeout(r, 100)); } }
  code = await new Promise((r) => spawn('node', ['--test', '--test-concurrency=1', 'test/*.test.js'], { env, stdio: 'inherit' }).on('close', r));
  servers.forEach((s) => s.kill());
}
process.exit(code);
