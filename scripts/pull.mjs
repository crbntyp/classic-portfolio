#!/usr/bin/env node
/*
 * Copies crbntyp.com down to the local copy: projects, categories, tags, blog
 * posts, page words and pictures. Edits are made on live and nowhere else, and
 * this keeps the local copy in step. It only ever reads from the server.
 *
 *   node scripts/pull.mjs                 say what is different, change nothing
 *   node scripts/pull.mjs --copy          copy it down
 *   node scripts/pull.mjs --copy --over   even if that loses edits made locally
 *
 * Logins and contact form messages are never copied. The local tables are saved
 * to before-pull.local/ first, and put back if the copy fails.
 */
import { spawn, execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HOST = 'root@148.230.122.104';
const UPLOADS = '/var/www/crbntyp/portfolio/uploads/';
const WEB = 'cbport-web';
const DB = 'cbport-db';
const SAVES = join(dirname(fileURLToPath(import.meta.url)), '..', 'before-pull.local');

// How each table's rows are told apart, what to call one, and the columns that
// differ from copy to copy without anybody having edited anything.
const TABLES = {
  work_items: { key: (r) => `${r.source}/${r.source_ref}`, name: (r) => r.title, skip: ['id', 'synced_at', 'created_at'] },
  work_categories: { key: (r) => r.slug, name: (r) => `category ${r.label}`, skip: ['id'] },
  work_tag_labels: { key: (r) => r.tag, name: (r) => `tag ${r.tag}`, skip: [] },
  shrug_entries: { key: (r) => r.slug, name: (r) => `post ${r.title}`, skip: ['id'] },
  site_settings: { key: (r) => r.setting_key, name: (r) => `page words ${r.setting_key}`, skip: ['updated_at'] },
};
const NAMES = Object.keys(TABLES);

const fail = (why) => { console.error(`pull: ${why}`); process.exit(1); };
const options = process.argv.slice(2);
for (const o of options) if (!['--copy', '--over'].includes(o)) fail(`unknown option ${o}`);
const copy = options.includes('--copy');
const over = options.includes('--over');
if (over && !copy) fail('--over only means something with --copy');

const run = (cmd, args, input = '') => new Promise((done, stop) => {
  const child = spawn(cmd, args);
  const out = [];
  let err = '';
  child.stdout.on('data', (d) => out.push(d));
  child.stderr.on('data', (d) => { err += d; });
  child.stdin.on('error', () => {});
  child.on('error', stop);
  child.on('close', (code) => (code ? stop(new Error(err.trim() || `${cmd} stopped with ${code}`)) : done(Buffer.concat(out))));
  child.stdin.end(input);
});

// The local password comes from the container itself, so it is not written here.
const local = (tool, args, input) => run('docker', ['exec', '-i', DB, 'sh', '-c', `MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec ${tool} -uroot ${args}`], input); // commit-guard: allow (a variable's name, not a password)
const askLive = (sql) => run('ssh', [HOST, 'mysql --default-character-set=utf8mb4 -N -r portfolio'], sql);
const askLocal = (sql) => local('mysql', '--default-character-set=utf8mb4 -N -r portfolio', sql);
const lines = (out) => out.toString('utf8').split('\n').filter(Boolean);
const quote = (s) => `CONVERT(0x${Buffer.from(String(s)).toString('hex')} USING utf8mb4)`;

// Stored JSON comes back with its keys in any order, so put them in one.
const settle = (v) => {
  if (Array.isArray(v)) return v.map(settle);
  if (v && typeof v === 'object') return Object.fromEntries(Object.keys(v).sort().map((k) => [k, settle(v[k])]));
  return v;
};
const tidy = (v) => {
  if (typeof v !== 'string' || !/^\s*[[{]/.test(v)) return v;
  try { return settle(JSON.parse(v)); } catch { return v; }
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const print = (row) => createHash('sha1').update(JSON.stringify(row)).digest('hex');

async function read(ask) {
  const columns = {};
  const list = NAMES.map((n) => `'${n}'`).join(',');
  for (const line of lines(await ask(`SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'portfolio' AND table_name IN (${list}) ORDER BY table_name, ordinal_position;`))) {
    const [table, column] = line.split('\t');
    (columns[table] ??= []).push(column);
  }
  for (const n of NAMES) if (!columns[n]) throw new Error(`there is no ${n} table to read`);
  const sql = NAMES.map((n) => `SELECT '${n}', JSON_OBJECT(${columns[n].map((c) => `'${c}', \`${c}\``).join(', ')}) FROM \`${n}\`;`);
  const rows = new Map();
  for (const line of lines(await ask(`SET time_zone = '+00:00';\n${sql.join('\n')}`))) {
    const at = line.indexOf('\t');
    const table = line.slice(0, at);
    const whole = JSON.parse(line.slice(at + 1));
    const row = {};
    for (const c of Object.keys(whole).sort()) if (!TABLES[table].skip.includes(c)) row[c] = tidy(whole[c]);
    rows.set(`${table}|${TABLES[table].key(whole)}`, { name: TABLES[table].name(whole), row });
  }
  return rows;
}

// What every local row looked like straight after the last copy, kept in the
// local database so it goes when that does. This is how an edit made here shows.
const MEMORY = 'CREATE TABLE IF NOT EXISTS pulled_rows (id VARCHAR(400) NOT NULL PRIMARY KEY, print CHAR(40) NOT NULL) DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_bin;';
const readMemory = async () => new Map(lines(await askLocal(`${MEMORY}\nSELECT id, print FROM pulled_rows;`)).map((l) => l.split('\t')));

function compare(live, here, memory) {
  const coming = [];
  const losing = [];
  for (const id of new Set([...live.keys(), ...here.keys()])) {
    const l = live.get(id);
    const h = here.get(id);
    if (l && h && same(l.row, h.row)) continue;
    const what = !h ? 'not here' :!l ? 'not on live'
      : [...new Set([...Object.keys(l.row), ...Object.keys(h.row)])].filter((c) => !same(l.row[c], h.row[c])).join(', ');
    const line = `  ${(l ?? h).name}: ${what}`;
    (h && memory.get(id) !== print(h.row) ? losing : coming).push(line);
  }
  return { coming, losing };
}

const mount = () => {
  const found = JSON.parse(execFileSync('docker', ['inspect', WEB, '--format', '{{json .Mounts}}'], { encoding: 'utf8' }))
    .find((m) => m.Destination === '/var/www/html');
  if (!found) throw new Error(`${WEB} has no folder for its pictures`);
  return join(found.Source, 'portfolio/uploads/');
};
// Names come from what is in the picture, so the same name and size is the same picture.
const pictures = async (extra) => lines(await run('rsync', ['-ri', '--size-only', ...extra, `${HOST}:${UPLOADS}`, mount()]))
  .filter((l) => l.startsWith('>f')).map((l) => l.replace(/^\S+\s+/, ''));

const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;

try {
  const [live, here, memory, missing] = await Promise.all([read(askLive), read(askLocal), readMemory(), pictures(['-n'])]);
  if (![...live.keys()].some((k) => k.startsWith('work_items|'))) fail('live answered with no projects, so nothing was touched');
  const { coming, losing } = compare(live, here, memory);

  if (coming.length) console.log(`Changed on live:\n${coming.join('\n')}`);
  if (losing.length) console.log(`Changed here and not on live, so a copy would lose it:\n${losing.join('\n')}`);
  if (missing.length) console.log(`${many(missing.length, 'picture', 'pictures')} to bring down.`);
  const level = !coming.length && !losing.length && !missing.length;
  if (level) console.log(`Local matches live: ${live.size} things compared.`);
  if (!copy) {
    if (!level) console.log('Nothing copied. Add --copy to bring it down.');
    process.exit();
  }
  if (losing.length && !over) fail('stopped, nothing copied. Put those edits on live first, or add --over to lose them.');

  if (missing.length) await pictures([]);
  if (coming.length || losing.length) {
    const dump = '--single-transaction --set-gtid-purged=OFF --no-tablespaces --default-character-set=utf8mb4 portfolio';
    const [before, fresh] = await Promise.all([
      local('mysqldump', `${dump} ${NAMES.join(' ')}`),
      run('ssh', [HOST, `mysqldump ${dump} ${NAMES.join(' ')}`]),
    ]);
    for (const d of [before, fresh]) if (!d.subarray(-200).includes('Dump completed')) throw new Error('a database copy came out short, so nothing was changed');
    mkdirSync(SAVES, { recursive: true });
    const save = join(SAVES, `${new Date().toISOString().replace(/[:.]/g, '-')}.sql`);
    writeFileSync(save, before);
    const old = readdirSync(SAVES).filter((f) => /^\d{4}-\d\d-\d\dT[\d-]+Z\.sql$/.test(f)).sort().slice(0, -5);
    for (const f of old) unlinkSync(join(SAVES, f));
    try { await askLocal(fresh); } catch (e) {
      await askLocal(before);
      throw new Error(`the copy failed and local was put back as it was. ${e.message}`);
    }
    console.log(`Copied. What was here before is in ${save}`);
  }

  // Looked at again rather than assumed, then remembered for next time.
  const [now, then] = await Promise.all([read(askLocal), read(askLive)]);
  const left = compare(then, now, new Map()).losing.concat(compare(then, now, new Map()).coming);
  if (left.length) throw new Error(`these still do not match, run it again:\n${left.join('\n')}`);
  const values = [...now].map(([id, { row }]) => `(${quote(id)}, '${print(row)}')`).join(',\n');
  await askLocal(`${MEMORY}\nSTART TRANSACTION;\nDELETE FROM pulled_rows;\nINSERT INTO pulled_rows (id, print) VALUES ${values};\nCOMMIT;`);
  if (!level) console.log(`Local matches live: ${now.size} things compared.`);
} catch (e) { fail(e.message); }
