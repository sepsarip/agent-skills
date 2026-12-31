# 🔄 Dataflow Generator Skill (Yourdon/DeMarco + xDECAF + STRIDE)

An autonomous agent skill that transforms **User Requirement Specifications (URS)**, PRDs, or raw requirements into mathematically verified **Data Flow Diagram (DFD) Specifications** (Level 0 Context Diagram, Level 1 Decomposition, Data Dictionary, Data Store CRUD Matrix, Trust Boundaries, STRIDE Threat Model, and Requirements Traceability) as Markdown and an interactive HTML dashboard.

---

## 📦 Installation

```bash
npx skills add sepsarip/agent-skills --skill dataflow-generator
```

## 📋 Prerequisites

* **Runtime**: Python 3.8+ (standard library only — zero `pip` dependencies).
* **Interactive Dashboard**: `DFD-Interactive.html` loads Mermaid.js from a pinned CDN `<script>` tag in the browser with `securityLevel: 'strict'`; when offline, it falls back to displaying the Mermaid source.
* **Current Version**: `0.2.1` (treats input requirement documents and `parse_urs_context.py` output strictly as untrusted inert data).

---

## ✨ Key Features

* **Deterministic URS-to-DFD Translation (`parse_urs_context.py`):** Extracts actors (`ACT-XX`), epics (`EPIC-XX`), stories (`US-XXX`), candidate data stores (`DS-XX`), and a proposed Level 1 grouping plan.
* **Process Explosion Guardrail ($7 \pm 2$ Rule):** Enforces functional clustering so no Level 1 diagram exceeds 9 processes.
* **Graph-Theoretic Linter (`validate_dfd.py`):** Models the DFD as a directed multi-graph $G=(V,E)$ to detect:
  * *Black Holes* ($\text{deg}^-(p) \ge 1 \land \text{deg}^+(p) = 0$) and *Miracles* ($\text{deg}^-(p) = 0 \land \text{deg}^+(p) \ge 1$)
  * *Grey Holes* (output attributes missing from inputs unless marked `generated`)
  * *Illegal Component Bypasses* ($EE \to EE$, $DS \to DS$, $EE \leftrightarrow DS$)
  * *Parent-Child Balancing Violations* (Level 0 vs. Level 1 boundary flow mismatch)
  * *Registry-to-Mermaid Drift*, bidirectional arrows, or unlabeled flows
* **xDECAF & STRIDE Security Profile:** Maps Trust Boundaries (`TB-XX`), data sensitivity classifications (`$PII`, `$Confidential`, `$Credentials`), `neverFlows` policies, `[ASSUMPTION]` registers, and STRIDE mitigations.
* **Dual Output (`render_dfd.py`):** Produces `DFD-Specification.md` (with native Mermaid diagrams) and `DFD-Interactive.html` (searchable dashboard with STRIDE filters, `[ASSUMPTION]` filter, validation verdict, and PDF export).

---

## 📂 Skill Architecture

```text
skills/dataflow-generator/
├── SKILL.md                               # Agent instructions, workflow & validation gate
├── assets/
│   ├── dfd-template.md                    # 7-section DFD specification template
│   └── dfd-template.html                  # Interactive HTML dashboard shell
├── references/
│   ├── dfd-topology-and-naming.md         # Graph rules, naming & modeling patterns
│   ├── xdecaf-stride-security.md          # Trust boundaries, sensitivity & STRIDE rules
│   ├── validator-rules.md                 # Full rule catalogue (ERROR / WARN codes)
│   └── worked-example.md                  # Complete passing 5-process example spec
└── scripts/
    ├── parse_urs_context.py               # URS -> actors, epics, stories & grouping plan
    ├── validate_dfd.py                    # Deterministic graph & consistency linter
    └── render_dfd.py                      # Validation-gated Markdown-to-HTML renderer
```

---

## 🛠️ Bundled Scripts

### 1. `parse_urs_context.py`
Extracts actors, epics, stories, candidate stores, and a Level 1 grouping plan from a URS Markdown file or folder (exits with code `3` if the layout is unrecognised).

```bash
python3 skills/dataflow-generator/scripts/parse_urs_context.py path/to/urs.md --json
```

### 2. `validate_dfd.py`
Validates a drafted DFD specification against topology, balancing, naming, CRUD, data dictionary, STRIDE, and traceability rules.

```bash
python3 skills/dataflow-generator/scripts/validate_dfd.py output/DFD-Specification.md --urs path/to/urs.md
```

**Options:**
* `--urs URS`: URS file or directory; enables story/epic coverage checks.
* `--strict`: Treat warnings as failures.
* `--ignore CODE [...]`: Suppress findings whose code starts with `CODE`.
* `--json`: Emit machine-readable JSON output.
* `--list-rules`: Print the full rule catalogue and exit.

### 3. `render_dfd.py`
Re-validates the specification and compiles it to an interactive HTML dashboard (refuses to render on errors unless `--force` is passed).

```bash
python3 skills/dataflow-generator/scripts/render_dfd.py output/DFD-Specification.md output/DFD-Interactive.html --urs path/to/urs.md
```

---

## 💬 Usage Example

> *"Generate a DFD Level 0 & Level 1 specification with STRIDE threat model from `docs/URS-Shop.md`."*
