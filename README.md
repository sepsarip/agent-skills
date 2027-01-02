# Agent Skills

A collection of modular skills for AI coding agents.

---

## 🚀 Overview

**Agent Skills** provide structured, domain-specific capabilities for AI coding assistants and autonomous agents. Each skill packages specialized expertise, decision trees, and operational workflows into a portable folder format using **progressive disclosure**:

1. **Discovery:** Agents read lightweight metadata (name and description) at startup without filling the context window.
2. **Activation:** When a user prompt matches a skill's triggers or goals, the agent loads the full instructions (`SKILL.md`).
3. **Execution:** The agent follows step-by-step procedures, consults bundled reference materials, and executes tasks deterministically.

---

## 📦 Available Skills

| Skill | Version | Compatibility | Description | Docs |
|---|---|---|---|---|
| [`code-to-business-flow`](skills/code-to-business-flow/SKILL.md) | `0.1.0` | Python 3.8+ (stdlib) | Reverse-engineers application source code into business flows, user journeys, status lifecycles, and business rules with evidence tags and Mermaid diagrams. | [Guide](docs/code-to-business-flow.md) |
| [`dataflow-generator`](skills/dataflow-generator/SKILL.md) | `0.2.1` | Python 3.8+ (stdlib) | Generates verified Data Flow Diagram (DFD) Level 0 & Level 1 specifications, Data Dictionaries, and STRIDE/xDECAF security profiles from URS documents or raw inputs. | [Guide](docs/dataflow-generator.md) |
| [`license-audit`](skills/license-audit/SKILL.md) | `0.2.1` | Python 3.8+ (stdlib), offline by default | Audits third-party dependency (including `vendor/`), font, icon, and asset licenses offline against local artifacts, checks compatibility, flags copyleft/IP risks, and generates remediation reports. | [Guide](docs/license-audit.md) |
| [`meeting-to-action-plan`](skills/meeting-to-action-plan/SKILL.md) | `0.2.1` | Python 3.8+ (stdlib), optional ffmpeg + Whisper/STT | Extracts timestamp-grounded decisions, state-resolved action plans (JSON + RACI), human-in-the-loop triage queues, and cognitive-friendly calendar schedules from meeting transcripts or recordings. | [Guide](docs/meeting-to-action-plan.md) |
| [`pitch-deck-generator`](skills/pitch-deck-generator/SKILL.md) | `0.2.1` | Python 3.8+ (stdlib), optional Marp CLI | Transforms raw startup ideas, PRDs, or repositories into investor-ready 10-12 slide pitch decks (Marp Markdown and interactive HTML) grounded in VC benchmarks. | [Guide](docs/pitch-deck-generator.md) |
| [`record-web-demo`](skills/record-web-demo/SKILL.md) | `0.3.1` | Node.js 18+ (Playwright, Puppeteer, or Chromium + ffmpeg) | Automates recording web application UI walkthroughs into MP4, WebM, or GIF using installed browser runtimes/binaries with dynamic vector cursors, click ripples, speed ramping, optional auto-zoom, and step narration. | [Guide](docs/record-web-demo.md) |
| [`urs-generator`](skills/urs-generator/SKILL.md) | `0.2.0` | Python 3.8+ (stdlib), optional pdftotext | Generates User Requirement Specification (URS) documents conforming to ISO/IEC/IEEE 29148, EARS, and the QUS Framework with deterministic linter validation, shipping as Markdown and interactive HTML. | [Guide](docs/urs-generator.md) |
| [`user-manual-generator`](skills/user-manual-generator/SKILL.md) | `0.3.1` | Python 3.9+ (stdlib) | Generates publication-ready end-user manuals (.md, .docx, .pdf) with clickable Table of Contents, standard A4 layout, high-DPI screenshots, collision-free arrows, and feature gap analysis. | [Guide](docs/user-manual-generator.md) |

---

## 📂 Repository Structure

```text
agent-skills/
├── .github/
│   ├── ISSUE_TEMPLATE/        # Structured Bug Report & Feature Request forms
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── workflows/ci.yml       # Frontmatter validation & test CI
├── LICENSE
├── README.md
├── docs/                      # Per-skill human-facing guides (<skill>.md)
├── scripts/                   # Repository validation & security audit scripts
├── tests/                     # Unit & integration tests (<skill>/)
└── skills/                    # Runtime-only skill packages (<skill>/)
```

---

## 🛠️ Installation & Usage

You can install skills directly into your project or agent environment using the `skills` CLI:

```bash
# Install all skills from this repository
npx skills add sepsarip/agent-skills

# Or install a specific skill
npx skills add sepsarip/agent-skills --skill code-to-business-flow
npx skills add sepsarip/agent-skills --skill dataflow-generator
npx skills add sepsarip/agent-skills --skill license-audit
npx skills add sepsarip/agent-skills --skill meeting-to-action-plan
npx skills add sepsarip/agent-skills --skill pitch-deck-generator
npx skills add sepsarip/agent-skills --skill record-web-demo
npx skills add sepsarip/agent-skills --skill urs-generator
npx skills add sepsarip/agent-skills --skill user-manual-generator
```

---

### 💬 Using a Skill

Once installed, your agent will discover the skill automatically based on your prompt:

**License Compliance Audit:**
> *"Audit the third-party licenses in this repository and prepare a compliance report."*
>
> *(Activates `license-audit`)*

**Business Flow Reverse-Engineering:**
> *"Explain the business flow of this repository and generate a visual journey report."*
>
> *(Activates `code-to-business-flow`)*

**Web Demo Video & GIF Recording:**
> *"Record a 720p walkthrough demo of our web app showing user login and dashboard navigation with step narration bar and auto-zoom, and export as an optimized MP4 and GIF."*
>
> *(Activates `record-web-demo`)*

**User Manual Book Generation:**
> *"Generate a comprehensive end-user manual book for this application with annotated screenshots and step-by-step guides."*
>
> *(Activates `user-manual-generator`)*

**User Requirement Specification (URS):**
> *"Draft an ISO 29148 / EARS User Requirement Specification from these project notes."*
>
> *(Activates `urs-generator`)*

**Data Flow Diagram & Security Profile:**
> *"Generate a DFD Level 0 & Level 1 specification with STRIDE threat model from this URS."*
>
> *(Activates `dataflow-generator`)*

**Meeting Transcript to Action Plan:**
> *"Extract decisions, RACI action items, and a follow-up schedule from this meeting transcript."*
>
> *(Activates `meeting-to-action-plan`)*

**Investor Pitch Deck:**
> *"Turn this PRD/repo into a 10-12 slide investor pitch deck in Markdown and HTML."*
>
> *(Activates `pitch-deck-generator`)*

---

## 🧩 Adding a New Skill

Each skill resides in its own directory under `skills/<skill-name>/`:

```text
skills/<skill-name>/
├── SKILL.md          # Core skill definition and workflow (required)
├── scripts/          # Helper scripts executable by the agent (optional)
├── references/       # Additional documentation (optional)
└── assets/           # Output templates (optional)
```

Human-facing guides live in `docs/<skill-name>.md`, and automated tests live in `tests/<skill-name>/`.

### `SKILL.md` Specification

Every skill must define YAML frontmatter followed by structured Markdown instructions:

```markdown
---
name: your-skill-name
description: Clear, concise description of when and how the agent should use this skill.
compatibility: Environment requirements or prerequisites. (optional)
metadata: (optional)
  version: "0.1.0"
---

# Skill Name

Brief overview of the skill's purpose and scope.

## Principles
Core operational rules the agent must adhere to.

## Workflow
Step-by-step execution phases:
- Step 0: Establish context
- Step 1: Discover inputs
- Step 2: Process & validate
- Step 3: Present results
```

---

## 🤝 Contributing

Contributions are welcome! If you'd like to add a new skill or improve existing ones:

1. Open an issue using the **Bug Report** or **Feature Request** form.
2. Create a focused branch (e.g., `feat/my-new-skill` or `fix/license-audit-parser`).
3. Follow the `SKILL.md` specification (`< 500` lines, `metadata.version`), add tests under `tests/<skill-name>/`, sync `docs/<skill-name>.md` and `README.md`, and run `python3 scripts/validate_skills.py --strict` plus `python3 scripts/audit_skill_security.py --strict` (see [Security Audits](docs/security-audits.md)).
4. Open a Pull Request using [Conventional Commits](https://www.conventionalcommits.org/) for commit messages and the PR title, linking the issue with `Closes #<id>`.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
