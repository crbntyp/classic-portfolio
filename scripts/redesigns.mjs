#!/usr/bin/env node
/*
 * Every picture on the tmtrvllr page, made again from the live redesigns: it
 * opens each one, uses it, photographs it, then hands the photographs to
 * desks3d.py to stand on an iMac and an iPhone.
 *
 *   node scripts/redesigns.mjs <folder>                  everything, about five minutes
 *   node scripts/redesigns.mjs <folder> shoot [name...]  photographs only, into <folder>/raw
 *   node scripts/redesigns.mjs <folder> render [set...]  pictures only, from what is in raw
 *   ... --quick                                          small, rough renders to check a set
 *
 * To add a redesign:
 *   1. its photographs in SHOTS: one wide, one phone, with any steps to take first
 *   2. its set in SETS, naming those two
 *   3. a colour and a function of the same name in desks3d.py
 *   4. ROW for the banner and CARD for the homepage, if it should be one of the
 *      five in either
 * Then `render <set> --quick` until the set looks right.
 */
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SITE = 'https://crbntyp.com/tmtrvllr';
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender';
const HERE = dirname(fileURLToPath(import.meta.url));

const press = (words) => `[...document.querySelectorAll('button')].find((b) => ${words}.test(b.textContent + (b.ariaLabel ?? ''))).click()`;
const scroll = (to) => `scrollTo({ top: ${to}, behavior: 'instant' })`;
const slide = (find, value) => `const r = ${find}; r.value = ${value}; r.dispatchEvent(new Event('input', { bubbles: true }))`;
const YEARS = `[...document.querySelectorAll('input[type=range]')].find((r) => +r.max === 30 || /year|time/i.test(r.id))`;

// Steps are run in the page, one after another. Nothing here presses a button that sends anything.
// Left out on purpose: PSNI's "Were you there?", which shows real appeals for witnesses.
const SHOTS = {
  'bus-wide': { site: 'dublin-bus' },
  'bus-phone': { site: 'dublin-bus', phone: true },
  'menu-bus': { site: 'dublin-bus', phone: true, steps: [press('/menu/i')] },
  'books-wide': { site: 'easons' },
  'books-phone': { site: 'easons', phone: true },
  'menu-books': { site: 'easons', phone: true, steps: [`document.querySelector('#menu-btn').click()`] },
  'plates-wide': { site: 'henderson-foodservice' },
  'plates-phone': { site: 'henderson-foodservice', phone: true, steps: [press('/Fish and chips/'), scroll(230)] },
  'menu-docket': { site: 'henderson-foodservice', phone: true, steps: [press('/menu/i')] },
  // Typing in the box would hide all but one of its links.
  'keys-wide': { site: 'psni' },
  'keys-phone': { site: 'psni', phone: true, steps: [scroll(`document.querySelector('#phone').getBoundingClientRect().top + scrollY - 150`)] },
  'houses-wide': { site: 'ptsb', steps: [slide(YEARS, 'r.max * 0.66')] },
  'houses-phone': { site: 'ptsb', phone: true, steps: [slide(YEARS, 'r.max * 0.66'), scroll(178)] },
};
const SETS = ['bus', 'books', 'plates', 'keys', 'houses'];
// The title and intro lie across the middle of the banner on a phone, so a dark screen goes there.
const ROW = ['bus', 'books', 'keys', 'plates', 'houses'];
// The homepage card shows the middle three of these, the friendliest in the centre.
const CARD = ['bus', 'books', 'plates', 'keys', 'houses'];
// Shown on the page as they are, in phones the site draws.
const FLAT = ['menu-bus', 'menu-books', 'menu-docket'];

const fail = (why) => { console.error(`redesigns: ${why}`); process.exit(1); };
const quick = process.argv.includes('--quick');
const [folder, only, ...names] = process.argv.slice(2).filter((a) => a !== '--quick');
if (!folder || (only && !['shoot', 'render'].includes(only))) fail('usage: redesigns.mjs <folder> [shoot [name...] | render [set...]] [--quick]');
const pictures = { ...Object.fromEntries(SETS.map((s) => [s, [s]])), trio: CARD, row: ROW };
const known = only === 'render' ? pictures : SHOTS;
for (const n of names) if (!known[n]) fail(`no ${n}. There is: ${Object.keys(known).join(', ')}`);
const raw = join(resolve(folder), 'raw');
mkdirSync(raw, { recursive: true });
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/** The strip an iPhone keeps above a page for the clock, in the colour the page starts with. */
const withClock = (png) => `
  const shot = new Image(); shot.src = 'data:image/png;base64,${png}'; await shot.decode();
  const c = document.createElement('canvas'); c.width = c.height = 1;
  const g = c.getContext('2d'); g.drawImage(shot, shot.width / 2, 2, 1, 1, 0, 0, 1, 1);
  const [r, gr, b] = g.getImageData(0, 0, 1, 1).data;
  document.body.style.cssText = 'margin:0;background:rgb(' + [r, gr, b] + ');color:' + (r * .299 + gr * .587 + b * .114 > 150 ? '#000' : '#fff');
  document.body.innerHTML = '<div style="height:59px;position:relative;font:600 17px/1 -apple-system">' +
    '<span style="position:absolute;left:66px;top:33px;transform:translate(-50%,-50%)">9:41</span>' +
    '<svg style="position:absolute;left:300px;top:26.500px" width="78" height="13" viewBox="0 0 78 13" fill="currentColor">' +
    '<rect y="8" width="3.2" height="5" rx="1"/><rect x="5" y="5.5" width="3.2" height="7.5" rx="1"/><rect x="10" y="3" width="3.2" height="10" rx="1"/><rect x="15" width="3.2" height="13" rx="1"/>' +
    '<g fill="none" stroke="currentColor" stroke-width="2.2"><path d="M25.300 5a10.900 10.900 0 0 1 15.400 0M28.400 8a6.500 6.500 0 0 1 9.200 0"/></g><path d="M33 12.500l2.300-2.400a3.300 3.300 0 0 0-4.600 0Z"/>' +
    '<rect x="48.5" y=".5" width="24" height="12" rx="3.6" fill="none" stroke="currentColor"/><rect x="50.5" y="2.5" width="20" height="8" rx="2"/><rect x="74" y="4.5" width="1.5" height="4" rx=".7"/></svg></div>';
  shot.style.cssText = 'display:block;width:390px'; document.body.append(shot); await shot.decode();`;

async function shoot(list) {
  const profile = mkdtempSync(join(tmpdir(), 'redesigns-'));
  const chrome = spawn(CHROME, ['--headless=new', '--use-angle=metal', '--remote-debugging-port=0', '--no-first-run', '--hide-scrollbars', `--user-data-dir=${profile}`], { stdio: ['ignore', 'ignore', 'pipe'] });
  const closed = new Promise((done) => chrome.on('exit', done));
  const problems = [];
  try {
    const address = await new Promise((done) => {
      let said = '';
      chrome.stderr.on('data', (d) => { said += d; const m = said.match(/ws:\/\/\S+/); if (m) done(m[0]); });
    });
    const socket = new WebSocket(address);
    await new Promise((done) => { socket.onopen = done; });
    const waiting = new Map();
    let id = 0;
    socket.onmessage = (e) => { const m = JSON.parse(e.data); waiting.get(m.id)?.(m.result ?? m); waiting.delete(m.id); };
    const send = (method, params = {}, sessionId) => new Promise((done) => { waiting.set(++id, done); socket.send(JSON.stringify({ id, method, params, sessionId })); });

    const take = async (name) => {
      const { site, phone, steps = [] } = SHOTS[name];
      const { targetId } = await send('Target.createTarget', { url: 'about:blank', newWindow: true });
      const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
      const tab = (method, params) => send(method, params, sessionId);
      const size = (height, mobile) => tab('Emulation.setDeviceMetricsOverride', { width: phone ? 390 : 1600, height, deviceScaleFactor: phone ? 3 : 2, mobile });
      const run = async (code) => {
        const r = await tab('Runtime.evaluate', { expression: `(async () => { ${code} })()`, awaitPromise: true });
        if (r.exceptionDetails) problems.push(`${name}: ${r.exceptionDetails.exception?.description?.split('\n')[0]}`);
      };
      const picture = async () => (await tab('Page.captureScreenshot', { format: 'png' })).data;
      await tab('Page.enable');
      await size(phone ? 788 : 900, !!phone);
      if (phone) await tab('Emulation.setTouchEmulationEnabled', { enabled: true });
      await tab('Emulation.setFocusEmulationEnabled', { enabled: true });
      await tab('Page.navigate', { url: `${SITE}/${site}/` });
      await wait(3500);
      for (const step of steps) { await run(step); await wait(2500); }
      await run('document.activeElement?.blur()');
      await wait(300);
      let png = await picture();
      if (phone) {
        await tab('Page.navigate', { url: 'about:blank' });
        await size(847, false); // as a phone, a bare page would lay itself out 980 wide
        await wait(300);
        await run(withClock(png));
        png = await picture();
      }
      writeFileSync(join(raw, `${name}.png`), Buffer.from(png, 'base64'));
      await send('Target.closeTarget', { targetId });
    };
    for (let i = 0; i < list.length; i += 6) await Promise.all(list.slice(i, i + 6).map(take));
  } finally {
    chrome.kill();
    await closed;
    // Chrome's helpers go on writing here for a moment after it has closed.
    for (let go = 0; go < 20 && existsSync(profile); go++) {
      try { rmSync(profile, { recursive: true, force: true }); } catch { await wait(250); }
    }
  }
  if (problems.length) fail(`a page did not do what it was asked:\n  ${problems.join('\n  ')}`);
  for (const n of FLAT) if (list.includes(n)) writeFileSync(join(resolve(folder), `${n}.png`), readFileSync(join(raw, `${n}.png`)));
  console.log(`${list.length} photographs in ${raw}. Look at every one before using it.`);
}

function render(list) {
  for (const name of list) {
    const alone = !['trio', 'row'].includes(name);
    const screens = (alone ? [`${name}-wide`, `${name}-phone`] : pictures[name].map((s) => `${s}-wide`)).map((n) => join(raw, `${n}.png`));
    for (const s of screens) if (!existsSync(s)) fail(`no ${s}. Run shoot first.`);
    const out = join(resolve(folder), quick ? `quick-${name}.png` : `${name}.png`);
    const width = quick ? 1000 : name === 'row' ? 4096 : 2400;
    const began = Date.now();
    const made = () => existsSync(out) && statSync(out).mtimeMs >= began;
    let said;
    // Blender now and then falls over while starting (1 Jan 2027), so it gets a second go.
    for (let go = 0; go < 2 && !made(); go++) {
      said = spawnSync(BLENDER, ['-b', '--factory-startup', '-P', join(HERE, 'desks3d.py'), '--', alone ? name : `${name}:${pictures[name]}`, out, width, quick ? 20 : 96, ...screens], { encoding: 'utf8' });
    }
    if (!made()) fail(`${name} was not made:\n${(said.stdout + said.stderr).trim().split('\n').slice(-12).join('\n')}`);
    console.log(`${name}.png, ${Math.round((Date.now() - began) / 1000)} s`);
  }
}

if (only !== 'render') await shoot(only && names.length ? names : Object.keys(SHOTS));
if (only !== 'shoot') render(only && names.length ? names : Object.keys(pictures));
