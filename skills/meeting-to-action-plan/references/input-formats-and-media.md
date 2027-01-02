# Input Formats, Media Ingestion & Speaker Handling

Read this when the input is audio/video, the transcript has no or generic speaker labels, or something fails in `ingest_media.py` / `parse_transcript.py`.

## Contents
1. Supported inputs
2. Getting a transcript from common sources
3. Speech-to-text engines and quality
4. Speaker attribution rules (the part that protects people from wrong assignments)
5. Privacy
6. Troubleshooting

## 1. Supported inputs

| Input | Handled by | Notes |
|---|---|---|
| `.mp4 .mkv .mov .webm .avi` video | `ingest_media.py` | Embedded text captions used if present; otherwise audio is extracted (video stream discarded). |
| `.mp3 .m4a .wav .ogg .opus .aac .flac .amr .3gp` audio | `ingest_media.py` | WhatsApp/Telegram voice notes (`.opus`/`.ogg`/`.m4a`) and phone recordings work; anything ffmpeg can decode. |
| `.srt .vtt` | `parse_transcript.py` | `<v Name>` voice tags, `Name:` prefixes, multi-speaker cues, VTT NOTE/STYLE blocks handled. |
| `.json` | `parse_transcript.py` | Whisper / faster-whisper / WhisperX / OpenAI `verbose_json` (dict with `segments`, or a bare list); AssemblyAI (`utterances`, ms); Deepgram (`results.utterances`); whisper.cpp (`transcription`). The vendor layouts other than Whisper were written from the documented shapes and are best-effort: if one misparses, convert it to a Whisper-style `segments` list. |
| `.txt .md .docx` | `parse_transcript.py` | `[00:14:22] Budi: ...`, `14:22 - 15:05 | Budi: ...`, Otter/Zoom style (`Budi Santoso  0:14` then text), `Budi: ...` with **no** timestamps (timing is then estimated and flagged). `.docx` is read as paragraphs. |

Timestamps `MM:SS` are read as minutes:seconds. Wall-clock logs (`10:05:23`) need `--rebase` (subtract the first time) or `--time-offset`.

## 2. Getting a transcript from common sources

Prefer the meeting platform's own transcript when it exists: it usually carries real speaker names, which no offline engine can match.
- **Zoom / Google Meet / Microsoft Teams**: export or download the transcript (VTT/TXT/DOCX) from the meeting's recording page; enabling "audio transcript" before recording is what produces it.
- **Otter and similar notetakers**: export TXT or SRT.
- **Phone / WhatsApp voice notes**: give the audio file straight to `ingest_media.py`.
- **A video that has captions** (mkv/mp4 with a subtitle track): `ingest_media.py` finds and uses them automatically; `--probe-only` shows what the container holds.
- **Online videos**: the user can download audio themselves (`yt-dlp -x --audio-format wav <url>`) and pass the file. Don't attempt downloads from the sandbox.

## 3. Speech-to-text engines and quality

Auto order: whisperx (only with `--diarize`) -> faster-whisper -> openai-whisper -> whisper.cpp -> OpenAI-compatible API (only with `--allow-cloud`).
- **faster-whisper** (`python3 -m venv .venv-stt && .venv-stt/bin/pip install faster-whisper`): local, runs on CPU, fastest to set up. Models download on first use.
- **openai-whisper** (`.venv-stt/bin/pip install openai-whisper`, needs ffmpeg): local, slower on CPU.
- **whisper.cpp**: install `whisper-cli`, pass `--whisper-cpp-model /path/ggml-<size>.bin`.
- **Anything else** (Vosk, a company ASR tool, OS dictation tools): `--backend command --cmd "mytool {input} {output}" --cmd-output-ext srt|vtt|json`. `{lang}` is also available.
- **Cloud**: `--allow-cloud` with `OPENAI_API_KEY` (or another `--api-key-env`/`--api-base` for OpenAI-compatible servers; `--api-base` requires `https://` for non-loopback hosts and allows `http://` only for `localhost`, `127.0.0.1`, or `::1`). Audio is split into 10-minute chunks. Only with explicit user consent.

Quality levers, in order of impact: correct `--language`, a bigger model (`medium`/`large-v3` for Indonesian or accented English), `--participants` and `--glossary` to bias spelling of names and jargon, `--normalize` for quiet recordings. Mixed Indonesian/English (code-switching) is the hardest case: expect some English terms spelled phonetically and some Indonesian words mangled. That is why quotes in the report are copied from the recognized text as-is and why low-`asr_conf` names/dates are routed to review.

Per-segment `asr_conf` is `exp(avg_logprob)`: a rough 0-1 indicator, not a calibrated probability. Treat < 0.6 as "double-check".

Limits: the diarization path (`--diarize`) depends on whisperx and a Hugging Face token passed via environment variable (`--hf-token-env`, default `HF_TOKEN`) with the pyannote model terms accepted; library APIs change between versions, so if it fails the script continues without speaker labels and says so. Long files take real time on CPU (roughly real-time or slower for `medium`+).

## 4. Speaker attribution rules

Plain speech recognition does not know who is talking. Wrongly assigning a task to the wrong person is worse than leaving it unassigned, so:

1. **Labeled speakers** (named): trust labels; the turn's speaker is the owner of "I'll do it".
2. **Generic labels** (`SPEAKER_00`, `Speaker A`): ask the user for the mapping (one message, all speakers), re-run `parse_transcript.py --speaker-map`. Until then no owners.
3. **No labels**: an owner is acceptable only when the **text names them** in the quoted turns or in the turn immediately before them (the validator checks exactly this, by locating the quote in the transcript):
   - "Budi will fix the leak by Friday." -> Budi (explicit).
   - "Budi, can you fix X?" followed by an unlabeled "Yes, I'll take it." -> Budi, via direct address; confidence <= 0.8 and say "owner inferred from direct address; speaker unlabeled" in the rationale.
   - A bare "I'll do it" / "Saya yang ambil" with no addressee -> `[NEEDS-REVIEW]`, `Missing field: assignee`, question "Who said this?".
4. **Never** infer identity from role, topic expertise, how often someone talks, or voice.
5. `validate_meeting.py` enforces this: when the speakers in those turns are all unlabeled and the assignee isn't named there, it fails the report. A name that only appears *later* (or in an unrelated sentence) does not count: unlabeled "I can do that next week" followed by "Siti mentioned she'll review..." is still unowned.

## 5. Privacy

Everything runs locally by default (ffmpeg + local engines + stdlib scripts); nothing is uploaded. Cloud transcription exists for users without a local engine, behind `--allow-cloud`, and should be offered only as an explicit choice ("this sends the audio to <provider>"). The HTML dashboard loads Mermaid from a CDN (diagrams show as source text when offline; pass `--mermaid-url` to host your own); the recording itself never leaves the browser.

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ingest_media.py` exit 6 | ffmpeg/ffprobe missing: `apt install ffmpeg`, `brew install ffmpeg`, or `winget install Gyan.FFmpeg`. Or skip media entirely and use the platform transcript. |
| exit 5 | No engine installed. Pick from the printed list; the extracted wav is kept. |
| exit 7 | No audio stream, or `--audio-track` out of range (`--probe-only` shows the count). |
| Transcript is empty/garbled | Silent or very noisy audio: try `--normalize`, a larger `--model`, the right `--language`. |
| Parser exit 3 | Unrecognized layout. Look at the first lines; if it is "Name: text" prose it parses without timestamps, otherwise convert to SRT/VTT. |
| Click-to-seek is off by a constant | Recording was trimmed or the log is wall-clock: `--rebase` at parse time, or `--offset` at render time / the Offset box in the page. |
| Click-to-seek drifts progressively | Timestamps were estimated (input had none). Expected. |
| Roster contains a strange "speaker" | A line like "Note: ..." was read as a label. Check `speaker_utterance_counts`; real speakers talk more than once. Fix with `--participants` or edit the input. |
