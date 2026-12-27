(() => {
  if (window.__demoOverlayInstalled) return;
  window.__demoOverlayInstalled = true;

  const BAR_HEIGHT = 52;
  const ICONS = {
    default: '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#ffffff" stroke="#111827" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 1px #fff) drop-shadow(0 2px 3px rgba(0,0,0,0.4));margin-left:-4px;margin-top:-4px;"><path stroke="none" d="M0 0h24v24H0z" fill="none"/><path d="M7.904 17.563a1.2 1.2 0 0 0 2.228 .308l2.09 -3.093l4.907 4.907a1.067 1.067 0 0 0 1.509 0l1.047 -1.047a1.067 1.067 0 0 0 0 -1.509l-4.907 -4.907l3.113 -2.09a1.2 1.2 0 0 0 -.309 -2.228l-13.582 -3.904l3.904 13.563"/></svg>',
    pointer: '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#ffffff" stroke="#111827" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 1px #fff) drop-shadow(0 2px 3px rgba(0,0,0,0.4));margin-left:-9.5px;margin-top:-3px;"><path stroke="none" d="M0 0h24v24H0z" fill="none"/><path d="M8 13v-8.5a1.5 1.5 0 0 1 3 0v7.5"/><path d="M11 11.5v-2a1.5 1.5 0 1 1 3 0v2.5"/><path d="M14 10.5a1.5 1.5 0 0 1 3 0v1.5"/><path d="M17 11.5a1.5 1.5 0 0 1 3 0v4.5a6 6 0 0 1 -6 6h-2h.208a6 6 0 0 1 -5.012 -2.7a69.74 69.74 0 0 1 -.196 -.3c-.312 -.479 -1.407 -2.388 -3.286 -5.728a1.5 1.5 0 0 1 .536 -2.022a1.867 1.867 0 0 1 2.28 .28l1.47 1.47"/></svg>',
    text: '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#111827" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 1.5px #fff) drop-shadow(0 2px 3px rgba(0,0,0,0.4));margin-left:-12px;margin-top:-12px;"><path stroke="none" d="M0 0h24v24H0z" fill="none"/><path d="M10 12h4"/><path d="M9 4a3 3 0 0 1 3 3v10a3 3 0 0 1 -3 3"/><path d="M15 4a3 3 0 0 0 -3 3v10a3 3 0 0 0 3 3"/></svg>',
  };

  window.__applyBaseStage = (animate = true) => {
    if (!document.body) return;
    const stepMode = sessionStorage.getItem('__demoStepMode');
    const hasBar = stepMode === 'static-bar';
    document.body.style.transformOrigin = '0 0';
    document.body.style.transition = animate ? 'transform 0.48s cubic-bezier(0.22, 1, 0.36, 1)' : 'none';
    document.body.style.willChange = 'transform';

    if (hasBar) {
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const baseScale = Number(((vh - BAR_HEIGHT - 8) / vh).toFixed(4));
      const tx = Math.round((vw * (1 - baseScale)) / 2);
      const ty = 4;
      const bodyBg = window.getComputedStyle(document.body).backgroundColor;
      const htmlBg = window.getComputedStyle(document.documentElement).backgroundColor;
      if (!bodyBg || bodyBg === 'rgba(0, 0, 0, 0)' || bodyBg === 'transparent') {
        document.body.style.backgroundColor = (htmlBg && htmlBg !== 'rgba(0, 0, 0, 0)' && htmlBg !== 'transparent' && htmlBg !== 'rgb(15, 23, 42)') ? htmlBg : '#ffffff';
      }
      document.documentElement.style.backgroundColor = '#0f172a';
      document.body.style.borderRadius = '8px';
      document.body.style.boxShadow = '0 8px 28px rgba(0, 0, 0, 0.45)';
      window.__demoCamera = { scale: baseScale, tx, ty, barHeight: BAR_HEIGHT };
      document.body.style.transform = `translate(${tx}px, ${ty}px) scale(${baseScale})`;
    } else {
      document.body.style.borderRadius = '';
      document.body.style.boxShadow = '';
      window.__demoCamera = { scale: 1, tx: 0, ty: 0, barHeight: 0 };
      document.body.style.transform = 'translate(0px, 0px) scale(1)';
    }
    if (!animate) {
      requestAnimationFrame(() => {
        if (document.body) document.body.style.transition = 'transform 0.48s cubic-bezier(0.22, 1, 0.36, 1)';
      });
    }
  };

  window.__zoomElement = (el, targetScale = 1.65) => {
    if (!el || !document.body) return;
    const cam = window.__demoCamera || { scale: 1, tx: 0, ty: 0, barHeight: 0 };
    const rect = el.getBoundingClientRect();
    const cx0 = (rect.left + rect.width / 2 - cam.tx) / cam.scale;
    const cy0 = (rect.top + rect.height / 2 - cam.ty) / cam.scale;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const barH = cam.barHeight || (sessionStorage.getItem('__demoStepMode') === 'static-bar' ? BAR_HEIGHT : 0);
    const stageH = vh - barH;
    const rawTx = vw / 2 - cx0 * targetScale;
    const rawTy = stageH / 2 - cy0 * targetScale;
    const tx = Math.max(vw * (1 - targetScale), Math.min(0, rawTx));
    const ty = Math.max(stageH - vh * targetScale, Math.min(0, rawTy));
    window.__demoCamera = { scale: targetScale, tx, ty, barHeight: barH };
    document.body.style.transform = `translate(${tx}px, ${ty}px) scale(${targetScale})`;
  };

  window.__checkBadgeCollision = (cx, cy) => {
    if (sessionStorage.getItem('__demoStepMode') !== 'floating') return;
    const badge = document.getElementById('demo-step-badge');
    if (!badge || badge.style.opacity === '0') return;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem('__demoCursor') || 'null'); } catch { /* ignore */ }
    const curX = cx ?? saved?.x ?? vw / 2;
    const curY = cy ?? saved?.y ?? vh / 2;
    const slots = [
      { name: 'bottom-center', x: vw / 2, y: vh - 44, top: 'auto', bottom: '28px', left: '50%', right: 'auto', transform: 'translateX(-50%)' },
      { name: 'top-right', x: vw - 160, y: 42, top: '20px', bottom: 'auto', left: 'auto', right: '24px', transform: 'translateY(0)' },
      { name: 'bottom-right', x: vw - 160, y: vh - 44, top: 'auto', bottom: '28px', left: 'auto', right: '24px', transform: 'translateY(0)' },
      { name: 'top-center', x: vw / 2, y: 42, top: '20px', bottom: 'auto', left: '50%', right: 'auto', transform: 'translateX(-50%)' },
    ];
    const isBusy = (s) => {
      if (Math.abs(curX - s.x) < 210 && Math.abs(curY - s.y) < 64) return true;
      for (const dx of [-80, 0, 80]) {
        for (const el of document.elementsFromPoint(s.x + dx, s.y)) {
          if (el.id === 'demo-step-badge' || el.id === 'demo-cursor') continue;
          if (el.closest('button, a, input, select, textarea, [role="button"], [role="tab"]')) return true;
        }
      }
      return false;
    };
    const chosen = slots.find((s) => !isBusy(s)) || slots[0];
    if (badge.dataset.dock !== chosen.name) {
      badge.dataset.dock = chosen.name;
      badge.style.top = chosen.top;
      badge.style.bottom = chosen.bottom;
      badge.style.left = chosen.left;
      badge.style.right = chosen.right;
      badge.style.transform = chosen.transform;
    }
  };

  window.__renderStepBadge = (text, mode = 'static-bar') => {
    if (mode === 'floating') {
      const existingBar = document.getElementById('demo-step-bar');
      if (existingBar) existingBar.style.display = 'none';
      let badge = document.getElementById('demo-step-badge');
      if (!badge || badge.parentElement?.id === 'demo-step-bar') {
        if (badge) badge.remove();
        badge = document.createElement('div');
        badge.id = 'demo-step-badge';
        badge.style.cssText = 'position:fixed;bottom:28px;left:50%;transform:translateX(-50%);padding:8px 18px;background:rgba(17,24,39,0.88);color:#f9fafb;border:1px solid rgba(255,255,255,0.18);border-radius:9999px;font:600 14px/1.4 system-ui,-apple-system,sans-serif;letter-spacing:0.01em;box-shadow:0 8px 24px rgba(0,0,0,0.35);backdrop-filter:blur(8px);pointer-events:none;z-index:999998;opacity:0;transition:opacity 0.25s ease,transform 0.25s ease,top 0.25s ease,bottom 0.25s ease,left 0.25s ease,right 0.25s ease;';
        document.documentElement.appendChild(badge);
      }
      badge.textContent = text;
      badge.style.opacity = '1';
      window.__checkBadgeCollision();
      return;
    }
    let bar = document.getElementById('demo-step-bar');
    let badge = document.getElementById('demo-step-badge');
    if (!bar) {
      if (badge) badge.remove();
      bar = document.createElement('div');
      bar.id = 'demo-step-bar';
      bar.style.cssText = `position:fixed;left:0;right:0;bottom:0;height:${BAR_HEIGHT}px;background:#0f172a;border-top:1px solid rgba(255,255,255,0.12);display:flex;align-items:center;justify-content:center;pointer-events:none;z-index:999998;`;
      badge = document.createElement('div');
      badge.id = 'demo-step-badge';
      badge.style.cssText = 'padding:6px 18px;background:rgba(30,41,59,0.95);color:#f8fafc;border:1px solid rgba(255,255,255,0.18);border-radius:9999px;font:600 14px/1.4 system-ui,-apple-system,sans-serif;letter-spacing:0.01em;box-shadow:0 4px 14px rgba(0,0,0,0.3);transition:opacity 0.2s ease;';
      bar.appendChild(badge);
      document.documentElement.appendChild(bar);
    }
    bar.style.display = 'flex';
    badge.textContent = text;
    badge.style.opacity = '1';
  };

  window.__demoShowStep = (text, mode = 'static-bar') => {
    const prev = sessionStorage.getItem('__demoStepMode');
    try {
      sessionStorage.setItem('__demoStepMode', mode);
      sessionStorage.setItem('__demoStep', text);
    } catch { /* ignore */ }
    if (prev !== mode) window.__applyBaseStage(false);
    window.__renderStepBadge(text, mode);
  };

  window.__demoHideStep = () => {
    try { sessionStorage.removeItem('__demoStep'); } catch { /* ignore */ }
    const badge = document.getElementById('demo-step-badge');
    if (badge) badge.style.opacity = '0';
  };

  window.__demoResetZoom = () => window.__applyBaseStage(true);
  window.__demoCheckBadgeCollision = () => window.__checkBadgeCollision();

  function spawnClickRipple(x, y) {
    const ring = document.createElement('div');
    ring.className = 'demo-click-ripple';
    ring.style.cssText = `position:fixed;left:${x}px;top:${y}px;width:14px;height:14px;margin-left:-7px;margin-top:-7px;border-radius:9999px;border:2px solid rgba(59,130,246,0.9);background:rgba(59,130,246,0.22);pointer-events:none;z-index:999997;transform:scale(0.6);opacity:0.95;transition:transform 0.36s cubic-bezier(0.22,1,0.36,1),opacity 0.36s ease-out;`;
    document.documentElement.appendChild(ring);
    requestAnimationFrame(() => {
      ring.style.transform = 'scale(2.8)';
      ring.style.opacity = '0';
    });
    setTimeout(() => ring.remove(), 400);
  }

  const initOverlays = () => {
    if (!document.body) return;
    window.__applyBaseStage(false);
    let savedCursor = null;
    try { savedCursor = JSON.parse(sessionStorage.getItem('__demoCursor') || 'null'); } catch { /* ignore */ }
    const startX = savedCursor?.x ?? Math.round(window.innerWidth / 2);
    const startY = savedCursor?.y ?? Math.round(window.innerHeight / 2);
    let currentState = savedCursor?.state || 'default';

    let cursor = document.getElementById('demo-cursor');
    if (!cursor) {
      cursor = document.createElement('div');
      cursor.id = 'demo-cursor';
      cursor.style.cssText = `position:fixed;top:${startY}px;left:${startX}px;pointer-events:none;z-index:999999;transform-origin:0 0;transform:scale(1);transition:transform 0.06s ease;will-change:left,top,transform;`;
      cursor.innerHTML = ICONS[currentState] || ICONS.default;
      document.documentElement.appendChild(cursor);
    }

    const savedStep = sessionStorage.getItem('__demoStep');
    const savedMode = sessionStorage.getItem('__demoStepMode') || 'static-bar';
    if (savedStep) window.__renderStepBadge(savedStep, savedMode);

    window.addEventListener('mousemove', (e) => {
      cursor.style.left = `${e.clientX}px`;
      cursor.style.top = `${e.clientY}px`;
      const el = document.elementFromPoint(e.clientX, e.clientY);
      if (el) {
        const comp = window.getComputedStyle(el).cursor;
        let next = 'default';
        if (comp === 'pointer' || el.closest('button,a,[role="button"],input[type="submit"],input[type="checkbox"],input[type="radio"]')) next = 'pointer';
        else if (comp === 'text' || el.closest('input:not([type="checkbox"]):not([type="radio"]):not([type="submit"]),textarea,[contenteditable="true"]')) next = 'text';
        if (next !== currentState) {
          currentState = next;
          cursor.innerHTML = ICONS[next];
        }
      }
      try { sessionStorage.setItem('__demoCursor', JSON.stringify({ x: e.clientX, y: e.clientY, state: currentState })); } catch { /* ignore */ }
      window.__checkBadgeCollision(e.clientX, e.clientY);
    });

    window.addEventListener('mousedown', (e) => {
      cursor.style.transform = 'scale(0.85)';
      spawnClickRipple(e.clientX, e.clientY);
    });
    window.addEventListener('mouseup', () => { cursor.style.transform = 'scale(1)'; });
  };

  if (document.readyState === 'loading') window.addEventListener('DOMContentLoaded', initOverlays);
  else initOverlays();
})();
