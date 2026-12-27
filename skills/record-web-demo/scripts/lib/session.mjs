import fs from 'node:fs';

export const OVERLAY_INIT_SCRIPT = fs.readFileSync(new URL('./overlay-browser.js', import.meta.url), 'utf8');

export const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

export function buildCursorPath(from, to, stepsOverride = null) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const dist = Math.hypot(dx, dy);
  const steps = stepsOverride ?? Math.max(12, Math.min(34, Math.round(dist / 22)));
  const arc = Math.min(18, dist * 0.04) * (dx >= 0 ? -1 : 1);
  const points = [];
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const eased = easeInOutCubic(t);
    const arcOffset = Math.sin(Math.PI * t) * arc;
    points.push({
      x: Math.round((from.x + dx * eased) * 10) / 10,
      y: Math.round((from.y + dy * eased + arcOffset) * 10) / 10,
    });
  }
  return points;
}

export function createDemoSession(adapter, options) {
  const fastSegments = [];
  const cursorPos = { x: options.viewport.width / 2, y: options.viewport.height / 2 };
  let startMs = Date.now();

  async function moveToPoint(x, y, steps) {
    for (const pt of buildCursorPath(cursorPos, { x, y }, steps)) {
      await adapter.mouseMove(pt.x, pt.y);
      await wait(12);
    }
    cursorPos.x = x;
    cursorPos.y = y;
  }

  return {
    page: adapter.page,
    driver: adapter.driverName,
    fastSegments,
    markStart() { startMs = Date.now(); },
    async goto(url, waitUntil = 'domcontentloaded') {
      await adapter.goto(url, waitUntil);
    },
    async pause(ms = 800) {
      await wait(ms);
    },
    async moveAndClick(target, { steps = null, holdMs = 90 } = {}) {
      const box = await adapter.resolveBox(target);
      await moveToPoint(box.x + box.width / 2, box.y + box.height / 2, steps);
      await wait(110);
      await adapter.mouseDown();
      await wait(holdMs);
      await adapter.mouseUp();
    },
    async humanType(target, text, { clear = true, delay = null } = {}) {
      await this.moveAndClick(target);
      if (clear) await adapter.clearActiveIfNeeded(target);
      const charDelay = delay ?? (text.length > 15 ? 42 : 85);
      await adapter.typeSequentially(target, text, charDelay);
    },
    async zoomTo(target, scale = 1.65) {
      await adapter.zoomTo(target, scale);
      await wait(520);
      await adapter.checkBadgeCollision();
    },
    async resetZoom() {
      await adapter.resetZoom();
      await wait(520);
      await adapter.checkBadgeCollision();
    },
    async showStep(text, { mode = options.stepMode || 'static-bar' } = {}) {
      if (mode === 'off') return;
      await adapter.showStep(text, mode);
      await wait(300);
    },
    async hideStep() {
      await adapter.hideStep();
    },
    async withSpeedRamp(fn, speed = 1.75) {
      const start = (Date.now() - startMs) / 1000;
      const result = await fn();
      const end = (Date.now() - startMs) / 1000;
      if (end - start >= 0.6) {
        fastSegments.push({ start: Number(start.toFixed(2)), end: Number(end.toFixed(2)), speed });
      }
      return result;
    },
  };
}
