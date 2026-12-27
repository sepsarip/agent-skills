import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, spawnSync } from 'node:child_process';
import { fileExists, findFfmpeg } from './discovery.mjs';

export function normalizeSegments(segments = [], maxDurationSec = null) {
  const cleaned = segments
    .map((s) => ({
      start: Math.max(0, Number(s.start) || 0),
      end: Number(s.end) || 0,
      speed: Math.min(4, Math.max(1.1, Number(s.speed) || 1.75)),
    }))
    .map((s) => (maxDurationSec != null ? { ...s, end: Math.min(s.end, maxDurationSec) } : s))
    .filter((s) => s.end - s.start >= 0.4)
    .sort((a, b) => a.start - b.start);

  const merged = [];
  for (const seg of cleaned) {
    const prev = merged[merged.length - 1];
    if (prev && seg.start <= prev.end + 0.05) {
      prev.end = Math.max(prev.end, seg.end);
      prev.speed = Math.max(prev.speed, seg.speed);
    } else {
      merged.push({ ...seg });
    }
  }
  return merged;
}

export function buildSpeedRampFilter(segments = [], totalDurationSec = null) {
  const normalized = normalizeSegments(segments, totalDurationSec);
  if (normalized.length === 0) return null;

  const parts = [];
  let cursor = 0;
  let idx = 0;
  const labels = [];

  for (const seg of normalized) {
    if (seg.start - cursor >= 0.05) {
      const label = `v${idx++}`;
      parts.push(`[0:v]trim=start=${cursor.toFixed(3)}:end=${seg.start.toFixed(3)},setpts=PTS-STARTPTS[${label}]`);
      labels.push(`[${label}]`);
    }
    const fastLabel = `v${idx++}`;
    parts.push(`[0:v]trim=start=${seg.start.toFixed(3)}:end=${seg.end.toFixed(3)},setpts=(PTS-STARTPTS)/${seg.speed.toFixed(3)}[${fastLabel}]`);
    labels.push(`[${fastLabel}]`);
    cursor = seg.end;
  }

  if (totalDurationSec == null || totalDurationSec - cursor >= 0.05) {
    const tailLabel = `v${idx++}`;
    parts.push(`[0:v]trim=start=${cursor.toFixed(3)},setpts=PTS-STARTPTS[${tailLabel}]`);
    labels.push(`[${tailLabel}]`);
  }

  if (labels.length === 1) {
    return `${parts[0].replace(/\[v\d+\]$/, '[outv]')}`;
  }
  return `${parts.join(';')};${labels.join('')}concat=n=${labels.length}:v=1:a=0[outv]`;
}

export function probeDuration(ffmpegBin, inputPath) {
  const ffprobe = ffmpegBin.replace(/ffmpeg(\.exe)?$/, 'ffprobe$1');
  if (fileExists(ffprobe)) {
    const res = spawnSync(ffprobe, ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', inputPath], { encoding: 'utf8', timeout: 30000 });
    const parsed = parseFloat((res.stdout || '').trim());
    if (Number.isFinite(parsed) && parsed > 0) return parsed;
  }
  const res = spawnSync(ffmpegBin, ['-i', inputPath], { encoding: 'utf8', timeout: 30000 });
  const m = (res.stderr || '').match(/Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/);
  if (!m) return null;
  return Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]);
}

export function transcodeVideo(inputPath, outputs, { segments = [], width = 1280, gifFps = 15, ffmpegBin = null, timeoutMs = 180000 } = {}) {
  const outputList = (Array.isArray(outputs) ? outputs : [outputs]).filter(Boolean);
  const ffmpeg = ffmpegBin || findFfmpeg().path;
  const duration = (ffmpeg && segments.length > 0) ? probeDuration(ffmpeg, inputPath) : null;
  const speedFilter = buildSpeedRampFilter(segments, duration);
  const results = [];

  for (const rawOut of outputList) {
    const outPath = path.resolve(rawOut);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const ext = path.extname(outPath).toLowerCase();

    if (ext === '.webm' && !speedFilter && path.extname(inputPath).toLowerCase() === '.webm') {
      fs.copyFileSync(inputPath, outPath);
    } else {
      if (!ffmpeg) throw new Error(`ffmpeg is required to export ${ext} (${outPath})`);
      const args = ['-y', '-i', inputPath];
      if (ext === '.gif') {
        const gifChain = `fps=${gifFps},scale=${width}:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=3`;
        const filter = speedFilter ? `${speedFilter};[outv]${gifChain}[gifv]` : `[0:v]${gifChain}[gifv]`;
        args.push('-filter_complex', filter, '-map', '[gifv]', outPath);
      } else if (ext === '.mp4') {
        if (speedFilter) {
          args.push('-filter_complex', `${speedFilter};[outv]fps=30[mp4v]`, '-map', '[mp4v]');
        } else {
          args.push('-vf', 'fps=30');
        }
        args.push('-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', outPath);
      } else if (ext === '.webm') {
        if (speedFilter) args.push('-filter_complex', speedFilter, '-map', '[outv]');
        args.push('-c:v', 'libvpx-vp9', '-crf', '30', '-b:v', '0', outPath);
      } else {
        throw new Error(`Unsupported output format: ${ext}. Use .mp4, .webm, or .gif`);
      }
      execFileSync(ffmpeg, args, { stdio: 'pipe', timeout: timeoutMs });
    }

    const stat = fs.statSync(outPath);
    if (!stat.size) throw new Error(`Generated output is empty: ${outPath}`);
    results.push({ path: outPath, bytes: stat.size });
  }
  return results;
}
