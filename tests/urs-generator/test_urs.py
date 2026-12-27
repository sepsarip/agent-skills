"""Regression tests. Run from repo root: python3 -m unittest discover -s tests/urs-generator -v

Every test named test_bug_* pins a defect found in the first version of the scripts.
"""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
ROOT = TEST_DIR.parents[1] / "skills" / "urs-generator"
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import urs_lib  # noqa: E402

EXAMPLE = (ROOT / "references" / "worked-example.md").read_text(encoding="utf-8")
EVIDENCE = json.loads((TEST_DIR / "fixtures" / "example-evidence.json").read_text(encoding="utf-8"))
EV_IDS = {e["id"] for e in EVIDENCE["evidence"]}


def run(text, evidence=None):
    doc = urs_lib.parse_doc(text)
    return urs_lib.lint(doc, evidence), doc


def codes(text, item=None, sev=None, evidence=None):
    issues, _ = run(text, evidence)
    return {i.code for i in issues if (item is None or i.item == item) and (sev is None or i.severity == sev)}


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


STORY1 = "**As a** Registered Buyer, **I want to** upload a payment proof for an unpaid invoice, **so that** NusaTrade can confirm my payment."


class GoldenExample(unittest.TestCase):
    def test_worked_example_is_clean_even_under_strict(self):
        issues, _ = run(EXAMPLE, EV_IDS)
        self.assertEqual([str(i) for i in issues], [])

    def test_summary_lists_open_items(self):
        issues, doc = run(EXAMPLE)
        s = urs_lib.summarize(doc, issues)
        self.assertEqual({o["id"] for o in s["open_items"]}, {"US-003", "NFR-001"})
        self.assertEqual(s["provenance"], {"A0": 2, "A1": 1, "A2": 2, "missing": 0})


class BugsInOriginalValidator(unittest.TestCase):
    def test_bug_bold_story_formula_bypassed_atomicity(self):
        t = EXAMPLE.replace("upload a payment proof for an unpaid invoice", "upload a payment proof and notify the finance manager")
        self.assertIn("QUS-ATOMICITY", codes(t, "US-001"))

    def test_bug_bold_role_bypassed_non_user_check(self):
        for bad in ("System", "API consumer", "Developer", "Database"):
            t = EXAMPLE.replace("**As a** Registered Buyer, **I want to** upload", f"**As a** {bad}, **I want to** upload")
            self.assertIn("NON-USER-ROLE", codes(t, "US-001"), bad)

    def test_system_administrator_is_a_legitimate_human_role(self):
        t = EXAMPLE.replace("**As a** Registered Buyer, **I want to** upload", "**As a** System Administrator, **I want to** upload")
        self.assertNotIn("NON-USER-ROLE", codes(t, "US-001"))

    def test_bug_last_story_block_bled_into_sections_4_and_5(self):
        # Last story has 1 AC, no EARS, no provenance; later sections contain SHALL, [A1:] and AC ids.
        t = EXAMPLE.split("## 4.")[0] + """#### [US-004] Purge
**As a** Finance Manager, **I want to** purge old proofs, **so that** storage stays tidy.

- **Acceptance Criteria:**
  - **AC-004.1** [Happy] Given a proof, When purged, Then gone.

## 4. User-Centric Non-Functional Requirements
The Portal SHALL respond. [A1: Inferred Domain Rule] AC-004.2 AC-004.3 AC-004.4

## 5. Requirements Traceability Matrix
| US-004 | AC-004.2 |
"""
        found = codes(t, "US-004")
        self.assertTrue({"EARS", "PROVENANCE", "AC-COUNT"} <= found, found)

    def test_bug_vague_words_from_reference_were_not_enforced(self):
        for word in ("fast", "user friendly", "secure", "efficient", "intuitive", "etc.", "cepat"):
            t = EXAMPLE.replace("Payments arrive by bank transfer.", f"The portal must be {word}.")
            self.assertIn("AMBIGUOUS", codes(t), word)

    def test_bug_srs_blacklist_from_reference_was_not_enforced(self):
        for word in ("SQL", "an endpoint", "a webhook", "Kafka", "gRPC", "Flutter", "HTTP 404", "/api/v1/upload"):
            t = EXAMPLE.replace("Payments arrive by bank transfer.", f"The data uses {word}.")
            self.assertIn("SRS-LEAK", codes(t), word)

    def test_bug_will_counted_as_normative(self):
        t = EXAMPLE.replace("the Portal SHALL attach", "the Portal WILL attach")
        self.assertIn("NORMATIVE", codes(t, "US-001"))

    def test_bug_a2_without_source_passed(self):
        t = EXAMPLE.replace("- **Source:** E-001, E-002\n", "")
        self.assertIn("SOURCE", codes(t, "US-001"))

    def test_bug_all_happy_path_acs_passed(self):
        t = EXAMPLE.replace("[Negative]", "[Happy]").replace("[Boundary]", "[Happy]").replace("[State]", "[Happy]")
        self.assertIn("AC-CATEGORY", codes(t, "US-001"))

    def test_bug_ac_mentions_were_counted_not_unique_ids(self):
        t = EXAMPLE.replace("AC-001.5", "AC-001.1")
        self.assertIn("AC-ID", codes(t, "US-001"))

    def test_more_than_seven_acs_fails(self):
        extra = "".join(f"  - **AC-002.{n}** [Happy] Given an invoice, When the Registered Buyer opens the invoice, Then the Portal displays the status.\n"
                        for n in range(4, 9))
        t = EXAMPLE.replace("### 3.2 Payment confirmation", extra + "\n### 3.2 Payment confirmation")
        self.assertIn("AC-COUNT", codes(t, "US-002"))


class RuleBehaviour(unittest.TestCase):
    def test_quoted_entity_names_may_contain_and(self):
        ok = EXAMPLE.replace("upload a payment proof for an unpaid invoice", 'accept the "Terms and Conditions" of an invoice')
        self.assertNotIn("QUS-ATOMICITY", codes(ok, "US-001"))
        bad = EXAMPLE.replace("upload a payment proof for an unpaid invoice", "accept the Terms and Conditions of an invoice")
        self.assertIn("QUS-ATOMICITY", codes(bad, "US-001"))

    def test_tbd_requires_a0(self):
        t = EXAMPLE.replace("[A0: Candidate Observation]\n- **Acceptance", "[A2: Verified Source]\n- **Source:** E-001\n- **Acceptance", 1)
        self.assertIn("TBD-PROV", codes(t, "US-003"))

    def test_invented_number_in_inferred_story_warns(self):
        t = EXAMPLE.replace("displays the submission date and time", "displays the submission date within 3 seconds")
        self.assertIn("NUMBER-GROUNDING", codes(t, "US-002", "warn"))

    def test_unknown_evidence_id_is_an_error(self):
        t = EXAMPLE.replace("Source:** E-001, E-002", "Source:** E-001, E-999")
        self.assertIn("SOURCE", codes(t, "US-001", evidence=EV_IDS))

    def test_waiver_requires_reason_and_is_logged(self):
        line = "Payments arrive by bank transfer from the existing PostgreSQL ERP."
        t = EXAMPLE.replace("Payments arrive by bank transfer.", line)
        self.assertIn("SRS-LEAK", codes(t))
        waived = EXAMPLE.replace("Payments arrive by bank transfer.",
                                 f"{line} <!-- urs-lint: ignore SRS-LEAK -- client mandates the existing ERP -->")
        issues, doc = run(waived)
        self.assertNotIn("SRS-LEAK", {i.code for i in issues})
        self.assertEqual(doc.waiver_log[0][2], "client mandates the existing ERP")
        noreason = EXAMPLE.replace("Payments arrive by bank transfer.", f"{line} <!-- urs-lint: ignore SRS-LEAK -->")
        self.assertIn("WAIVER-REASON", codes(noreason))

    def test_duplicate_ids_and_rtm_gaps(self):
        t = EXAMPLE.replace("#### [US-002]", "#### [US-001]")
        self.assertIn("DUP-ID", codes(t))
        t = EXAMPLE.replace("| US-003 | Finance Manager | A0 | Needs confirmation of the time limit |\n", "")
        self.assertIn("RTM", codes(t))

    def test_sections_out_of_order(self):
        a, b = EXAMPLE.split("## 4. User-Centric")[0], "## 4. User-Centric" + EXAMPLE.split("## 4. User-Centric")[1]
        s4, s5 = b.split("## 5.")
        t = a + "## 5." + s5 + "## 4." + s4.split("## 4.", 1)[-1].replace("User-Centric", "User-Centric", 1)
        self.assertIn("STRUCT", codes(t))

    def test_actor_must_be_declared_in_section_2(self):
        t = EXAMPLE.replace("**As a** Registered Buyer, **I want to** upload", "**As a** Warehouse Clerk, **I want to** upload")
        self.assertIn("ACTOR-UNDECLARED", codes(t, "US-001"))

    def test_indonesian_story_is_parsed_and_checked(self):
        t = EXAMPLE.replace(STORY1, "Sebagai Registered Buyer, saya ingin mengunggah bukti bayar dan menghubungi kasir, agar pembayaran saya diproses.")
        self.assertIn("QUS-ATOMICITY", codes(t, "US-001"))
        self.assertNotIn("QUS-WELLFORMED", codes(t, "US-001"))

    def test_malformed_story_is_reported(self):
        t = EXAMPLE.replace(STORY1, "Buyers upload proofs.")
        self.assertIn("QUS-WELLFORMED", codes(t, "US-001"))

    def test_pronouns_warn(self):
        t = EXAMPLE.replace("Then the Portal displays the rejection reason", "Then it displays the rejection reason")
        self.assertIn("PRONOUN", codes(t, "US-002", "warn"))

    def test_gherkin_inside_fence_counts_as_one_ac(self):
        _, doc = run(EXAMPLE)
        us1 = next(s for s in doc.stories if s.id == "US-001")
        self.assertEqual([a.id for a in us1.acs], [f"AC-001.{n}" for n in range(1, 6)])
        self.assertIn("Then the Portal rejects", us1.acs[3].text)

    def test_duplicate_ac_ids_do_not_pad_the_count(self):
        # US-003 has AC-003.1..3. Make them 3 mentions of only 2 distinct ids: must not satisfy "3 ACs".
        t = EXAMPLE.replace("**AC-003.3**", "**AC-003.2**")
        self.assertIn("AC-COUNT", codes(t, "US-003"))

    def test_headings_and_story_ids_inside_code_fences_are_ignored(self):
        t = EXAMPLE.replace("### 1.2 Scope", "### 1.2 Scope\n```markdown\n#### [US-099] Example only\n## 9. Not a section\n```")
        _, doc = run(t)
        self.assertNotIn("US-099", {s.id for s in doc.stories})
        self.assertEqual(codes(t, sev="error"), set())

    def test_ears_accepts_indonesian_subject_but_rejects_trigger_without_comma(self):
        ok = EXAMPLE.replace("the Portal SHALL attach the payment proof", "Portal SHALL melampirkan bukti bayar")
        self.assertNotIn("EARS", codes(ok, "US-001"))
        bad = EXAMPLE.replace("invoice, the Portal SHALL attach", "invoice the Portal SHALL attach")
        self.assertIn("EARS", codes(bad, "US-001"))
        self.assertIn("EARS", codes(EXAMPLE.replace("WHEN a Registered Buyer submits a payment proof for an unpaid invoice, the Portal SHALL attach", "Registered Buyers upload proofs"), "US-001"))


class Scanner(unittest.TestCase):
    def setUp(self):
        self.sc = load("scan_context")

    def test_bug_percent_was_never_detected(self):
        for s in ("uptime 99.9% monthly", "99.9%", "turun 5 %"):
            self.assertTrue(self.sc.METRIC_RE.findall(s), s)

    def test_indonesian_units_and_currency(self):
        self.assertTrue(self.sc.METRIC_RE.search("maksimal 500 pengguna per detik"))
        self.assertTrue(self.sc.CURRENCY_RE.search("anggaran Rp 150 juta"))

    def test_skips_output_dir_and_prior_urs_and_reads_docx(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "output").mkdir()
            (d / "output" / "old.md").write_text("must support 77 users")
            (d / "URS-prev.md").write_text("must support 88 users")
            (d / "evidence.json").write_text('{"evidence": []}')
            (d / "note.md").write_text("Auditor must export reports within 10 minutes.")
            with zipfile.ZipFile(d / "brief.docx", "w") as z:
                z.writestr("word/document.xml", "<w:document><w:p><w:t>Kasir wajib konfirmasi dalam 30 detik</w:t></w:p></w:document>")
            ev, skipped = self.sc.scan(d)
            files = {e["file"] for e in ev}
            self.assertEqual(files, {"note.md", "brief.docx"})
            self.assertTrue(any("30 detik" in e["terms"] for e in ev))

    def test_conflicting_values_are_flagged(self):
        ev = [{"id": "E-001", "kind": "metric", "terms": ["99.9%"]}, {"id": "E-002", "kind": "metric", "terms": ["99.5%"]}]
        self.assertEqual(len(self.sc.find_conflicts(ev)), 1)

    def test_xlsx_inlinestr_dotdirs_and_secret_redaction(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / ".agents" / "skills").mkdir(parents=True)
            (d / ".agents" / "skills" / "SKILL.md").write_text("Admin must approve within 5 minutes.")
            (d / "config.txt").write_text("admin must rotate token api_key=supersecretvalue123")
            with zipfile.ZipFile(d / "sheet.xlsx", "w") as z:
                z.writestr(
                    "xl/worksheets/sheet1.xml",
                    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Cashier must finish in 10 seconds</t></is></c></row></sheetData>'
                    '</worksheet>',
                )
            ev, _ = self.sc.scan(d)
            files = {e["file"] for e in ev}
            self.assertNotIn(str(Path(".agents") / "skills" / "SKILL.md"), files)
            self.assertIn("sheet.xlsx", files)
            self.assertTrue(any("10 seconds" in e["terms"] for e in ev))
            joined = json.dumps(ev)
            self.assertNotIn("supersecretvalue123", joined)
            self.assertIn("[REDACTED]", joined)

    def test_placeholder_rule_flags_leftover_template_token(self):
        issues = urs_lib.lint(urs_lib.parse_doc(EXAMPLE.replace("Payments arrive by bank transfer.", "Contact <Role> before <YYYY-MM-DD>.")))
        self.assertTrue(any(i.code == "PLACEHOLDER" for i in issues), issues)


class Renderer(unittest.TestCase):
    def render(self, text):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "u.md", Path(d) / "u.html"
            src.write_text(text, encoding="utf-8")
            r = subprocess.run([sys.executable, str(SCRIPTS / "render_urs.py"), str(src), str(out), "--force"],
                               capture_output=True, text=True)
            return r, out.read_text(encoding="utf-8") if out.exists() else ""

    def test_bug_fenced_gherkin_was_shredded_into_paragraphs(self):
        r, h = self.render(EXAMPLE)
        m = re.search(r'<code class="lang-gherkin">(.*?)</code>', h, re.S)
        self.assertIsNotNone(m)
        self.assertNotIn("<p>", m.group(1))
        self.assertIn("\n", re.sub(r"<[^>]+>", "", m.group(1)))

    def test_bug_raw_html_was_injected(self):
        r, h = self.render(EXAMPLE.replace("Payments arrive by bank transfer.", "<script>alert(1)</script> [x](javascript:alert(2)) <5 s & Q&A"))
        self.assertNotIn("<script>alert(1)", h)
        self.assertNotIn('href="javascript', h)
        self.assertIn("&lt;5 s &amp; Q&amp;A", h)

    def test_invalid_document_is_refused_without_force(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "u.md"
            src.write_text(EXAMPLE.replace("SHALL attach", "WILL attach"))
            r = subprocess.run([sys.executable, str(SCRIPTS / "render_urs.py"), str(src), str(Path(d) / "o.html")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertFalse((Path(d) / "o.html").exists())

    def test_force_stamps_banner_and_valid_doc_has_none(self):
        _, h = self.render(EXAMPLE.replace("SHALL attach", "WILL attach"))
        self.assertIn("NOT VALIDATED", h)
        _, h = self.render(EXAMPLE)
        self.assertNotIn("NOT VALIDATED", h)

    def test_all_requirements_are_wrapped_with_provenance(self):
        _, h = self.render(EXAMPLE)
        self.assertEqual(len(re.findall(r'<article class="req"', h)), 5)
        self.assertEqual(sorted(re.findall(r'data-prov="(A\d)"', h)), ["A0", "A0", "A1", "A2", "A2"])


class Cli(unittest.TestCase):
    def test_exit_codes(self):
        v = str(SCRIPTS / "validate_urs.py")
        ok = subprocess.run([sys.executable, v, str(ROOT / "references" / "worked-example.md"), "--strict"], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertEqual(subprocess.run([sys.executable, v, "/nonexistent.md"], capture_output=True).returncode, 2)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            p.write_text("# nothing here")
            self.assertEqual(subprocess.run([sys.executable, v, str(p)], capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
