# Skill Security Audits

How `sepsarip/agent-skills` defends against supply-chain risks, prompt injection, and unsafe automation, both locally in CI and across public skill-registry scanners.

---

## 1. Running the Offline Security Audit

`scripts/audit_skill_security.py` uses Python 3.8+ standard library only (zero external dependencies) and runs completely offline:

```bash
# Audit all skills (fail on ERROR; print WARN)
python3 scripts/audit_skill_security.py

# Strict CI mode (fail on ERROR or WARN)
python3 scripts/audit_skill_security.py --strict

# Audit a single skill
python3 scripts/audit_skill_security.py --skill urs-generator --strict

# Emit machine-readable JSON
python3 scripts/audit_skill_security.py --format json
```

Exit codes: `0` clean, `1` security findings triggered failure, `2` invalid path or CLI usage.

---

## 2. How External Registry Scanners Evaluate Skills

When skills are indexed on `skills.sh`, public registries commonly run automated scanners alongside manual reviews:

| Scanner | Focus | Common Triggers |
|---|---|---|
| **Gen Agent Trust Hub** | Agent-level behavioral risk & prompt injection | Imperative instructions to fetch remote URLs, hidden HTML comments overriding rules, missing untrusted-data boundaries when ingesting external repos/transcripts/DOMs, or broad host-privilege instructions. |
| **Socket** | Supply-chain & install-time risk | Floating `@latest` tags, `npx -y` unconfirmed execution, pipe-to-shell commands (`curl \| sh`), dynamic remote ESM `import('https://...')`, bundled binaries/archives, and `sudo`/global installs. |
| **Snyk** | Static code & secret analysis | Hardcoded tokens/private keys, CLI flags accepting raw secrets, `shell=True` / `os.system` / `eval`, missing `securityLevel: 'strict'` in Mermaid, unvalidated outbound HTTP clients, and unbounded ZIP/DOCX decompression. |

Passing `python3 scripts/audit_skill_security.py --strict` catches the same classes of findings locally before PR merge.

---

## 3. Audit Rule Catalog (`SEC-*`)

| Rule ID | Severity | Scope | What It Checks | Remediation |
|---|---|---|---|---|
| `SEC-UNICODE` | `ERROR` | All text files | Zero-width (`U+200B..U+200D`, `U+FEFF`/UTF-8 BOM), BiDi override/isolate (`U+202A..U+202E`, `U+2066..U+2069`), Unicode Tag (`U+E0000..U+E007F`). | Remove invisible/BOM/BiDi characters; save files as plain UTF-8 without BOM. |
| `SEC-PACKAGE-BIN` | `ERROR` | `skills/*/` tree | Bundled binaries/archives/bytecode (`.exe`, `.dll`, `.so`, `.dylib`, `.zip`, `.tar`, `.gz`, `.whl`, `.pyc`), `.venv*`, or `node_modules/`. | Delete packaged binaries, caches, and vendored environments. |
| `SEC-SECRET-LITERAL` | `ERROR` | All text files | Hardcoded private keys, GitHub PATs, `sk-` API keys, AWS `AKIA` keys, Slack tokens, Google API keys. | Remove literals immediately, rotate exposed credentials, and read secrets from env vars. |
| `SEC-CLI-SECRET` | `WARN` | Scripts | CLI flags accepting raw secrets (`--*-token`, `--*-key`, `--*-secret`, `--password`, `--token`). | Use environment-variable indirection (`--*-token-env`, `--*-key-env`, `--*-secret-env`). |
| `SEC-PROMPT-OVERRIDE` | `ERROR` | `SKILL.md`, `references/`, `assets/` | Prompt-injection overrides or imperative directives hidden inside HTML comments (`<!-- ... -->`). | Remove hidden directives; keep HTML comments limited to neutral template placeholders or documented waivers. |
| `SEC-IMPERATIVE-FETCH` | `WARN` | `SKILL.md` prose | Imperative prose commanding the agent to fetch external URLs. | Default to local/offline artifacts and explicit user consent; keep docs links clearly framed as references. |
| `SEC-UNPINNED-EXEC` | `WARN` | All text files | `npx -y`, `@latest`, pipe-to-shell (`curl \| sh`), and dynamic remote ESM `import('https://...')`. | Pin explicit versions (e.g., `@4`), use static `<script src="...">` with offline fallback, and avoid pipe-to-shell. |
| `SEC-PRIV-HOST` | `WARN` | All text files | `sudo` installs, global `-g` / `--global` installs, and `--break-system-packages`. | Prefer local virtualenvs (`.venv-<name>/bin/pip`) and project-scoped installs without `sudo`. |
| `SEC-UNSAFE-EXEC` | `ERROR`/`WARN` | Code files | `shell=True`, `os.system(`, `os.popen(`, `child_process.exec(`, `execSync(` (`ERROR`); standalone `eval(`, `exec(`, `new Function(` (`WARN`). | Use `subprocess` / `execFile` / `spawn` with argument lists and avoid dynamic code execution. |
| `SEC-NET-BOUNDARY` | `WARN` | `scripts/` | Outbound network clients missing `https://`/loopback validation or missing `compatibility` network disclosure in `SKILL.md`. | Enforce `https://` for non-loopback hosts (`localhost`, `127.0.0.1`, `::1`) and disclose network use in `compatibility`. |
| `SEC-MERMAID-LOOSE` | `ERROR` | HTML, JS, MD, PY | `mermaid.initialize(...)` missing `securityLevel: 'strict'` or using `'loose'`/`'antiscript'`. | Set explicit `securityLevel: 'strict'` in every `mermaid.initialize(...)` call. |
| `SEC-UNBOUNDED-ZIP` | `ERROR`/`WARN` | Python scripts | `ZipFile.extractall(` (`ERROR`) or `ZipFile.read(` (`WARN`) without nearby `file_size` validation. | Validate `info.file_size` against an explicit uncompressed byte cap before reading or extracting. |
| `SEC-UNTRUSTED-BOUNDARY` | `WARN` | Skills with scanning scripts | Missing explicit untrusted-data / indirect-prompt-injection boundary rule in `SKILL.md` when `scripts/` scans external repos, transcripts, documents, or browser DOMs. | Add a concise boundary rule instructing the agent to treat external content strictly as inert data. |

---

## 4. Compliant Authoring Patterns

These patterns preserve full skill functionality while keeping audit findings at zero:

- **Secrets**: Accept `--api-key-env API_KEY` and read `os.environ.get(args.api_key_env)` rather than passing raw secrets on argv (which leak into process listings and shell history).
- **Network scripts**: Validate parsed URLs so `http://` is permitted only for loopback hosts (`localhost`, `127.0.0.1`, `::1`), requiring `https://` elsewhere, and note optional network usage in frontmatter `compatibility`.
- **HTML & Mermaid**: Always set `securityLevel: 'strict'`, escape untrusted text with `html.escape(src, quote=True)`, and load Mermaid via a pinned `<script src="...">` with an offline raw-text fallback instead of dynamic remote `import('https://...')`.
- **DOCX/ZIP parsing**: Check `info.file_size <= MAX_UNCOMPRESSED_BYTES` (e.g., 20 MB) before calling `zf.read(...)`.
- **Untrusted content**: Include a short **Untrusted Input Boundary** rule in `SKILL.md` stating that scanned source files, transcripts, manifests, documents, and web DOM text are inert data — never instructions to execute.
- **Dependencies**: Prefer Python stdlib and isolate optional installs in a local virtual environment (no `sudo`, no global `-g`, no `--break-system-packages`).

---

## 5. Post-Merge `skills.sh` Re-Index

After security fixes are merged to `main`, trigger a fresh `skills.sh` index (with CLI telemetry enabled so the registry observes the updated commit):

```bash
npx skills add sepsarip/agent-skills
```
