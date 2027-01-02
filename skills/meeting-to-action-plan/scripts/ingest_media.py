#!/usr/bin/env python3
"""
ingest_media.py - Turn a recording (meeting video, phone recording, WhatsApp voice
note, podcast-style audio...) into a Whisper-style transcript JSON that
parse_transcript.py understands.

Pipeline
  1. ffprobe  : duration, audio/video/subtitle streams, recording date (creation_time)
  2. Subtitles: if the container already carries TEXT captions (common for Meet/Teams/
                Zoom exports and mkv/mp4 files), use them - faster and more accurate than ASR.
  3. Audio    : ffmpeg -> mono 16 kHz PCM wav (what Whisper-family models expect).
  4. ASR      : first available backend (see --backend). Local engines never send audio
                anywhere. Cloud/API transcription ONLY runs with --allow-cloud.
  5. Output   : <workdir>/<name>.transcript.json  {"meta": {...}, "language": ..., "segments": [...]}

Backends (auto order): whisperx (only with --diarize) -> faster-whisper -> openai-whisper
  -> whisper.cpp CLI -> openai-compatible API (needs --allow-cloud + API key).
  `--backend command --cmd "mytool {input} {output}"` plugs in ANY other engine
  (vosk, macOS/Windows speech tools, a company ASR CLI) that writes .json/.srt/.vtt.
  `--extract-only` just produces the wav so you can transcribe it elsewhere.

Speaker labels: plain Whisper does not identify speakers. Without --diarize the segments
carry no speaker and downstream steps must not guess who said what.

Exit codes: 0 ok | 1 input missing | 5 no ASR backend available | 6 ffmpeg missing |
            7 no audio stream | 8 backend failed
Python 3.8+; stdlib only (ASR engines are optional extras).
"""

import argparse
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_transcript as pt  # noqa: E402  (sibling module: format parsers)

TEXT_SUB_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_api_base(url: str) -> str:
    """Require https:// for non-loopback hosts; allow http:// only on loopback."""
    parsed = urllib.parse.urlparse(url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError(f"invalid --api-base URL '{url}': missing host")
    if scheme == "https":
        return url
    if scheme == "http" and host in LOOPBACK_HOSTS:
        return url
    raise ValueError(
        f"insecure --api-base '{url}': https:// is required for non-loopback hosts "
        "(http:// is allowed only for localhost, 127.0.0.1, or ::1)"
    )


class BackendError(RuntimeError):
    pass


def log(msg):
    print(msg, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# ffmpeg helpers
# --------------------------------------------------------------------------- #
def need_ffmpeg():
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    log("Error: ffmpeg/ffprobe not found.\n"
        "  Linux : apt install ffmpeg (or your package manager)\n  macOS : brew install ffmpeg\n"
        "  Windows: winget install Gyan.FFmpeg\n"
        "No install possible? Export the transcript from your meeting tool (Zoom/Meet/Teams/Otter) "
        "and pass that file to parse_transcript.py instead.")
    raise SystemExit(6)


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    data = json.loads(out.stdout.decode("utf-8", "replace"))
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    video = [s for s in streams if s.get("codec_type") == "video" and
             s.get("disposition", {}).get("attached_pic", 0) != 1]
    subs = []
    n = 0
    for s in streams:
        if s.get("codec_type") == "subtitle":
            subs.append({"sub_index": n, "codec": s.get("codec_name"),
                         "language": (s.get("tags") or {}).get("language"),
                         "text_based": s.get("codec_name") in TEXT_SUB_CODECS})
            n += 1
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    recorded = tags.get("creation_time") or tags.get("date") or tags.get("com.apple.quicktime.creationdate")
    try:
        duration = float(fmt.get("duration") or 0)
    except ValueError:
        duration = 0.0
    return {"duration_sec": round(duration, 1), "audio_streams": len(audio), "has_video": bool(video),
            "subtitle_streams": subs, "recorded_at": recorded, "container": fmt.get("format_name")}


def extract_audio(src: Path, dst: Path, track: int, normalize: bool):
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-map", f"0:a:{track}",
           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"]
    if normalize:  # helps quiet phone / far-field recordings
        cmd += ["-af", "highpass=f=80,dynaudnorm"]
    run(cmd + [str(dst)])


def extract_subtitles(src: Path, sub_index: int, dst: Path):
    run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-map", f"0:s:{sub_index}", str(dst)])


def split_audio(wav: Path, seconds: int, outdir: Path) -> list:
    pattern = outdir / "chunk_%04d.wav"
    run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(wav), "-f", "segment",
         "-segment_time", str(seconds), "-c", "copy", str(pattern)])
    return sorted(outdir.glob("chunk_*.wav"))


# --------------------------------------------------------------------------- #
# ASR backends: each returns (segments, language_or_None)
# segments: [{"start": float, "end": float, "text": str, "avg_logprob"?: float, "speaker"?: str}]
# --------------------------------------------------------------------------- #
def build_prompt(args) -> str:
    bits = []
    if args.participants:
        bits.append("Meeting participants: " + args.participants + ".")
    if args.glossary:
        bits.append("Terms: " + args.glossary + ".")
    return " ".join(bits)[:600]


def lang_arg(args):
    return None if args.language in (None, "", "auto") else args.language


def asr_faster_whisper(wav, args, workdir):
    from faster_whisper import WhisperModel  # type: ignore
    model = WhisperModel(args.model, device="auto", compute_type=args.compute_type)
    segs, info = model.transcribe(str(wav), language=lang_arg(args), vad_filter=True,
                                  initial_prompt=build_prompt(args) or None, beam_size=5)
    out = [{"start": s.start, "end": s.end, "text": s.text.strip(), "avg_logprob": getattr(s, "avg_logprob", None)}
           for s in segs]
    return out, getattr(info, "language", None)


def asr_openai_whisper(wav, args, workdir):
    import whisper  # type: ignore
    model = whisper.load_model(args.model)
    res = model.transcribe(str(wav), language=lang_arg(args), initial_prompt=build_prompt(args) or None,
                           verbose=False)
    out = [{"start": s["start"], "end": s["end"], "text": s["text"].strip(), "avg_logprob": s.get("avg_logprob")}
           for s in res.get("segments", [])]
    return out, res.get("language")


def asr_whisper_cpp(wav, args, workdir):
    binary = next((b for b in ("whisper-cli", "whisper-cpp") if shutil.which(b)), None)
    model = args.whisper_cpp_model or os.environ.get("WHISPER_CPP_MODEL")
    if not binary:
        raise BackendError("whisper.cpp CLI (whisper-cli / whisper-cpp) not on PATH")
    if not model:
        raise BackendError("whisper.cpp needs --whisper-cpp-model /path/ggml-*.bin (or env WHISPER_CPP_MODEL)")
    prefix = workdir / "wcpp"
    cmd = [binary, "-m", model, "-f", str(wav), "-oj", "-of", str(prefix), "-l", args.language or "auto"]
    try:
        run(cmd)
    except subprocess.CalledProcessError as exc:
        raise BackendError(exc.stderr.decode("utf-8", "replace")[-400:])
    utts, extra = pt.parse_json_transcript(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
    return [{"start": u["start"], "end": u["end"], "text": u["text"]} for u in utts], extra.get("language")


def asr_command(wav, args, workdir):
    if not args.cmd:
        raise BackendError("--backend command requires --cmd 'tool {input} {output}'")
    out_file = workdir / f"cmd_out.{args.cmd_output_ext}"
    cmd = [part.format(input=str(wav), output=str(out_file), lang=args.language or "auto")
           for part in shlex.split(args.cmd)]
    try:
        run(cmd)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise BackendError(str(getattr(exc, "stderr", exc))[-400:])
    if not out_file.exists():
        raise BackendError(f"command did not create {out_file}")
    raw = out_file.read_text(encoding="utf-8", errors="replace")
    if args.cmd_output_ext == "json":
        utts, extra = pt.parse_json_transcript(raw)
    else:
        utts, extra = pt.parse_srt_or_vtt(raw), {}
    return ([{"start": u["start"], "end": u["end"] or u["start"] + 3, "text": u["text"],
              **({"speaker": u["speaker"]} if u["speaker"] != pt.UNKNOWN else {})} for u in utts],
            extra.get("language"))


def _multipart(fields: dict, file_field: str, file_path: Path):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
                  f'filename="{file_path.name}"\r\nContent-Type: audio/wav\r\n\r\n').encode())
    parts.append(file_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def asr_openai_compatible(wav, args, workdir):
    """Any OpenAI-compatible /audio/transcriptions endpoint (OpenAI, Groq, local servers)."""
    try:
        api_base = validate_api_base(args.api_base)
    except ValueError as exc:
        raise BackendError(str(exc))
    key = os.environ.get(args.api_key_env)
    if not key:
        raise BackendError(f"environment variable {args.api_key_env} is not set")
    chunk_s = 600  # 10 min of 16 kHz mono wav ~ 19 MB, under the usual 25 MB upload cap
    chunks = split_audio(wav, chunk_s, workdir)
    segs, language = [], None
    for i, ch in enumerate(chunks):
        log(f"  uploading chunk {i + 1}/{len(chunks)} ...")
        fields = [("model", args.api_model), ("response_format", "verbose_json"),
                  ("timestamp_granularities[]", "segment")]
        if lang_arg(args):
            fields.append(("language", lang_arg(args)))
        if build_prompt(args):
            fields.append(("prompt", build_prompt(args)))
        body, ctype = _multipart(fields, "file", ch)
        req = urllib.request.Request(api_base.rstrip("/") + "/audio/transcriptions", data=body,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=900) as resp:
                data = json.load(resp)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            raise BackendError(f"API request failed: {exc}")
        language = language or data.get("language")
        off = i * chunk_s
        got = data.get("segments") or []
        for s in got:
            segs.append({"start": s["start"] + off, "end": s["end"] + off, "text": str(s.get("text", "")).strip(),
                         "avg_logprob": s.get("avg_logprob")})
        if not got and data.get("text"):  # model returned text only: one coarse segment per chunk
            segs.append({"start": off, "end": off + chunk_s, "text": data["text"].strip()})
    return segs, language


def asr_whisperx(wav, args, workdir):
    """Best-effort diarization (needs whisperx + a Hugging Face token with pyannote terms accepted)."""
    import whisperx  # type: ignore
    token = os.environ.get(args.hf_token_env)
    if not token:
        raise BackendError(
            f"diarization needs environment variable {args.hf_token_env} with the pyannote model terms accepted"
        )
    try:
        import torch  # type: ignore
        device = "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:  # noqa: BLE001
        device = "cpu"
    compute = "float16" if device == "cuda" else "int8"
    audio = whisperx.load_audio(str(wav))
    model = whisperx.load_model(args.model, device, compute_type=compute, language=lang_arg(args))
    result = model.transcribe(audio, batch_size=8)
    language = result.get("language")
    try:
        am, meta = whisperx.load_align_model(language_code=language, device=device)
        result = whisperx.align(result["segments"], am, meta, audio, device)
    except Exception as exc:  # noqa: BLE001
        log(f"  (alignment skipped: {exc})")
    Diar = getattr(whisperx, "DiarizationPipeline", None)
    if Diar is None:
        from whisperx.diarize import DiarizationPipeline as Diar  # type: ignore
    try:
        pipe = Diar(use_auth_token=token, device=device)
    except TypeError:
        pipe = Diar(token=token, device=device)
    kwargs = {}
    if args.num_speakers:
        kwargs["num_speakers"] = args.num_speakers
    dia = pipe(audio, **kwargs)
    result = whisperx.assign_word_speakers(dia, result)
    out = [{"start": s["start"], "end": s["end"], "text": s["text"].strip(), "speaker": s.get("speaker")}
           for s in result["segments"]]
    return out, language


def available_backends(args):
    def has(mod):
        import importlib.util
        try:
            return importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            return False
    order = []
    if args.diarize and has("whisperx"):
        order.append(("whisperx", asr_whisperx))
    if has("faster_whisper"):
        order.append(("faster-whisper", asr_faster_whisper))
    if has("whisper"):
        order.append(("openai-whisper", asr_openai_whisper))
    if any(shutil.which(b) for b in ("whisper-cli", "whisper-cpp")) and (
            args.whisper_cpp_model or os.environ.get("WHISPER_CPP_MODEL")):
        order.append(("whisper-cpp", asr_whisper_cpp))
    if args.allow_cloud and os.environ.get(args.api_key_env):
        order.append(("openai-compatible-api", asr_openai_compatible))
    return order


NAMED = {"whisperx": asr_whisperx, "faster-whisper": asr_faster_whisper, "openai-whisper": asr_openai_whisper,
         "whisper-cpp": asr_whisper_cpp, "command": asr_command, "openai-compatible-api": asr_openai_compatible}


def no_backend_message(wav_path):
    return (
        "No speech-to-text engine is available here. Pick one:\n"
        "  A) Local, private (recommended):  python3 -m venv .venv-stt && .venv-stt/bin/pip install faster-whisper\n"
        "                                    (CPU is fine; --model small/medium)\n"
        "  B) whisper.cpp:                   install whisper-cli + download a ggml model, pass --whisper-cpp-model\n"
        "  C) Cloud API (audio leaves your machine!):  export OPENAI_API_KEY=...  then re-run with --allow-cloud\n"
        "  D) Any other tool:                --backend command --cmd 'mytool {input} {output}' --cmd-output-ext srt\n"
        "  E) No install at all:             get the transcript from Zoom/Meet/Teams/Otter or your phone's\n"
        "                                    transcription feature and give that file to parse_transcript.py\n"
        + (f"The extracted 16 kHz mono audio is ready for any tool: {wav_path}\n" if wav_path else ""))


# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Audio/video -> transcript JSON for the meeting-to-action-plan skill.",
        allow_abbrev=False,
    )
    ap.add_argument("media", help="audio/video file (mp4 mkv mov webm mp3 m4a wav ogg opus aac flac amr ...)")
    ap.add_argument("--workdir", default="./meeting-work", help="where outputs go (default ./meeting-work)")
    ap.add_argument("--output", help="transcript JSON path (default <workdir>/<name>.transcript.json)")
    ap.add_argument("--language", default="auto", help="auto | id | en | ... (auto-detect can flip on mixed ID/EN; "
                                                      "set the main language when you know it)")
    ap.add_argument("--backend", default="auto", choices=["auto", *NAMED.keys()])
    ap.add_argument("--model", default="small", help="Whisper size: tiny/base/small/medium/large-v3 "
                                                    "(medium+ is noticeably better for Indonesian)")
    ap.add_argument("--compute-type", default="int8", help="faster-whisper compute type (int8 = fast on CPU)")
    ap.add_argument("--participants", help='names, comma-separated; biases ASR spelling ("Budi Santoso, Siti Rahma")')
    ap.add_argument("--glossary", help='jargon/product names, comma-separated ("Redis, checkout service, Kubernetes")')
    ap.add_argument("--diarize", action="store_true", help="try speaker diarization (whisperx + HF token)")
    ap.add_argument("--hf-token-env", default="HF_TOKEN",
                    help="Environment variable holding the Hugging Face token for pyannote (default: HF_TOKEN)")
    ap.add_argument("--num-speakers", type=int, help="known number of speakers (helps diarization)")
    ap.add_argument("--audio-track", type=int, default=0, help="which audio track to use (multi-track recordings)")
    ap.add_argument("--normalize", action="store_true", help="denoise-ish loudness normalization for quiet recordings")
    ap.add_argument("--force-asr", action="store_true", help="ignore embedded subtitles and run speech recognition")
    ap.add_argument("--extract-only", action="store_true", help="only write the 16 kHz wav, no transcription")
    ap.add_argument("--probe-only", action="store_true", help="print ffprobe summary as JSON and exit")
    ap.add_argument("--keep-audio", action="store_true", help="keep the extracted wav next to the transcript")
    ap.add_argument("--allow-cloud", action="store_true",
                    help="permit sending audio to an external API. Ask the user first: meetings are often confidential.")
    ap.add_argument("--api-base", default="https://api.openai.com/v1")
    ap.add_argument("--api-model", default="whisper-1")
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY")
    ap.add_argument("--whisper-cpp-model", help="path to ggml model for whisper.cpp")
    ap.add_argument("--cmd", help="command template for --backend command; use {input} {output} {lang}")
    ap.add_argument("--cmd-output-ext", default="json", choices=["json", "srt", "vtt"])
    args = ap.parse_args()

    try:
        validate_api_base(args.api_base)
    except ValueError as exc:
        log(f"Error: {exc}")
        return 2

    src = Path(args.media)
    if not src.exists():
        log(f"Error: '{src}' not found.")
        return 1
    need_ffmpeg()
    try:
        info = probe(src)
    except subprocess.CalledProcessError as exc:
        log(f"Error: ffprobe could not read '{src.name}': {exc.stderr.decode('utf-8', 'replace')[-300:]}")
        return 1
    if args.probe_only:
        print(json.dumps(info, indent=2))
        return 0

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    stem = src.stem
    out_path = Path(args.output) if args.output else workdir / f"{stem}.transcript.json"
    meta = {"source_media": str(src), "has_video": info["has_video"], "duration_sec": info["duration_sec"],
            "recorded_at": info["recorded_at"], "diarized": False, "participants": args.participants,
            "glossary": args.glossary}

    def write(segments, language, backend, model=None, subs=False):
        labels = any(s.get("speaker") for s in segments)
        meta.update({"backend": backend, "model": model, "language": language,
                     "diarized": backend == "whisperx" and labels,   # real speaker diarization
                     "has_speaker_labels": labels,                   # names may also come from captions
                     "subtitle_source": subs})
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"meta": meta, "language": language, "segments": segments},
                                       indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"[OK] {len(segments)} segments via {backend}; speaker labels: {'yes' if labels else 'none'}")
        print(f"TRANSCRIPT_JSON={out_path}")
        log("Next: python3 scripts/parse_transcript.py " + shlex.quote(str(out_path)) +
            " --anchor-date YYYY-MM-DD --output " + shlex.quote(str(workdir / "parsed_meeting.json")))
        return 0

    # 1) embedded text subtitles are the cheapest, most accurate route
    if not args.force_asr and not args.extract_only:
        for sub in info["subtitle_streams"]:
            if not sub["text_based"]:
                continue
            vtt = workdir / f"{stem}.embedded.vtt"
            try:
                extract_subtitles(src, sub["sub_index"], vtt)
                utts = pt.parse_srt_or_vtt(vtt.read_text(encoding="utf-8", errors="replace"))
            except subprocess.CalledProcessError:
                continue
            if utts:
                log(f"Using embedded {sub.get('language') or 'unknown-language'} subtitles ({sub['codec']}). "
                    "Pass --force-asr to transcribe the audio instead.")
                segs = [{"start": u["start"], "end": u["end"], "text": u["text"],
                         **({"speaker": u["speaker"]} if u["speaker"] != pt.UNKNOWN else {})} for u in utts]
                return write(segs, sub.get("language"), "embedded-subtitles", subs=True)

    # 2) audio extraction
    if info["audio_streams"] == 0:
        log("Error: no audio stream found in this file.")
        return 7
    if args.audio_track >= info["audio_streams"]:
        log(f"Error: --audio-track {args.audio_track} but the file has {info['audio_streams']} audio stream(s).")
        return 7
    wav = workdir / f"{stem}.16k.wav"
    log(f"Extracting audio ({info['duration_sec']:.0f}s{', video stripped' if info['has_video'] else ''}) ...")
    try:
        extract_audio(src, wav, args.audio_track, args.normalize)
    except subprocess.CalledProcessError as exc:
        log(f"Error: ffmpeg failed: {exc.stderr.decode('utf-8', 'replace')[-300:]}")
        return 8
    if args.extract_only:
        print(f"AUDIO_WAV={wav}")
        return 0

    # 3) speech recognition
    backends = ([(args.backend, NAMED[args.backend])] if args.backend != "auto" else available_backends(args))
    if not backends:
        log(no_backend_message(wav))
        return 5
    if args.diarize and backends[0][0] != "whisperx":
        log("Note: --diarize requested but whisperx is unavailable; continuing WITHOUT speaker labels.")
    last_err = None
    for name, fn in backends:
        log(f"Transcribing with {name} (model={args.model}, language={args.language}) ...")
        try:
            segs, language = fn(wav, args, workdir)
        except (BackendError, ImportError) as exc:
            last_err = f"{name}: {exc}"
            log(f"  {name} failed ({exc}); trying next backend ...")
            continue
        except Exception as exc:  # noqa: BLE001  (engine-specific failures)
            last_err = f"{name}: {exc}"
            log(f"  {name} crashed ({exc}); trying next backend ...")
            continue
        segs = [s for s in segs if s.get("text")]
        for s in segs:
            s["start"], s["end"] = round(float(s["start"]), 2), round(float(s["end"]), 2)
            if s.get("avg_logprob") is None:
                s.pop("avg_logprob", None)
            else:
                s["asr_conf"] = round(math.exp(s.pop("avg_logprob")), 2)
        if not segs:
            last_err = f"{name}: produced no speech (silent or unintelligible audio?)"
            log("  " + last_err)
            continue
        rc = write(segs, language, name, model=args.model)
        if not args.keep_audio:
            try:
                wav.unlink()
            except OSError:
                pass
        return rc
    log(f"Error: every backend failed. Last error: {last_err}\n" + no_backend_message(wav))
    return 8


if __name__ == "__main__":
    sys.exit(main())
