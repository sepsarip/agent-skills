import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, spawn } from 'node:child_process';
import { OVERLAY_INIT_SCRIPT, createDemoSession, wait } from '../session.mjs';
import { createCdpConnection, openWsClient } from '../ws-cdp.mjs';

const FIND_EL_SNIPPET = `(sel) => {
  if (typeof sel === 'string' && sel.startsWith('text=')) {
    const needle = sel.slice(5).trim();
    const matches = [...document.querySelectorAll('button,a,[role="button"],input,label,span,h1,h2,h3,p,div')]
      .filter((el) => el.textContent && el.textContent.includes(needle));
    return matches.find((el) => !matches.some((other) => other !== el && el.contains(other))) || matches[0] || null;
  }
  return document.querySelector(sel);
}`;

export function shouldDisableSandbox(env = process.env, getuid = process.getuid) {
  return (typeof getuid === 'function' && getuid() === 0) || env.DEMO_NO_SANDBOX === '1';
}

export async function runWithNativeCdp(env, options, scenarioFn, stagingDir) {
  const ffmpeg = env.ffmpeg.path;
  if (!ffmpeg) throw new Error('Native CDP driver requires ffmpeg to encode captured frames.');
  const chromium = options.executablePath
    ? { path: options.executablePath, kind: 'explicit' }
    : env.browsers.find((b) => b.engine === 'chromium');
  if (!chromium) throw new Error('Native CDP driver requires a Chromium binary.');

  const profileDir = path.join(stagingDir, `cdp-profile-${Date.now()}`);
  const framesDir = path.join(stagingDir, `cdp-frames-${Date.now()}`);
  fs.mkdirSync(profileDir, { recursive: true });
  fs.mkdirSync(framesDir, { recursive: true });

  const spawnArgs = [
    '--headless',
    '--remote-debugging-port=0',
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--no-default-browser-check',
    ...(shouldDisableSandbox() ? ['--no-sandbox'] : []),
    '--disable-dev-shm-usage',
    '--mute-audio',
    `--window-size=${options.viewport.width},${options.viewport.height}`,
    'about:blank',
  ];

  const proc = spawn(chromium.path, spawnArgs, {
    stdio: ['ignore', 'pipe', 'pipe'],
    detached: process.platform !== 'win32',
  });
  let ws = null;

  try {
    const startupTimeoutMs = options.cdpTimeoutMs ?? 30000;
    const wsUrl = await new Promise((resolve, reject) => {
      let errBuf = '';
      let settled = false;
      const done = (fn, val) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        fn(val);
      };
      const timer = setTimeout(() => done(reject, new Error(`Timed out waiting for CDP DevTools URL.\n${errBuf}`)), startupTimeoutMs);
      proc.stderr.on('data', (chunk) => {
        errBuf += chunk.toString();
        const m = errBuf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
        if (m) done(resolve, m[1]);
      });
      proc.on('error', (err) => done(reject, err));
      proc.on('exit', (code) => {
        done(reject, new Error(`Chromium exited (${code}) before opening DevTools:\n${errBuf}`));
      });
    });

    ws = await openWsClient(wsUrl);
    const { cdp, onEvent } = createCdpConnection(ws);

    const { targetInfos } = await cdp('Target.getTargets');
    const pageTarget = targetInfos.find((t) => t.type === 'page') || (await cdp('Target.createTarget', { url: 'about:blank' }));
    const targetId = pageTarget.targetId;
    const { sessionId } = await cdp('Target.attachToTarget', { targetId, flatten: true });

    await cdp('Page.enable', {}, sessionId);
    await cdp('Runtime.enable', {}, sessionId);
    await cdp('Emulation.setDeviceMetricsOverride', {
      width: options.viewport.width,
      height: options.viewport.height,
      deviceScaleFactor: 1,
      mobile: false,
    }, sessionId);
    await cdp('Page.addScriptToEvaluateOnNewDocument', { source: OVERLAY_INIT_SCRIPT }, sessionId);
    await cdp('Runtime.evaluate', { expression: OVERLAY_INIT_SCRIPT }, sessionId);

    const evalFn = async (expr) => {
      const res = await cdp('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }, sessionId);
      if (res.exceptionDetails) throw new Error(res.exceptionDetails.text || 'CDP eval error');
      return res.result?.value;
    };

    const frames = [];
    onEvent('Page.screencastFrame', async (params) => {
      const idx = frames.length;
      const framePath = path.join(framesDir, `frame-${String(idx).padStart(5, '0')}.jpg`);
      fs.writeFileSync(framePath, Buffer.from(params.data, 'base64'));
      frames.push({ path: framePath, ts: params.metadata?.timestamp || Date.now() / 1000 });
      cdp('Page.screencastFrameAck', { sessionId: params.sessionId }, sessionId).catch(() => {});
    });

    await cdp('Page.startScreencast', { format: 'jpeg', quality: 92, everyNthFrame: 1 }, sessionId);

    let lastMouse = { x: options.viewport.width / 2, y: options.viewport.height / 2 };
    await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: lastMouse.x, y: lastMouse.y }, sessionId);

    const adapter = {
      driverName: `native-cdp:${chromium.kind}`,
      page: { evalFn, cdp, sessionId },
      goto: async (url) => {
        await cdp('Page.navigate', { url }, sessionId);
        await wait(350);
        await evalFn(`new Promise(r => document.readyState !== 'loading' ? r() : document.addEventListener('DOMContentLoaded', r, { once: true }))`);
      },
      mouseMove: async (x, y) => {
        lastMouse = { x, y };
        await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y }, sessionId);
      },
      mouseDown: () => cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x: lastMouse.x, y: lastMouse.y, button: 'left', clickCount: 1 }, sessionId),
      mouseUp: () => cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x: lastMouse.x, y: lastMouse.y, button: 'left', clickCount: 1 }, sessionId),
      resolveBox: async (sel, timeoutMs = 5000) => {
        const deadline = Date.now() + timeoutMs;
        while (Date.now() <= deadline) {
          const box = await evalFn(`(() => {
            const el = (${FIND_EL_SNIPPET})(${JSON.stringify(sel)});
            if (!el) return null;
            el.scrollIntoView({ block: 'center', inline: 'center' });
            const r = el.getBoundingClientRect();
            return { x: r.left, y: r.top, width: r.width, height: r.height };
          })()`);
          if (box && box.width > 0 && box.height > 0) return box;
          await wait(100);
        }
        throw new Error(`Element not visible after ${timeoutMs}ms: ${sel}`);
      },
      clearActiveIfNeeded: async (sel) => {
        await evalFn(`(() => {
          const el = (${FIND_EL_SNIPPET})(${JSON.stringify(sel)});
          if (el && 'value' in el) { el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); }
        })()`);
      },
      typeSequentially: async (_sel, text, delay) => {
        for (const ch of text) {
          if (ch.charCodeAt(0) > 127) {
            await cdp('Input.insertText', { text: ch }, sessionId);
          } else {
            await cdp('Input.dispatchKeyEvent', { type: 'keyDown', text: ch }, sessionId);
            await cdp('Input.dispatchKeyEvent', { type: 'keyUp' }, sessionId);
          }
          if (delay > 0) await wait(delay);
        }
      },
      zoomTo: (sel, scale) => evalFn(`(() => { const el = (${FIND_EL_SNIPPET})(${JSON.stringify(sel)}); if (el && window.__zoomElement) window.__zoomElement(el, ${Number(scale)}); })()`),
      resetZoom: () => evalFn('window.__demoResetZoom && window.__demoResetZoom()'),
      checkBadgeCollision: () => evalFn('window.__demoCheckBadgeCollision && window.__demoCheckBadgeCollision()'),
      showStep: (text, mode) => evalFn(`window.__demoShowStep && window.__demoShowStep(${JSON.stringify(text)}, ${JSON.stringify(mode)})`),
      hideStep: () => evalFn('window.__demoHideStep && window.__demoHideStep()'),
    };

    const session = createDemoSession(adapter, options);
    if (options.url) await session.goto(options.url);
    session.markStart();
    await scenarioFn(session);
    await wait(250);
    await cdp('Page.stopScreencast', {}, sessionId);

    if (frames.length === 0) throw new Error('Native CDP screencast produced 0 frames.');
    const concatPath = path.join(framesDir, 'frames.txt');
    const lines = [];
    for (let i = 0; i < frames.length; i++) {
      const dur = i < frames.length - 1
        ? Math.max(0.033, Math.min(2.0, frames[i + 1].ts - frames[i].ts))
        : 0.1;
      lines.push(`file '${frames[i].path.replace(/'/g, "'\\''")}'`, `duration ${dur.toFixed(4)}`);
    }
    lines.push(`file '${frames[frames.length - 1].path.replace(/'/g, "'\\''")}'`);
    fs.writeFileSync(concatPath, lines.join('\n'));

    const rawVideoPath = path.join(stagingDir, `cdp-${Date.now()}.mp4`);
    execFileSync(ffmpeg, [
      '-y', '-f', 'concat', '-safe', '0', '-i', concatPath,
      '-vf', `scale=${options.viewport.width}:${options.viewport.height}:force_original_aspect_ratio=decrease,pad=${options.viewport.width}:${options.viewport.height}:(ow-iw)/2:(oh-ih)/2,fps=30`,
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', rawVideoPath,
    ], { stdio: 'pipe', timeout: 180000 });

    return { rawVideoPath, fastSegments: session.fastSegments, driver: adapter.driverName };
  } finally {
    ws?.close();
    proc.stdout?.destroy();
    proc.stderr?.destroy();
    if (proc.exitCode === null && proc.signalCode === null) {
      const killTree = (sig) => {
        try {
          if (process.platform !== 'win32' && proc.pid) process.kill(-proc.pid, sig);
          else proc.kill(sig);
        } catch { /* already exited */ }
      };
      killTree('SIGTERM');
      const forceTimer = setTimeout(() => {
        if (proc.exitCode === null && proc.signalCode === null) killTree('SIGKILL');
      }, 2000);
      forceTimer.unref();
    }
    proc.unref();
  }
}
