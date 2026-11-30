// Optional real-browser check for a rendered deck.html.
//   NODE_PATH=<dir containing playwright> node tests/browser_check.js deck.html [expectedSlides] [--audit]
// Verifies: script runs under the CSP, keyboard navigation, overview grid, deep link, print = one page per slide.
const { chromium } = require('playwright');
(async () => {
  const file = process.argv[2];
  const expected = parseInt(process.argv[3] || '0', 10);
  const audit = process.argv.includes('--audit');
  const fail = [];
  const ok = (cond, msg) => { if (!cond) fail.push(msg); };
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const problems = [];
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) problems.push(m.text()); });
  page.on('pageerror', e => problems.push('pageerror ' + e.message));
  await page.addInitScript(() => document.addEventListener('securitypolicyviolation',
    e => console.error('CSP violation: ' + e.violatedDirective + ' ' + e.blockedURI)));
  await page.goto('file://' + file);
  await page.waitForTimeout(250);
  const text = sel => page.$eval(sel, e => e.textContent).catch(() => null);
  const total = await page.$$eval('.slide', e => e.length);
  ok(expected === 0 || total === expected, `slide count ${total} != ${expected}`);
  ok((await text('#counter')) === `1 / ${total}`, 'initial counter');
  await page.keyboard.press('ArrowRight');
  ok((await text('#counter')) === `2 / ${total}`, 'ArrowRight');
  ok((await page.evaluate(() => location.hash)) === '#2', 'hash follows slide');
  await page.keyboard.press('End');
  ok((await text('#counter')) === `${total} / ${total}`, 'End');
  await page.keyboard.press('Home');
  await page.keyboard.press('g');
  ok((await page.$$eval('#gridModal .grid-card', e => e.length)) === total, 'grid cards');
  await page.keyboard.press('Escape');
  ok(await page.$eval('#gridModal', e => e.hidden), 'Escape closes grid');
  if (audit) {
    await page.keyboard.press('s');
    ok(await page.$eval('#notesDrawer', e => e.classList.contains('open')), 'notes drawer opens');
  } else {
    ok(!(await page.$('#notesDrawer')) && !(await page.$('.badge')), 'share mode has no notes drawer or badges');
  }
  await page.goto('file://' + file + '#3');
  ok((await text('#counter')) === `3 / ${total}`, 'deep link');
  await page.emulateMedia({ media: 'print' });
  const pdf = (await page.pdf({ width: '1280px', height: '720px', printBackground: true })).toString('latin1');
  const pages = (pdf.match(/\/Type\s*\/Page[^s]/g) || []).length;
  ok(pages === total, `print pages ${pages} != ${total}`);
  ok(problems.length === 0, 'console/CSP problems: ' + JSON.stringify(problems));
  await browser.close();
  if (fail.length) { console.error('FAIL\n - ' + fail.join('\n - ')); process.exit(1); }
  console.log(`OK (${total} slides)`);
})();
