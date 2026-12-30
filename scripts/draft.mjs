#!/usr/bin/env node
/*
 * Sends a folder (draft.json and its pictures) to the portfolio as a hidden
 * project. Showing it is done by hand in the admin.
 *
 *   node scripts/draft.mjs <folder>           check it, change nothing
 *   node scripts/draft.mjs <folder> --send    put it on crbntyp.com, hidden
 *   node scripts/draft.mjs <folder> --local <container>   a local copy instead
 */
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { randomBytes } from 'node:crypto';

const HOST = 'root@148.230.122.104';
const API = '/var/www/crbntyp/portfolio/api';
const fail = (why) => { console.error(`draft: ${why}`); process.exit(1); };
const run = (cmd, args) => {
  try { return execFileSync(cmd, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim(); }
  catch (e) { return fail((e.stderr || e.message).trim()); }
};

const [folder, mode, container] = process.argv.slice(2);
if (!folder) fail('usage: draft.mjs <folder> [--send | --local <container>]');
if (mode && !['--send', '--local'].includes(mode)) fail(`unknown option ${mode}`);
if (mode === '--local' && !container) fail('--local needs a container name');
const dir = resolve(folder);
const file = join(dir, 'draft.json');
if (!existsSync(file)) fail(`no draft.json in ${dir}`);
let draft;
try { draft = JSON.parse(readFileSync(file, 'utf8')); } catch (e) { fail(`draft.json: ${e.message}`); }

// Only what the draft names is sent, whatever else is in the folder.
const pictures = [...new Set([draft.cover, ...(draft.blocks ?? []).flatMap((b) => b.set ?? b.image ?? [])].filter(Boolean))];
for (const key of ['title', 'kind', 'intro']) if (!draft[key]?.trim()) fail(`it needs ${key}`);
if (!pictures.length) fail('it needs at least one picture');
// The page opens with the intro and drops a case study's opening text in its favour.
if (draft.blocks?.[0]?.text) fail('start with a picture: the page skips opening text when there is an intro');
for (const name of pictures) {
  if (!/^[A-Za-z0-9._-]+$/.test(name)) fail(`picture names are plain letters, numbers, dots and dashes: ${name}`);
  if (!existsSync(join(dir, name))) fail(`no picture called ${name}`);
}
// House rules on the words, checked here because they are easy to forget.
const words = JSON.stringify([draft.title, draft.intro, draft.features, draft.blocks]);
if (/[·—]/.test(words)) fail('the words use a middle dot or a long dash; rewrite that line');

const mb = pictures.reduce((n, p) => n + statSync(join(dir, p)).size, 0) / 1e6;
console.log(`${draft.title}: ${draft.blocks?.length ?? 0} blocks, ${pictures.length} pictures, ${mb.toFixed(1)} MB${draft.ref ? `, replaces the hidden ${draft.ref}` : ''}`);
if (!mode) { console.log('Looks right. Nothing sent.'); process.exit(); }

const temp = `/tmp/draft-${randomBytes(6).toString('hex')}`;
const send = ['draft.json', ...pictures].map((n) => join(dir, n));
let out;
if (mode === '--local') {
  run('docker', ['exec', container, 'mkdir', temp]);
  for (const f of send) run('docker', ['cp', f, `${container}:${temp}/`]);
  run('docker', ['exec', container, 'chown', '-R', 'www-data', temp]);
  out = run('docker', ['exec', '-u', 'www-data', container, 'sh', '-c', `php /var/www/html/portfolio/api/work-draft.php ${temp}; s=$?; rm -rf ${temp}; exit $s`]);
} else {
  run('ssh', [HOST, `mkdir -m 755 ${temp}`]);
  run('scp', ['-q', ...send, `${HOST}:${temp}/`]);
  // Tidied up whether or not it worked, and the answer is the script's own.
  out = run('ssh', [HOST, `chmod 644 ${temp}/*; sudo -u www-data php ${API}/work-draft.php ${temp}; s=$?; rm -rf ${temp}; exit $s`]);
}
const made = JSON.parse(out.split('\n').pop());
// Remembered, so sending the folder again replaces the draft instead of making a second.
writeFileSync(file, `${JSON.stringify({ ...draft, ref: made.ref }, null, 2)}\n`);
const site = mode === '--local' ? 'http://localhost:8093' : 'https://crbntyp.com';
console.log(`${made.replaced ? 'Replaced' : 'Made'}, hidden. See it signed in to the admin: ${site}/?draft#/project/${made.ref}`);
