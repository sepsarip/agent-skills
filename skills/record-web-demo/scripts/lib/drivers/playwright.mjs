import { pathToFileURL } from 'node:url';
import { isPlaywrightBrowser } from '../discovery.mjs';
import { OVERLAY_INIT_SCRIPT, createDemoSession } from '../session.mjs';

async function launchPlaywrightBrowser(pwModule, browsers, explicitExec) {
  const candidates = explicitExec
    ? [{ path: explicitExec, engine: 'chromium', kind: 'explicit' }]
    : browsers.filter(isPlaywrightBrowser);

  const tried = [];
  for (const b of candidates) {
    const type = pwModule[b.engine];
    if (!type) continue;
    const isChromium = b.engine === 'chromium';
    const argSets = isChromium ? [[], ['--no-sandbox', '--disable-dev-shm-usage']] : [[]];
    for (const args of argSets) {
      try {
        const browser = await type.launch({ executablePath: b.path, headless: true, args });
        return { browser, browserUsed: b };
      } catch (err) {
        tried.push(`${b.kind} (${args.join(' ') || 'default'}): ${err.message}`);
      }
    }
  }
  throw new Error(`No discovered browser could launch via Playwright:\n  ${tried.join('\n  ')}`);
}

export async function runWithPlaywright(env, options, scenarioFn, stagingDir) {
  const pw = await import(pathToFileURL(env.drivers.playwright.entryPath).href);
  const { browser, browserUsed } = await launchPlaywrightBrowser(pw, env.browsers, options.executablePath);
  const context = await browser.newContext({
    viewport: options.viewport,
    recordVideo: { dir: stagingDir, size: options.viewport },
  });
  let videoPath = null;
  try {
    const page = await context.newPage();
    await page.addInitScript(OVERLAY_INIT_SCRIPT);
    await page.mouse.move(options.viewport.width / 2, options.viewport.height / 2);

    const resolveLoc = (t) => (typeof t === 'string' ? page.locator(t).first() : t.first());
    const adapter = {
      driverName: `playwright:${browserUsed.kind}`,
      page,
      goto: (url, waitUntil) => page.goto(url, { waitUntil }),
      mouseMove: (x, y) => page.mouse.move(x, y),
      mouseDown: () => page.mouse.down(),
      mouseUp: () => page.mouse.up(),
      resolveBox: async (target) => {
        const loc = resolveLoc(target);
        await loc.waitFor({ state: 'visible' });
        await loc.scrollIntoViewIfNeeded();
        const box = await loc.boundingBox();
        if (!box) throw new Error(`Element has no bounding box: ${target}`);
        return box;
      },
      clearActiveIfNeeded: async (target) => {
        const loc = resolveLoc(target);
        const hasText = await loc.evaluate((el) => Boolean('value' in el ? el.value : el.textContent?.trim()));
        if (hasText) {
          const mod = process.platform === 'darwin' ? 'Meta' : 'Control';
          await page.keyboard.press(`${mod}+a`);
          await page.keyboard.press('Backspace');
        }
      },
      typeSequentially: async (target, text, delay) => {
        await resolveLoc(target).pressSequentially(text, { delay });
      },
      zoomTo: async (target, scale) => {
        const loc = resolveLoc(target);
        await loc.waitFor({ state: 'visible' });
        await loc.evaluate((el, s) => window.__zoomElement && window.__zoomElement(el, s), scale);
      },
      resetZoom: () => page.evaluate(() => window.__demoResetZoom && window.__demoResetZoom()),
      checkBadgeCollision: () => page.evaluate(() => window.__demoCheckBadgeCollision && window.__demoCheckBadgeCollision()),
      showStep: async (text, mode) => {
        await page.waitForLoadState('domcontentloaded');
        await page.evaluate(({ t, m }) => window.__demoShowStep && window.__demoShowStep(t, m), { t: text, m: mode });
      },
      hideStep: () => page.evaluate(() => window.__demoHideStep && window.__demoHideStep()),
    };

    const session = createDemoSession(adapter, options);
    if (options.url) await session.goto(options.url);
    session.markStart();
    await scenarioFn(session);

    videoPath = await page.video().path();
    await context.close();
    await browser.close();
    return { rawVideoPath: videoPath, fastSegments: session.fastSegments, driver: adapter.driverName };
  } catch (err) {
    await context.close().catch(() => {});
    await browser.close().catch(() => {});
    throw err;
  }
}
