#!/usr/bin/env node
/**
 * Multi-engine, offline-first web demo recording harness.
 * Discovers available browser runtimes (Playwright, Puppeteer, or zero-dep Chromium CDP),
 * system/cached browser binaries, and ffmpeg, then records humanized UI demos to MP4, WebM, or GIF.
 */

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { discoverEnvironment } from './lib/discovery.mjs';
import { buildSpeedRampFilter, normalizeSegments, probeDuration, transcodeVideo } from './lib/ffmpeg.mjs';
import { runWithPlaywright } from './lib/drivers/playwright.mjs';
import { runWithPuppeteer } from './lib/drivers/puppeteer.mjs';
import { runWithNativeCdp } from './lib/drivers/native-cdp.mjs';

export { discoverEnvironment, normalizeSegments, buildSpeedRampFilter, probeDuration, transcodeVideo };

const DEFAULT_VIEWPORT = { width: 1280, height: 720 };

export async function recordDemo(options, scenarioFn) {
  const stagingBase = path.resolve(options.stagingDir || path.resolve('recordings/.temp'));
  const opts = {
    url: options.url || null,
    output: options.output || 'recordings/demo-recording.mp4',
    viewport: options.viewport || DEFAULT_VIEWPORT,
    stepMode: options.stepMode || 'static-bar',
    driver: options.driver || 'auto',
    executablePath: options.executablePath || null,
    stagingDir: stagingBase,
    keepTemp: Boolean(options.keepTemp),
    cdpTimeoutMs: options.cdpTimeoutMs,
  };

  const env = discoverEnvironment();
  if (!env.ready && !opts.executablePath) {
    throw new Error('No compatible browser/driver found. Run with --check-env to inspect missing prerequisites.');
  }

  const candidateDrivers = opts.driver !== 'auto'
    ? [opts.driver]
    : [
        env.drivers.playwright.available && 'playwright',
        env.drivers.puppeteer.available && 'puppeteer',
        env.drivers.nativeCdp.available && 'native-cdp',
      ].filter(Boolean);

  if (candidateDrivers.length === 0) {
    throw new Error('Unable to select automation driver. Run --check-env.');
  }

  const runners = {
    playwright: runWithPlaywright,
    puppeteer: runWithPuppeteer,
    'native-cdp': runWithNativeCdp,
  };

  fs.mkdirSync(stagingBase, { recursive: true });
  const runDir = fs.mkdtempSync(path.join(stagingBase, 'run-'));
  try {
    let capture = null;
    const failures = [];
    for (const drv of candidateDrivers) {
      const fn = runners[drv];
      if (!fn) throw new Error(`Unsupported driver: ${drv}`);
      let ranScenario = false;
      try {
        capture = await fn(env, opts, async (s) => {
          ranScenario = true;
          return scenarioFn(s);
        }, runDir);
        break;
      } catch (err) {
        if (opts.driver !== 'auto' || ranScenario) throw err;
        failures.push(`${drv}: ${err.message}`);
      }
    }
    if (!capture) {
      throw new Error(`All detected drivers failed:\n  ${failures.join('\n  ')}`);
    }

    const outputs = transcodeVideo(capture.rawVideoPath, opts.output, {
      segments: capture.fastSegments,
      width: opts.viewport.width,
      ffmpegBin: env.ffmpeg.path,
    });
    return { driver: capture.driver, fastSegments: capture.fastSegments, outputs };
  } finally {
    if (!opts.keepTemp) {
      fs.rmSync(runDir, { recursive: true, force: true });
      try {
        if (fs.readdirSync(stagingBase).length === 0) {
          fs.rmdirSync(stagingBase);
        }
      } catch { /* non-empty or already removed */ }
    }
  }
}

// --- CLI Entrypoint ---

function printHelp() {
  console.log(`Usage: demo-harness.mjs [options]

Options:
  --check-env              Inspect Node.js, automation drivers, installed browsers, and ffmpeg (JSON).
  --transcode <input>      Transcode an existing WebM/MP4 recording to target format(s).
  --output <path>          Output file path (.mp4, .webm, or .gif). Repeatable.
  --segments <json>        Optional speed-ramp segments JSON: '[{"start":1.0,"end":3.2,"speed":1.75}]'.
  --width <px>             Output GIF scale width (default: 1280).
  --help                   Show this help message.`);
}

async function runCli(argv) {
  if (argv.includes('--help') || argv.includes('-h')) {
    printHelp();
    return;
  }
  if (argv.includes('--check-env')) {
    const env = discoverEnvironment();
    console.log(JSON.stringify(env, null, 2));
    process.exitCode = env.ready ? 0 : 1;
    return;
  }

  const transcodeIdx = argv.indexOf('--transcode');
  if (transcodeIdx !== -1) {
    const input = argv[transcodeIdx + 1];
    if (!input) throw new Error('--transcode requires an input file path.');
    const outputs = [];
    let segments = [];
    let width = 1280;
    for (let i = 0; i < argv.length; i++) {
      if (argv[i] === '--output' && argv[i + 1]) outputs.push(argv[++i]);
      else if (argv[i] === '--segments' && argv[i + 1]) segments = JSON.parse(argv[++i]);
      else if (argv[i] === '--width' && argv[i + 1]) width = Number(argv[++i]);
    }
    if (outputs.length === 0) throw new Error('--transcode requires at least one --output <path>.');
    const res = transcodeVideo(input, outputs, { segments, width });
    console.log(JSON.stringify({ outputs: res }, null, 2));
    return;
  }

  printHelp();
  process.exitCode = 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  runCli(process.argv.slice(2)).catch((err) => {
    console.error(`[demo-harness] ${err.message}`);
    process.exitCode = 1;
  });
}
