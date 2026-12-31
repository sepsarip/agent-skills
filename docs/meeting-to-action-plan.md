# Meeting to Action Plan & Scheduler Skill

Convert meeting recordings (audio/video) and raw transcripts (`.srt`, `.vtt`, Whisper/WhisperX/AssemblyAI/Deepgram `.json`, Otter/Zoom/Teams `.txt`/`.docx`, plain text) into timestamp-grounded decision logs, state-aware action plans, RACI matrices, and calendar-ready schedules.

## Installation

```bash
npx skills add sepsarip/agent-skills --skill meeting-to-action-plan
```

## Prerequisites

- **Runtime (transcripts)**: Python 3.8+ (standard library only, zero `pip` dependencies).
- **Optional (audio/video media)**: `ffmpeg` + `ffprobe`, and a local speech-to-text engine (`faster-whisper` / `openai-whisper` installed in an isolated venv such as `.venv-stt/bin/pip`, `whisper.cpp`, or custom CLI via `--backend command`). Diarization reads its Hugging Face token from the environment via `--hf-token-env` (default `HF_TOKEN`), and cloud `--api-base` requires `https://` for non-loopback hosts. See [`references/input-formats-and-media.md`](../skills/meeting-to-action-plan/references/input-formats-and-media.md).

## Overview

Standard AI meeting summarizers suffer from three critical failure modes:
1. **Unanchored Claims & Speaker Hallucinations**: Action items are listed without exact audio timestamps (`[HH:MM:SS - HH:MM:SS]`) or verbatim quotes, forcing teams to re-listen to hour-long recordings when disputes arise.
2. **Stale Decision Retrieval**: Early proposals at minute 10 that get overturned at minute 45 are mistakenly recorded as final decisions.
3. **Unresolved Relative Dates**: Spoken deadlines like *"next Friday"* or *"in two weeks"* remain vague text instead of normalized ISO 8601 calendar dates (`YYYY-MM-DD`).

The `meeting-to-action-plan` skill solves this using a **Locate-then-Extract** architecture grounded in empirical meeting intelligence research (*QMSum*, *Asthana et al.*, *EvoWiki*). Every decision and task carries a lifecycle provenance tag (`[ACTIVE]`, `[OVERTURNED]`, or `[NEEDS-REVIEW]`) anchored to exact audio timestamps.

## Key Features

- **Audio/Video Media Ingestion (`ingest_media.py`)**: Extracts embedded text captions when available, otherwise converts to mono 16 kHz audio and runs the first available local STT engine (`faster-whisper` -> `openai-whisper` -> `whisper.cpp` -> custom CLI). Cloud APIs are never used without explicit `--allow-cloud`.
- **Click-to-Seek Audio Timestamp Grounding**: Every decision and task is cited as `@[HH:MM:SS - HH:MM:SS]`. In the HTML dashboard, loading a local audio/video file lets users click any timestamp badge to immediately jump and play that exact second.
- **Dynamic State Overwriting (EvoWiki Protocol)**: Tracks intra-meeting micro-evolution (`Proposal -> Debate -> Final Resolution`), marking superseded proposals as `[OVERTURNED]` while keeping final decisions `[ACTIVE]`.
- **Deterministic Temporal Normalization**: `parse_transcript.py` generates a 30-day calendar lookup table anchored to the meeting date ($T_{\text{meeting}}$), converting relative phrases (*"next Friday"*, *"besok"*) into strict ISO 8601 dates.
- **Human-in-the-Loop Triage Queue**: Ambiguous tasks (`Unassigned` owner, missing deadline, or low confidence) are automatically isolated into a `[NEEDS-REVIEW]` triage table.
- **Cognitive-Friendly Auto-Scheduler**: Generates downloadable `.ics` calendar invites (follow-up slot with 15-minute recovery buffer + tasks) and `.csv` export.

## Skill Architecture

```text
skills/meeting-to-action-plan/
├── SKILL.md                              # Agent instructions, trigger definitions & rules
├── assets/
│   ├── meeting-report-template.md        # Structural Markdown & JSON schema template
│   └── meeting-report-template.html      # Interactive HTML shell with audio seek & .ics/CSV export
├── references/
│   ├── input-formats-and-media.md        # Audio/video engines, diarization, privacy & formats
│   └── temporal-and-state-rules.md       # Locate-then-Extract, State Overwrite & Coreference guide
└── scripts/
    ├── ingest_media.py                   # Audio/video -> transcript JSON (captions + ffmpeg + STT)
    ├── parse_transcript.py               # Transcript normalizer & Anchor Calendar generator
    ├── validate_meeting.py               # Timestamp bounds, quote/owner grounding & JSON validator
    └── render_meeting.py                 # Markdown-to-interactive HTML compiler
```

## Workflow (Steps 0–9)

0. **Pre-flight Check & Input Routing**: Verify `python3` 3.8+ (and `ffmpeg`/`ffprobe` for media inputs); route audio/video to Step 2 and text transcripts directly to Step 3.
1. **Scope, Anchor Date, Language & Privacy**: Choose output format (`meeting-report.md`, `meeting-report.html`, or both), language (`en` or `id`), anchor date ($T_{\text{meeting}}$), time zone, and local-only privacy default.
2. **Ingest Audio/Video** *(skip for text)*: Run `ingest_media.py` to reuse embedded captions or extract 16 kHz mono audio and transcribe locally.
3. **Normalize Transcript & Build Calendar**: Run `parse_transcript.py` to normalize utterances, inspect `speaker_quality` (`named` / `generic` / `none`), and generate the 30-day ISO 8601 lookup calendar.
4. **Locate Utterance Spans**: Scan the compact transcript in ±3-turn (or ±30s) windows for proposals, debates, decisions, commitments, deadlines, and follow-ups.
5. **Apply Transformations**: Perform state overwrite (`[OVERTURNED]` vs. `[ACTIVE]`), coreference resolution, speaker/roster grounding, and calendar-based date normalization.
6. **Draft `meeting-report.md`**: Fill `assets/meeting-report-template.md` with verbatim quotes, citations, RACI table, triage queue, follow-up slot, and constrained JSON.
7. **Validate Report**: Run `validate_meeting.py` until exit `0` (verifies quotes, owners, lifecycle tags, ISO dates, and table/JSON sync).
8. **Render Interactive Dashboard**: Run `render_meeting.py` to compile `meeting-report.html` with click-to-seek playback and `.ics`/`.csv` exports.
9. **Handover**: Summarize `[NEEDS-REVIEW]` items, assumptions, transcript-quality caveats, and output paths.

## Lifecycle & Provenance Rules

| Tag | Definition | Required Evidence |
| :--- | :--- | :--- |
| `[ACTIVE]` | Final, currently valid decision or committed action item. | Timestamp span `@[HH:MM:SS - HH:MM:SS]`, verified speaker, and verbatim quote. |
| `[OVERTURNED]` | Earlier proposal, deadline, or scope replaced later in the meeting. | Initial span `@[HH:MM:SS]` plus overriding span `-> @[HH:MM:SS]` and rationale. |
| `[NEEDS-REVIEW]` | Task with missing assignee (`Unassigned`), missing deadline (`TBD`), or low confidence (`< 0.50`). | Timestamp span `@[HH:MM:SS - HH:MM:SS]` and explicit clarification question. |

## Bundled Scripts

### 1. `ingest_media.py`
Probes audio/video media, extracts embedded captions when present, or extracts 16 kHz mono audio and runs a local STT backend.

```bash
python3 skills/meeting-to-action-plan/scripts/ingest_media.py recording.mp4 \
  --workdir ./meeting-work \
  --language id \
  --participants "Budi Santoso, Siti Rahma"
```

### 2. `parse_transcript.py`
Parses `.srt`, `.vtt`, Whisper/WhisperX/AssemblyAI/Deepgram `.json`, or plain `.txt` transcripts into normalized segments and a 30-day relative calendar table anchored on `--anchor-date`.

```bash
python3 skills/meeting-to-action-plan/scripts/parse_transcript.py transcript.vtt \
  --anchor-date 2026-11-30 \
  --output ./meeting-work/parsed_meeting.json
```

### 3. `validate_meeting.py`
Validates quotes, speaker grounding, timestamp bounds, ISO 8601 dates, coreference clarity, and the embedded Action Item JSON schema.

```bash
python3 skills/meeting-to-action-plan/scripts/validate_meeting.py meeting-report.md \
  --transcript-meta ./meeting-work/parsed_meeting.json
```

### 4. `render_meeting.py`
Compiles `meeting-report.md` into a self-contained interactive `meeting-report.html` dashboard with local audio click-to-seek and `.ics`/`.csv` exports.

```bash
python3 skills/meeting-to-action-plan/scripts/render_meeting.py meeting-report.md \
  --output meeting-report.html \
  --lang id
```

## Usage Example

> *"Turn this meeting recording/transcript into minutes of meeting with active vs. overturned decisions, owner/deadline action items, and a follow-up schedule."*
