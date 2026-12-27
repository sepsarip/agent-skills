import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';

export function fileExists(targetPath) {
  try {
    return Boolean(targetPath) && fs.statSync(targetPath).isFile();
  } catch {
    return false;
  }
}

export function dirExists(targetPath) {
  try {
    return Boolean(targetPath) && fs.statSync(targetPath).isDirectory();
  } catch {
    return false;
  }
}

function whichBinary(name) {
  const pathEnv = process.env.PATH || '';
  const exts = process.platform === 'win32' ? ['.exe', '.cmd', '.bat', ''] : [''];
  for (const dir of pathEnv.split(path.delimiter)) {
    if (!dir) continue;
    for (const ext of exts) {
      const candidate = path.join(dir, name + ext);
      if (fileExists(candidate)) return candidate;
    }
  }
  return null;
}

function getSearchNodeModulesRoots() {
  const roots = [];
  let cur = process.cwd();
  while (true) {
    roots.push(path.join(cur, 'node_modules'));
    const parent = path.dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  if (process.env.NODE_PATH) {
    for (const entry of process.env.NODE_PATH.split(path.delimiter)) {
      if (entry) roots.push(entry);
    }
  }
  const nodeBinDir = path.dirname(process.execPath);
  roots.push(path.resolve(nodeBinDir, '..', 'lib', 'node_modules'));
  roots.push(path.resolve(nodeBinDir, 'node_modules'));

  const npxCache = path.join(os.homedir(), '.npm', '_npx');
  if (dirExists(npxCache)) {
    try {
      const entries = fs.readdirSync(npxCache)
        .map((d) => ({ path: path.join(npxCache, d, 'node_modules'), mtime: fs.statSync(path.join(npxCache, d)).mtimeMs }))
        .sort((a, b) => b.mtime - a.mtime);
      for (const e of entries) roots.push(e.path);
    } catch { /* ignore unreadable cache */ }
  }
  return [...new Set(roots.filter(dirExists))];
}

function findNodePackage(names) {
  for (const root of getSearchNodeModulesRoots()) {
    for (const pkgName of names) {
      const pkgDir = path.join(root, pkgName);
      const pkgJsonPath = path.join(pkgDir, 'package.json');
      if (!fileExists(pkgJsonPath)) continue;
      try {
        const pkg = JSON.parse(fs.readFileSync(pkgJsonPath, 'utf8'));
        const entry = pkg.exports?.['.']?.import || pkg.exports?.['.']?.default || pkg.module || pkg.main || 'index.js';
        const resolvedEntry = path.resolve(pkgDir, typeof entry === 'string' ? entry : 'index.js');
        if (fileExists(resolvedEntry)) {
          return { name: pkgName, version: pkg.version || 'unknown', entryPath: resolvedEntry, root };
        }
      } catch { /* try next candidate */ }
    }
  }
  return null;
}

function getPlaywrightCacheDirs() {
  const dirs = [];
  if (process.env.PLAYWRIGHT_BROWSERS_PATH && process.env.PLAYWRIGHT_BROWSERS_PATH !== '0') {
    dirs.push(process.env.PLAYWRIGHT_BROWSERS_PATH);
  }
  for (const base of [process.cwd(), path.dirname(process.cwd())]) {
    try {
      for (const entry of fs.readdirSync(base)) {
        if (entry.startsWith('.venv')) dirs.push(path.join(base, entry, 'ms-playwright'));
      }
    } catch { /* ignore */ }
  }
  dirs.push(path.join(os.homedir(), '.cache', 'ms-playwright'));
  if (process.platform === 'darwin') {
    dirs.push(path.join(os.homedir(), 'Library', 'Caches', 'ms-playwright'));
  } else if (process.platform === 'win32' && process.env.LOCALAPPDATA) {
    dirs.push(path.join(process.env.LOCALAPPDATA, 'ms-playwright'));
  }
  return [...new Set(dirs.filter(dirExists))];
}

function findFirstMatchingFile(dir, matchFn, maxDepth = 3) {
  if (maxDepth < 0 || !dirExists(dir)) return null;
  let entries = [];
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return null;
  }
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isFile() && matchFn(entry.name, full)) return full;
  }
  for (const entry of entries) {
    if (entry.isDirectory()) {
      const found = findFirstMatchingFile(path.join(dir, entry.name), matchFn, maxDepth - 1);
      if (found) return found;
    }
  }
  return null;
}

function findBrowsers() {
  const found = [];
  const seen = new Set();
  const add = (kind, browserPath, source, engine) => {
    if (!fileExists(browserPath)) return;
    let real = browserPath;
    try { real = fs.realpathSync(browserPath); } catch { /* keep raw */ }
    if (seen.has(real)) return;
    seen.add(real);
    found.push({ kind, path: browserPath, realPath: real, source, engine });
  };

  for (const envKey of ['DEMO_BROWSER_PATH', 'CHROME_BIN', 'PUPPETEER_EXECUTABLE_PATH', 'PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH']) {
    if (process.env[envKey]) add('custom-chromium', process.env[envKey], `env:${envKey}`, 'chromium');
  }

  for (const cacheDir of getPlaywrightCacheDirs()) {
    let entries = [];
    try { entries = fs.readdirSync(cacheDir).sort().reverse(); } catch { continue; }
    for (const dirName of entries) {
      const subDir = path.join(cacheDir, dirName);
      if (dirName.startsWith('chromium_headless_shell-')) {
        const bin = findFirstMatchingFile(subDir, (n) => n === 'chrome-headless-shell' || n === 'chrome-headless-shell.exe');
        if (bin) add('chromium-headless-shell', bin, `cache:${cacheDir}`, 'chromium');
      } else if (dirName.startsWith('chromium-')) {
        const bin = findFirstMatchingFile(subDir, (n) => n === 'chrome' || n === 'chrome.exe' || n === 'Google Chrome for Testing');
        if (bin) add('playwright-chromium', bin, `cache:${cacheDir}`, 'chromium');
      } else if (dirName.startsWith('firefox-')) {
        const bin = findFirstMatchingFile(subDir, (n) => n === 'firefox' || n === 'firefox.exe');
        if (bin) add('playwright-firefox', bin, `cache:${cacheDir}`, 'firefox');
      } else if (dirName.startsWith('webkit-')) {
        const bin = findFirstMatchingFile(subDir, (n) => n === 'pw_run.sh' || n === 'MiniBrowser');
        if (bin) add('playwright-webkit', bin, `cache:${cacheDir}`, 'webkit');
      }
    }
  }

  const sysBins = [
    ['google-chrome', 'chromium'],
    ['google-chrome-stable', 'chromium'],
    ['chromium', 'chromium'],
    ['chromium-browser', 'chromium'],
    ['brave-browser', 'chromium'],
    ['microsoft-edge', 'chromium'],
    ['msedge', 'chromium'],
    ['firefox', 'firefox'],
  ];
  for (const [name, engine] of sysBins) {
    const p = whichBinary(name);
    if (p) add(`system-${name}`, p, 'PATH', engine);
  }

  const fixedPaths = [
    ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', 'system-chrome', 'chromium'],
    ['/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', 'system-edge', 'chromium'],
    ['/Applications/Brave Browser.app/Contents/MacOS/Brave Browser', 'system-brave', 'chromium'],
    ['/snap/bin/chromium', 'system-chromium', 'chromium'],
  ];
  for (const [p, kind, engine] of fixedPaths) add(kind, p, 'os-default', engine);

  return found;
}

export function findFfmpeg() {
  if (fileExists(process.env.DEMO_FFMPEG_PATH)) {
    return { available: true, path: process.env.DEMO_FFMPEG_PATH, source: 'env:DEMO_FFMPEG_PATH' };
  }
  const sys = whichBinary('ffmpeg');
  if (sys) return { available: true, path: sys, source: 'PATH' };
  for (const cacheDir of getPlaywrightCacheDirs()) {
    try {
      for (const entry of fs.readdirSync(cacheDir).sort().reverse()) {
        if (!entry.startsWith('ffmpeg-')) continue;
        const bin = findFirstMatchingFile(path.join(cacheDir, entry), (n) => n.startsWith('ffmpeg'));
        if (bin) return { available: true, path: bin, source: `cache:${cacheDir}` };
      }
    } catch { /* ignore */ }
  }
  return { available: false, path: null, source: null };
}

function findPythonPlaywright() {
  const candidates = [];
  for (const base of [process.cwd(), path.dirname(process.cwd())]) {
    try {
      for (const entry of fs.readdirSync(base)) {
        if (entry.startsWith('.venv')) {
          const py = path.join(base, entry, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python3');
          if (fileExists(py)) candidates.push(py);
        }
      }
    } catch { /* ignore */ }
  }
  const sysPy = whichBinary('python3');
  if (sysPy) candidates.push(sysPy);

  for (const py of [...new Set(candidates)]) {
    const res = spawnSync(py, ['-c', 'import importlib.util,sys;sys.exit(0 if importlib.util.find_spec("playwright") else 1)'], { timeout: 2500 });
    if (res.status === 0) return { available: true, pythonPath: py };
  }
  return { available: false, pythonPath: null };
}

export function isPlaywrightBrowser(b) {
  return b.engine === 'chromium' || b.kind === 'playwright-firefox' || b.kind === 'playwright-webkit';
}

export function discoverEnvironment({ probePython = false } = {}) {
  const nodeMajor = Number(process.versions.node.split('.')[0]);
  const playwright = findNodePackage(['playwright', 'playwright-core']);
  const puppeteer = findNodePackage(['puppeteer', 'puppeteer-core']);
  const browsers = findBrowsers();
  const ffmpeg = findFfmpeg();
  const hasChromium = browsers.some((b) => b.engine === 'chromium');
  const hasPwBrowser = browsers.some(isPlaywrightBrowser);

  let recommendedDriver = null;
  if (playwright && hasPwBrowser) recommendedDriver = 'playwright';
  else if (puppeteer && (hasChromium || browsers.some((b) => b.engine === 'firefox'))) recommendedDriver = 'puppeteer';
  else if (hasChromium && ffmpeg.available) recommendedDriver = 'native-cdp';

  const pythonPlaywright = (!recommendedDriver || probePython) ? findPythonPlaywright() : { available: false, pythonPath: null };

  return {
    ready: Boolean(recommendedDriver) && nodeMajor >= 18,
    node: { version: process.version, valid: nodeMajor >= 18 },
    recommendedDriver,
    drivers: {
      playwright: playwright ? { available: true, ...playwright } : { available: false },
      puppeteer: puppeteer ? { available: true, ...puppeteer } : { available: false },
      nativeCdp: {
        available: hasChromium && ffmpeg.available,
        detail: hasChromium && ffmpeg.available ? 'Zero-dep Chromium CDP + ffmpeg screencast' : 'Needs any Chromium binary + ffmpeg',
      },
      pythonPlaywright,
    },
    browsers,
    ffmpeg,
    capabilities: {
      webm: Boolean((playwright && hasPwBrowser) || (recommendedDriver && ffmpeg.available)),
      mp4: Boolean(recommendedDriver && ffmpeg.available),
      gif: Boolean(recommendedDriver && ffmpeg.available),
    },
  };
}
