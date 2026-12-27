import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { OVERLAY_INIT_SCRIPT, createDemoSession } from '../session.mjs';

export async function runWithPuppeteer(env, options, scenarioFn, stagingDir) {
  const mod = await import(pathToFileURL(env.drivers.puppeteer.entryPath).href);
  const puppeteer = mod.default || mod;
  const chromiumBrowsers = env.browsers.filter((b) => b.engine === 'chromium');
  const execPath = options.executablePath || chromiumBrowsers[0]?.path;
  if (!execPath) throw new Error('Puppeteer driver requires a Chromium binary.');

  let browser;
  try {
    browser = await puppeteer.launch({ executablePath: execPath, headless: true, defaultViewport: options.viewport });
  } catch (firstErr) {
    try {
      browser = await puppeteer.launch({
        executablePath: execPath,
        headless: true,
        defaultViewport: options.viewport,
        args: ['--no-sandbox', '--disable-dev-shm-usage'],
      });
    } catch (secondErr) {
      throw new Error(`Puppeteer launch failed:\n  default: ${firstErr.message}\n  --no-sandbox: ${secondErr.message}`);
    }
  }

  const rawVideoPath = path.join(stagingDir, `pptr-${Date.now()}.webm`);
  let recorder = null;
  try {
    const page = await browser.newPage();
    await page.evaluateOnNewDocument(OVERLAY_INIT_SCRIPT);
    await page.mouse.move(options.viewport.width / 2, options.viewport.height / 2);

    const adapter = {
      driverName: 'puppeteer',
      page,
      goto: (url, waitUntil) => page.goto(url, { waitUntil }),
      mouseMove: (x, y) => page.mouse.move(x, y),
      mouseDown: () => page.mouse.down(),
      mouseUp: () => page.mouse.up(),
      resolveBox: async (sel) => {
        await page.waitForSelector(sel, { visible: true });
        await page.$eval(sel, (el) => el.scrollIntoView({ block: 'center', inline: 'center' }));
        const el = await page.$(sel);
        const box = await el.boundingBox();
        if (!box) throw new Error(`Element not visible: ${sel}`);
        return box;
      },
      clearActiveIfNeeded: async (sel) => {
        const hasText = await page.$eval(sel, (el) => Boolean('value' in el ? el.value : el.textContent?.trim()));
        if (hasText) {
          const modKey = process.platform === 'darwin' ? 'Meta' : 'Control';
          await page.keyboard.down(modKey);
          await page.keyboard.press('KeyA');
          await page.keyboard.up(modKey);
          await page.keyboard.press('Backspace');
        }
      },
      typeSequentially: (_sel, text, delay) => page.keyboard.type(text, { delay }),
      zoomTo: (sel, scale) => page.$eval(sel, (el, s) => window.__zoomElement && window.__zoomElement(el, s), scale),
      resetZoom: () => page.evaluate(() => window.__demoResetZoom && window.__demoResetZoom()),
      checkBadgeCollision: () => page.evaluate(() => window.__demoCheckBadgeCollision && window.__demoCheckBadgeCollision()),
      showStep: (text, mode) => page.evaluate(({ t, m }) => window.__demoShowStep && window.__demoShowStep(t, m), { t: text, m: mode }),
      hideStep: () => page.evaluate(() => window.__demoHideStep && window.__demoHideStep()),
    };

    const session = createDemoSession(adapter, options);
    if (options.url) await session.goto(options.url);
    recorder = await page.screencast({ path: rawVideoPath });
    session.markStart();
    await scenarioFn(session);
    await recorder.stop();
    await browser.close();
    return { rawVideoPath, fastSegments: session.fastSegments, driver: 'puppeteer' };
  } catch (err) {
    if (recorder) await recorder.stop().catch(() => {});
    await browser.close().catch(() => {});
    throw err;
  }
}
