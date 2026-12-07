#!/usr/bin/env python3
"""
Regression tests for meeting-to-action-plan (stdlib only).  Run:  python3 tests/run_tests.py

Each test pins a behaviour that was once a bug (see the audit notes in the commit/CHANGELOG):
parser format handling, calendar math, validator grounding, renderer output, media ingestion.
Media tests need ffmpeg and are skipped when it is missing.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scripts"
FX = Path(__file__).resolve().parent / "fixtures"
TMP = Path(tempfile.mkdtemp(prefix="mtap-tests-"))
results = []


def run(*args, env=None, cwd=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=e, cwd=cwd)


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   <- {detail}" if (detail and not cond) else ""))


def parse(fixture, *extra, out="p.json"):
    outp = TMP / out
    r = run(S / "parse_transcript.py", FX / fixture, "--anchor-date", "2026-11-30", "--output", outp, *extra)
    return r, (json.loads(outp.read_text(encoding="utf-8")) if outp.exists() and r.returncode == 0 else None)


print("parser")
r, d = parse("sprint.vtt", out="vtt.json")
check("vtt: no stray </v> tags in text", d and all("</v>" not in u["text"] for u in d["utterances"]))
check("vtt: accented speaker name kept", d and "José Álvarez" in d["speakers_detected"])
r, d2 = parse("whisper-list.json")
check("whisper bare-list JSON no longer crashes", r.returncode == 0 and d2 and d2["utterance_count"] == 2, r.stderr[-200:])
r, d3 = parse("plain.txt")
check("plain text: no lines silently dropped (5/5)", d3 and d3["utterance_count"] == 5)
check("plain text: spans do not overlap", d3 and all(a["end_sec"] <= b["start_sec"] for a, b in zip(d3["utterances"], d3["utterances"][1:])))
check("plain text: estimated timestamps are flagged", d3 and any("ESTIMATED" in w for w in d3["warnings"]))
r, d4 = parse("accents.srt")
sp = d4["speakers_detected"] if d4 else []
check("srt: 'José:' recognised, 'Action item:' / 'Rapat dimulai jam 10:' are NOT speakers",
      d4 and "José" in sp and "Siti" in sp and not any("Rapat" in s or "Action" in s for s in sp), str(sp))
r, d5 = parse("otter.txt")
check("otter-style (name+time header, text on next line) parses", d5 and d5["utterance_count"] == 2)
r = run(S / "parse_transcript.py", FX / "sprint.vtt", "--anchor-date", "30-11-2026")
check("malformed --anchor-date is an error (exit 2), not silently replaced", r.returncode == 2)
empty = TMP / "empty.txt"
empty.write_text("")
check("empty input exits 3 (was silent success)", run(S / "parse_transcript.py", empty, "--anchor-date", "2026-11-30").returncode == 3)
media = TMP / "x.m4a"
media.write_bytes(b"")
check("audio passed to the parser exits 4 with guidance", run(S / "parse_transcript.py", media).returncode == 4)

print("calendar")
r = run(S / "parse_transcript.py", FX / "sprint.vtt", "--anchor-date", "2026-12-30", "--output", TMP / "c.json")
cal = json.loads((TMP / "c.json").read_text())["relative_calendar"]
b = {x["date_iso"]: x["relative_bucket"] for x in cal["upcoming_30_days"]}
check("year boundary: Mon 2027-01-04 is next_week (was '+5d')", b["2027-01-04"] == "next_week")
check("this/next weekday lookup in EN and ID", cal["next_weekday"]["selasa"]["date_iso"] == "2027-01-05" and
      cal["this_weekday"]["friday"]["date_iso"] == "2027-01-01")
run(S / "parse_transcript.py", FX / "sprint.vtt", "--anchor-date", "2026-11-28", "--output", TMP / "c2.json")
c2 = json.loads((TMP / "c2.json").read_text())["relative_calendar"]
check("weekend anchor flags end-of-week ambiguity", c2["end_of_week_ambiguous"] and c2["this_weekday"]["friday"]["already_passed"])

print("speaker handling")
(TMP / "wx.json").write_text(json.dumps({"segments": [
    {"start": 0, "end": 3, "text": "Tolong update runbook.", "speaker": "SPEAKER_00"},
    {"start": 3, "end": 5, "text": "Siap.", "speaker": "SPEAKER_01"}]}))
r = run(S / "parse_transcript.py", TMP / "wx.json", "--anchor-date", "2026-11-30", "--output", TMP / "wx.p.json")
check("generic labels (SPEAKER_00) -> speaker_quality generic", json.loads((TMP / "wx.p.json").read_text())["speaker_quality"] == "generic")
r = run(S / "parse_transcript.py", TMP / "wx.json", "--anchor-date", "2026-11-30", "--speaker-map",
        "SPEAKER_00=Budi Santoso;SPEAKER_01=Siti Rahma", "--output", TMP / "wx.p2.json")
check("--speaker-map renames and upgrades to named", json.loads((TMP / "wx.p2.json").read_text())["speaker_quality"] == "named")
(TMP / "aa.json").write_text(json.dumps({"utterances": [{"speaker": "A", "start": 1500, "end": 6200, "text": "Hi there"}]}))
run(S / "parse_transcript.py", TMP / "aa.json", "--anchor-date", "2026-11-30", "--output", TMP / "aa.p.json")
aa = json.loads((TMP / "aa.p.json").read_text())
check("AssemblyAI ms timestamps + generic 'Speaker A'", aa["utterances"][0]["start_sec"] == 1 and aa["speaker_quality"] == "generic")
r, ds = parse("standup-note.json", out="standup.json")
check("name_candidates finds vocative 'Budi' and skips 'CSV', \"I'll\"",
      ds and [n["name"] for n in ds["name_candidates"]] == ["Budi", "Siti"], str(ds and ds["name_candidates"]))

print("validator")
_, dv = parse("sprint.vtt", out="o1.json")


def val(report, meta):
    r = run(S / "validate_meeting.py", report, "--transcript-meta", meta, "--json")
    return json.loads(r.stdout)


v = val(FX / "good-report.md", TMP / "o1.json")
check("correct report passes with zero warnings", v["passed"] and not v["warnings"], str(v))
v = val(FX / "bad-report.md", TMP / "o1.json")
txt = " ".join(v["errors"])
check("fabricated quote is rejected", "quote not found" in txt)
check("OVERTURNED item in dispatch JSON is rejected", "lifecycle_state 'OVERTURNED'" in txt)
check("confidence 7.5 is rejected", "confidence_score" in txt)
check("missing definition_of_done is rejected", "definition_of_done" in txt)
good = (FX / "good-report.md").read_text(encoding="utf-8")


def mutate(old, new):
    p = TMP / "mut.md"
    p.write_text(good.replace(old, new), encoding="utf-8")
    return val(p, TMP / "o1.json")


check("invented assignee is rejected", not mutate('"assignee": "Siti Rahma"', '"assignee": "Rudi Hartono"')["passed"])
check("TRI item leaking into JSON is rejected", not mutate('"task_id": "ACT-02"', '"task_id": "TRI-01"')["passed"])
check("lifecycle tag without citation is rejected",
      not mutate("`[ACTIVE]` `@[00:45:30 - 00:45:50]` | Runbook", "`[ACTIVE]` | Runbook")["passed"])
w = mutate('"due_date_iso": "2026-12-01"', '"due_date_iso": "2026-12-03"')
check("due date contradicting 'besok' warns", w["passed"] and any("relative date" in x for x in w["warnings"]))
_, du = parse("standup-note.json", "--participants", "Budi,Siti", out="o2p.json")
check("undiarized: correctly grounded report passes", val(FX / "undiarized-good-report.md", TMP / "o2p.json")["passed"])
vb = val(FX / "undiarized-bad-report.md", TMP / "o2p.json")
check("undiarized: guessing who said 'I can do that next week' is rejected",
      not vb["passed"] and any("do not guess" in e for e in vb["errors"]), str(vb))

print("renderer")
html_out = TMP / "r.html"
r = run(S / "render_meeting.py", FX / "good-report.md", "--output", html_out, "--lang", "id")
h = html_out.read_text(encoding="utf-8")
body = h[h.index("<main"):h.index("</main>")]
check("no nested badges", not re.search(r'badge[^>]*><span class="badge', body))
check("OVERTURNED '->' span renders as a clickable chip", 'data-ts="00:00:05"' in body and "\u2192" in body)
check("no raw LaTeX in output", "$" not in body)
check("--lang id localizes the UI", 'lang="id"' in h and "Muat rekaman" in h)
data = json.loads(re.search(r'id="report-data">(.*?)</script>', h, re.S).group(1))
check("follow-up slot + tasks extracted for export", data["followup"] and data["followup"]["start"] == "2026-12-14T13:00:00" and len(data["tasks"]) == 2)
check("no unreplaced placeholders in html", not re.findall(r"\{\{[A-Z_]+\}\}", h))
(TMP / "pipe.md").write_text("| A | B |\n| :-- | :-- |\n| x | \"ship A \\| ship B\" |\n", encoding="utf-8")
run(S / "render_meeting.py", TMP / "pipe.md", "--output", TMP / "pipe.html")
check("escaped pipe stays inside one table cell", "ship A | ship B" in (TMP / "pipe.html").read_text(encoding="utf-8"))

print("media ingestion")
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    ff = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=duration=4:size=64x48:rate=5", "-f", "lavfi", "-i",
                         "sine=frequency=440:duration=4", "-i", str(FX / "call.srt"), "-c:v", "mpeg4", "-c:a", "aac",
                         "-c:s", "mov_text", "-metadata", "creation_time=2026-11-30T09:00:00Z", str(TMP / "caps.mp4")])
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=duration=4:size=64x48:rate=5", "-f", "lavfi", "-i",
                         "sine=frequency=440:duration=4", "-c:v", "mpeg4", "-c:a", "aac", str(TMP / "plain.mp4")])
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=duration=2:size=64x48:rate=5", "-c:v", "mpeg4", str(TMP / "silent.mp4")])
    r = run(S / "ingest_media.py", TMP / "caps.mp4", "--workdir", TMP / "w1")
    tj = json.loads((TMP / "w1" / "caps.transcript.json").read_text(encoding="utf-8"))
    check("embedded captions used (no ASR needed)", r.returncode == 0 and tj["meta"]["backend"] == "embedded-subtitles")
    run(S / "parse_transcript.py", TMP / "w1" / "caps.transcript.json", "--output", TMP / "w1" / "p.json")
    pj = json.loads((TMP / "w1" / "p.json").read_text())
    check("anchor date inferred from video metadata and flagged unconfirmed",
          pj["relative_calendar"]["anchor_date_iso"] == "2026-11-30" and pj["relative_calendar"]["anchor_source"] == "media_metadata"
          and not pj["relative_calendar"]["anchor_confirmed"])
    r = run(S / "ingest_media.py", TMP / "plain.mp4", "--workdir", TMP / "w2", "--extract-only")
    wav = TMP / "w2" / "plain.16k.wav"
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels", "-of", "csv=p=0", str(wav)],
                        capture_output=True, text=True).stdout.strip()
    check("extracted audio is 16 kHz mono", pr == "16000,1", pr)
    r = run(S / "ingest_media.py", TMP / "plain.mp4", "--workdir", TMP / "w3", env={"PYTHONPATH": str(TMP / "nomod")})
    check("no ASR engine -> exit 5 with guidance, wav kept", r.returncode == 5 and "faster-whisper" in r.stderr and (TMP / "w3" / "plain.16k.wav").exists())
    check("video without audio -> exit 7", run(S / "ingest_media.py", TMP / "silent.mp4", "--workdir", TMP / "w4").returncode == 7)
    # stub faster_whisper that also verifies it was handed 16 kHz mono audio
    stub = TMP / "stub" / "faster_whisper"
    stub.mkdir(parents=True)
    (stub / "__init__.py").write_text(
        "import wave,types,json\n"
        "class WhisperModel:\n"
        "    def __init__(self,*a,**k): pass\n"
        "    def transcribe(self,path,language=None,vad_filter=False,initial_prompt=None,beam_size=5):\n"
        "        w=wave.open(path); seen=dict(rate=w.getframerate(),ch=w.getnchannels(),lang=language,prompt=initial_prompt)\n"
        f"        open(r'{TMP / 'seen.json'}','w').write(json.dumps(seen))\n"
        "        S=types.SimpleNamespace\n"
        "        return iter([S(start=0.0,end=3.0,text=' Halo semua',avg_logprob=-0.2)]), S(language='id')\n")
    r = run(S / "ingest_media.py", TMP / "plain.mp4", "--workdir", TMP / "w5", "--language", "id", "--participants", "Budi, Siti",
            env={"PYTHONPATH": str(TMP / "stub")})
    seen = json.loads((TMP / "seen.json").read_text()) if (TMP / "seen.json").exists() else {}
    t5 = json.loads((TMP / "w5" / "plain.transcript.json").read_text()) if (TMP / "w5" / "plain.transcript.json").exists() else {}
    check("faster-whisper backend gets 16k mono audio, language and participant prompt",
          r.returncode == 0 and seen.get("rate") == 16000 and seen.get("ch") == 1 and seen.get("lang") == "id"
          and "Budi" in (seen.get("prompt") or ""), str(seen) + r.stderr[-200:])
    check("asr_conf is derived from avg_logprob and no speaker is invented",
          t5.get("segments") and t5["segments"][0].get("asr_conf") == 0.82 and "speaker" not in t5["segments"][0])
    r = run(S / "ingest_media.py", TMP / "plain.mp4", "--workdir", TMP / "w6", env={"OPENAI_API_KEY": "sk-test", "PYTHONPATH": str(TMP / "nomod")})
    check("cloud is never used without --allow-cloud, even with a key present", r.returncode == 5)
else:
    print("  SKIP  ffmpeg not installed: media tests skipped")

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if failed else 0)
