// Loaded before a proof script. Says at exit whether the script ran the app or only read its files.
// Running means: opening a connection, loading one of the app's own modules, or starting a program that is not just a file reader.
import cp from 'node:child_process';
import fs from 'node:fs';
import { registerHooks, syncBuiltinESMExports } from 'node:module';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = fs.realpathSync(process.cwd()), write = fs.writeSync; let ran = false;
const readers = /^(cat|head|tail|sed|awk|grep|egrep|fgrep|rg|find|ls|wc|diff|git|echo|printf|test|true|false|cd|sort|uniq|cut|tr|jq|sleep|exit)$/;
const word = (s) => path.basename(String(s ?? '').trim().replace(/^(\w+=\S*\s+)*/, '').split(/\s+/)[0].replace(/^["'(]+|["')]+$/g, ''));
const shell = (s) => { if (String(s).split(/&&|\|\||[;|\n]/).some((c) => word(c) && !readers.test(word(c)))) ran = true; };
const file = (f, a) => (/^(ba|z|da)?sh$/.test(word(f)) && Array.isArray(a) && a.includes('-c') ? shell(a[a.indexOf('-c') + 1]) : readers.test(path.basename(String(f))) || (ran = true));
const wrap = (o, k, see) => { const real = o[k]; o[k] = function (...a) { see(...a); return real.apply(this, a); }; };
wrap(cp.ChildProcess.prototype, 'spawn', (o) => file(o.file, o.args?.slice(1)));
wrap(cp, 'execSync', shell); wrap(cp, 'execFileSync', file);
wrap(cp, 'spawnSync', (f, a, o) => ((Array.isArray(a) ? o : a)?.shell ? shell([f, ...(Array.isArray(a) ? a : [])].join(' ')) : file(f, a)));
wrap(net.Socket.prototype, 'connect', () => (ran = true));
syncBuiltinESMExports();
registerHooks({ load(url, context, next) {
  if (url.startsWith('file:') && !/\.json$/.test(url.split('?')[0])) {
    const p = path.relative(root, fileURLToPath(url));
    if (!p.startsWith('..') && !path.isAbsolute(p) && !/^qa\//.test(p) && !/(^|\/)node_modules\//.test(p)) ran = true;
  }
  return next(url, context);
} });
process.on('exit', () => write(2, `\n${process.env.WITNESS}:${ran ? 'ran' : 'read'}\n`));
