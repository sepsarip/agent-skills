# AGENTS.md

Guidelines for AI coding agents creating, modifying, validating, and maintaining skills in `sepsarip/agent-skills`.

## 1. Overview & Progressive Disclosure

This repository hosts modular, self-contained skills following the open [Agent Skills specification](https://agentskills.io/specification). Skills use 3-tier progressive disclosure:

| Tier | Loaded Content | When | Target Budget |
|---|---|---|---|
| 1. Catalog | Frontmatter `name` + `description` | Session start | ~50–100 tokens/skill |
| 2. Instructions | Full `SKILL.md` body | On activation | `< 500` lines / `< 5,000` tokens |
| 3. Resources | `scripts/`, `references/`, `assets/` | On demand | Read only when referenced |

Install command:
```bash
npx skills add sepsarip/agent-skills --skill <skill-name>
```

## 2. Repository Layout & Packaging Hygiene

```text
agent-skills/
├── .github/
│   ├── ISSUE_TEMPLATE/        # bug_report.yml & feature_request.yml (skill dropdowns)
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── dependabot.yml         # Automated pip & GitHub Actions dependency updates
│   └── workflows/ci.yml       # Contract validation & test suite CI
├── docs/<skill-name>.md           # Human-facing guide per skill (+ security-audits.md)
├── scripts/validate_skills.py     # Frontmatter, hygiene, README/docs/tests & template validator
├── scripts/audit_skill_security.py # Offline static security audit validator (SEC-*)
├── tests/<skill-name>/        # Unit & regression tests per skill (plus validate-skills/)
├── skills/<skill-name>/       # Runtime-only skill package
│   ├── SKILL.md               # Required: YAML frontmatter + core workflow
│   ├── scripts/               # Optional: CLI helpers
│   ├── references/            # Optional: On-demand domain docs
│   ├── assets/                # Optional: Templates & static outputs
│   └── LICENSE                # Optional: Package license override
├── LICENSE
└── README.md                  # Root catalog & installation docs
```

- **Runtime package boundary**: `skills/<skill-name>/` may contain only `SKILL.md`, `scripts/`, `references/`, `assets/`, and `LICENSE` (enforced by `scripts/validate_skills.py`). Keep `tests/`, nested `AGENTS.md`, and repo-only files outside skill packages.
- **English-first**: Author all skill files, docs, scripts, comments, and tests in English by default. Non-English text is allowed only for localized trigger examples or instructing the agent to match the user's output language.

## 3. Skill Authoring Contract (`SKILL.md`)

```yaml
---
name: your-skill-name
description: What the skill does and 3-5 high-signal trigger contexts or deliverables.
license: MIT
compatibility: Runtime/binary requirements and offline/network expectations.
metadata:
  version: "0.1.0"
---
```

| Field | Required | Rules |
|---|---|---|
| `name` | Yes | 1–64 chars, `^[a-z0-9]+(-[a-z0-9]+)*$`. Must exactly match `skills/<name>/`. |
| `description` | Yes | Non-empty, 1–1024 chars spec max. Target `50–100` tokens (`--strict` warns `> 100` tokens; hard ceiling `200` tokens / `1024` chars via `cl100k_base`). Use imperative trigger phrasing; keep runtime lists in `compatibility` and implementation details in the body. |
| `license` | No | Default `MIT`. |
| `compatibility` | No | 1–500 chars; runtime versions, required system binaries, sandbox/network needs. |
| `metadata` | Yes* | String key-value map. Required in this repo for quoted SemVer `version: "X.Y.Z"`. Top-level `version:` is forbidden. |
| `allowed-tools` | No | Experimental space-separated list of pre-approved tools. |

- **Progressive disclosure & links**: Keep `SKILL.md` under 500 lines; move large tables, templates, or domain references into `references/` or `assets/`. Use one-level relative links (`scripts/<file>`, `references/<file>`, `assets/<file>`) with explicit read triggers (e.g., *"Read `references/<topic>.md` when..."*). Never link to repo-only `tests/<skill-name>` from `SKILL.md` (broken or repo-only links are flagged by `scripts/validate_skills.py`).
- **Workflow style**: Use imperative phrasing and briefly explain the *why* behind constraints. Include Step 0 (pre-flight check, context inference, and non-interactive defaults), a copyable `- [ ]` checklist, a concrete verification gate, and output templates/examples.

## 4. Bundled Scripts (`scripts/`)

- **Sandbox-first**: Run cleanly in Standard Sandbox Mode (`BypassSandbox: false`). Write temporary files to `/tmp` or a designated output directory without mutating unrelated workspace or global config files.
- **Offline-first & minimal dependencies**: Prefer standard library (e.g., Python 3 stdlib) with zero external installs. When third-party packages or system binaries are required, prioritize permissively licensed options (e.g., MIT, Apache-2.0, BSD, ISC) over copyleft alternatives when available, document a clean fallback strategy, and isolate optional installs in a local virtual environment.
- **Agent-friendly CLI**: Support `--help`, exit `0` on success and non-zero on failure, and emit structured, concise output (JSON or actionable `path:line` diagnostics).

## 5. Engineering, Security & Accuracy Standards

- **Evidence over guesswork**: Ground analysis claims in verifiable artifacts (`path:line`, manifests, configs) and tag uncertainty explicitly (e.g., `[FACT]`, `[INFERRED]`, `Unknown`).
- **Read-only by default**: Analysis and audit skills must not modify target repository files unless explicitly requested.
- **Least surprise**: No obfuscated commands, silent network requests, telemetry, secret/credential reads (`.env` values, private keys), or destructive operations outside designated temp folders.
- **External docs (Context7 MCP)**: Never invent third-party APIs, flags, or config schemas. Query Context7 MCP when available; otherwise inspect local source, `--help`, or official docs without blocking.
- **No AI slop**: Omit filler prose, redundant explanations of basic concepts, and unverified flags/APIs.

## 6. Validation & Testing Commands

Every published skill requires tests under `tests/<skill-name>/` (enforced by `scripts/validate_skills.py`).

```bash
# 0. One-time validator venv setup (installs tiktoken from requirements.txt)
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 1. Validate all SKILL.md contracts, package hygiene, README/docs/tests & issue templates
.venv/bin/python scripts/validate_skills.py --strict

# 1b. Run offline security audit across all skills (see docs/security-audits.md)
python3 scripts/audit_skill_security.py --strict

# 2. Run tests for a single skill (Python unittest or Node.js test runner)
python3 -m unittest discover -s tests/<skill-name> -v
node --test tests/<skill-name>/*.mjs

# 3. Run the validator's own test suite
.venv/bin/python -m unittest discover -s tests/validate-skills -v

# 4. Run all Python test suites (mirrors CI)
for d in tests/*/; do
  if compgen -G "${d}test*.py" > /dev/null; then
    if [ "$d" = "tests/validate-skills/" ]; then
      .venv/bin/python -m unittest discover -s "$d" -v
    else
      python3 -m unittest discover -s "$d" -v
    fi
  fi
done
```

## 7. Contribution, Sync & PR Checklist

When adding or updating a skill, keep these in sync:

- [ ] `skills/<skill-name>/SKILL.md`: valid frontmatter, `metadata.version: "X.Y.Z"`, `< 500` lines, valid relative links.
- [ ] `tests/<skill-name>/`: unit/regression tests covering scripts and edge cases.
- [ ] `docs/<skill-name>.md`: human-facing guide (install, prerequisites, usage).
- [ ] `README.md`: **Available Skills** table row (matching `` `X.Y.Z` `` version and `[Guide](docs/<skill-name>.md)`), install command, and usage prompt example.
- [ ] `.github/ISSUE_TEMPLATE/bug_report.yml` & `feature_request.yml`: add `<skill-name>` to the skill dropdown options.
- [ ] Commits & PRs: use Conventional Commits, link the issue (`Closes #<id>`), and pass `.venv/bin/python scripts/validate_skills.py --strict`, `python3 scripts/audit_skill_security.py --strict`, plus relevant tests.
