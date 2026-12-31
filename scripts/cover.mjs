#!/usr/bin/env node
/*
 * A project's pictures of its phone screenshots: the site's own phones, on a
 * colour. They are drawn by home/index.html, so they always match the phones on
 * the page under them.
 *
 *   node scripts/cover.mjs <folder> <#colour> <three pictures>   cover.png, for the homepage card
 *   node scripts/cover.mjs <folder> <#colour> <seven pictures>   banner.png, across the top of the project
 *
 * The banner is a strip far wider than it is tall, so the cover blown up to fill
 * it is three huge soft phones. Seven at 4096 wide stay sharp on a 2048 screen
 * at 2x. The middle ones are all a phone shows, so the best go there.
 */
import { execFileSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const fail = (why) => { console.error(`cover: ${why}`); process.exit(1); };
const [folder, colour, ...names] = process.argv.slice(2);
if (!names.length || !/^#[0-9a-f]{6}$/i.test(colour)) fail('usage: cover.mjs <folder> <#colour> <three or seven pictures>');
if (![3, 7].includes(names.length)) fail(`three pictures make a cover and seven a banner; that is ${names.length}`);
const wide = names.length === 7;
const files = names.map((name) => resolve(folder, name));
for (const file of files) if (!existsSync(file)) fail(`no picture called ${file}`);

const draw = `(async () => {
  document.body.innerHTML = phoneStage(${JSON.stringify(files.map((f) => ({ url: pathToFileURL(f).href })))});
  Object.assign(document.querySelector('.phones').style, { position: 'fixed', inset: 0, borderRadius: 0, background: '${colour}' });
  if (${wide}) {
    const row = document.querySelector('.phones-row');
    row.style.cssText = '--w:11.4cqw;gap:2.4cqw;flex-wrap:nowrap;padding:0;height:100%;align-items:center';
    [...row.children].forEach((phone, at) => { phone.style.margin = at % 2 ? '2.6cqw 0 0' : '0 0 2.6cqw'; });
  }
  const pictures = [...document.querySelectorAll('.phone img')];
  await Promise.all(pictures.map((p) => { p.loading = 'eager'; return p.decode(); }));
  return pictures.length;
})()`;
const out = mkdtempSync(join(tmpdir(), 'cover-'));
try {
  // The page's own requests fail from a file, which look.mjs counts as a failure; the drawing is what matters.
  let report;
  try { report = execFileSync('node', [join(root, '../_tools/look/look.mjs'), pathToFileURL(join(root, 'home/index.html')).href,
    '--widths', wide ? '2048' : '1200', '--height', wide ? '700' : '900', '--scale', '2', '--out', out, '--js', draw], { encoding: 'utf8' }); }
  catch (e) { report = e.stdout; }
  const drawn = JSON.parse(report || '{}').widths?.[wide ? 2048 : 1200]?.js;
  if (drawn !== files.length) fail(`the phones were not drawn: ${JSON.stringify(drawn)}`);
  const made = wide ? 'banner.png' : 'cover.png';
  copyFileSync(join(out, wide ? '2048.png' : '1200.png'), join(resolve(folder), made));
  console.log(join(folder, made));
} finally { rmSync(out, { recursive: true, force: true }); }
