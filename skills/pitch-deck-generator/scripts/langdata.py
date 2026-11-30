#!/usr/bin/env python3
"""
langdata.py — all language-specific data for pitch-deck-generator in one place.

To add a language (say "es"), add an entry to every dict below. Nothing else in
the scripts needs to change: validators apply the patterns of the deck language
PLUS English, because Indonesian (and most other) decks mix in English phrases.

Python 3.8+ standard library only. Patterns are matched case-insensitively.
"""

SUPPORTED_LANGS = ("en", "id")

# ---------------------------------------------------------------------------
# Slide roles. A slide's role is inferred from the label before the colon in its
# heading ("## Problem: ..." -> role "problem"). Unknown labels become "custom".
# ---------------------------------------------------------------------------
ROLE_ALIASES = {
    "purpose": {
        "en": ["purpose", "company purpose", "mission", "vision", "overview", "title", "intro", "introduction"],
        "id": ["tujuan", "tujuan perusahaan", "misi", "visi", "gambaran umum", "pembuka"],
    },
    "problem": {
        "en": ["problem", "problem statement", "pain", "the problem"],
        "id": ["masalah", "permasalahan", "pernyataan masalah"],
    },
    "solution": {
        "en": ["solution", "our solution", "the solution"],
        "id": ["solusi", "solusi kami"],
    },
    "whynow": {
        "en": ["why now", "timing", "catalyst", "why now?"],
        "id": ["mengapa sekarang", "kenapa sekarang", "waktu yang tepat", "momentum"],
    },
    "market": {
        "en": ["market", "market size", "tam", "opportunity", "market opportunity"],
        "id": ["pasar", "ukuran pasar", "peluang pasar", "peluang"],
    },
    "product": {
        "en": ["product", "workflow", "product workflow", "how it works", "product & workflow"],
        "id": ["produk", "alur kerja", "alur produk", "cara kerja", "produk dan alur kerja"],
    },
    "traction": {
        "en": ["traction", "validation", "early validation", "momentum", "progress", "execution traction"],
        "id": ["traksi", "validasi", "validasi awal", "pencapaian", "kemajuan", "bukti awal"],
    },
    "model": {
        "en": ["business model", "unit economics", "pricing", "revenue model", "model", "business model & unit economics"],
        "id": ["model bisnis", "ekonomi unit", "harga", "model pendapatan", "model bisnis dan ekonomi unit"],
    },
    "competition": {
        "en": ["competition", "competitive landscape", "moat", "competition & moat", "defensibility", "competitors"],
        "id": ["kompetisi", "persaingan", "kompetitor", "lanskap kompetisi", "keunggulan kompetitif",
               "kompetisi dan moat", "pertahanan bisnis"],
    },
    "team": {
        "en": ["team", "founders", "the team", "founding team"],
        "id": ["tim", "pendiri", "tim pendiri", "tim kami"],
    },
    "financials": {
        "en": ["financials", "financial projections", "projections", "forecast", "3-year financials"],
        "id": ["keuangan", "proyeksi keuangan", "finansial", "proyeksi", "proyeksi 3 tahun"],
    },
    "ask": {
        "en": ["ask", "the ask", "fundraise", "funding", "raise", "use of funds", "the ask & milestones"],
        "id": ["permintaan", "penggalangan dana", "pendanaan", "kebutuhan dana", "ajakan", "dana yang dicari"],
    },
    # Optional roles (not required by any built-in profile)
    "gtm": {
        "en": ["go-to-market", "go to market", "gtm", "distribution", "sales strategy"],
        "id": ["strategi pemasaran", "go-to-market", "distribusi", "strategi penjualan"],
    },
    "roadmap": {
        "en": ["roadmap", "milestones", "plan"],
        "id": ["peta jalan", "roadmap", "rencana"],
    },
    "demo": {
        "en": ["demo", "product demo", "screenshots"],
        "id": ["demo", "demo produk", "tangkapan layar"],
    },
    "customers": {
        "en": ["customers", "case study", "case studies", "customer stories"],
        "id": ["pelanggan", "studi kasus", "kisah pelanggan"],
    },
    "technology": {
        "en": ["technology", "technical approach", "science"],
        "id": ["teknologi", "pendekatan teknis", "sains"],
    },
}

# ---------------------------------------------------------------------------
# Red-flag patterns (VC guardrails). code -> {lang: [regex, ...]}
# ---------------------------------------------------------------------------
BANNED = {
    "BANNED_NO_COMPETITORS": {
        "en": [
            r"\bno\s+(?:direct\s+)?compet(?:itors?|ition)\b",
            r"\bzero\s+compet(?:itors?|ition)\b",
            r"\bcompetitor[- ]free\b",
            r"\b(?:nobody|no\s+one)\s+else\s+(?:does|is\s+doing|offers)\b",
        ],
        "id": [
            r"\b(?:tidak|belum|nyaris\s+tidak)\s+ada\s+(?:kompetitor|pesaing|saingan|kompetisi|persaingan)\b",
            r"\btanpa\s+(?:kompetitor|pesaing|saingan)\b",
            r"\b(?:tidak|belum)\s+(?:punya|memiliki)\s+(?:kompetitor|pesaing|saingan)\b",
            r"\btidak\s+ada\s+(?:yang\s+)?(?:lain\s+)?(?:yang\s+)?(?:melakukan|menawarkan)\b",
        ],
    },
    "BANNED_TOP_DOWN": {
        "en": [
            r"\b\d+(?:\.\d+)?\s*%\s+of\s+(?:a|an|the|this|that)\s+(?:[\w$€£.,-]+\s+){0,3}?(?:market|industry|sector|segment|tam)\b",
            r"\b\d+(?:\.\d+)?\s*%\s+of\s+(?:a|an|the)?\s*[$€£]\s*[\d.,]+\s*(?:b|bn|t|m|mn|billion|million|trillion)?\s*(?:[\w-]+\s+){0,2}(?:market|industry|sector|tam)\b",
            r"\b\d+(?:\.\d+)?\s*%\s+of\s+(?:a|an|the)?\s*[$€£]\s*[\d.,]+\s*(?:b|bn|t|billion|trillion)\b",
            r"\b(?:capture|grab)\s+(?:just\s+|only\s+|even\s+)?\d+(?:\.\d+)?\s*%",
            r"\b(?:only|just|even|merely)\s+(?:needs?\s+)?(?:a\s+)?\d+(?:\.\d+)?\s*%\s+market\s+share\b",
            r"\bif\s+we\s+(?:just\s+|only\s+)?(?:get|capture|win|reach)\s+\d+(?:\.\d+)?\s*%",
        ],
        "id": [
            r"\b\d+(?:[.,]\d+)?\s*%\s+dari\s+(?:total\s+)?(?:pasar|industri|sektor|nilai\s+pasar)\b",
            r"\b\d+(?:[.,]\d+)?\s*%\s+dari\s+(?:rp\.?|\$|us\$)\s*[\d.,]+\s*(?:miliar|triliun|juta|m|t|jt)?\s*(?:\w+\s+){0,2}pasar\b",
            r"\b(?:cukup|hanya|asal)\s+(?:menguasai|merebut|mendapat(?:kan)?|menangkap)\s+\d+(?:[.,]\d+)?\s*%",
            r"\bjika\s+(?:kami\s+)?(?:hanya\s+)?(?:menguasai|merebut|mendapat(?:kan)?)\s+\d+(?:[.,]\d+)?\s*%",
        ],
    },
    "BANNED_PROPRIETARY_AI": {
        "en": [
            r"\bproprietary\s+(?:ai|a\.i\.|ml|machine\s+learning|algorithms?|models?|llms?|technology)\b",
            r"\b(?:ai|ml|llm)[- ](?:powered\s+)?moat\b",
            r"\bmoat\s*(?:is|:)\s*(?:our\s+)?(?:proprietary\s+)?(?:ai|ml|llm|algorithm)",
            r"\bour\s+(?:secret\s+sauce|ai)\s+is\s+(?:our\s+)?moat\b",
        ],
        "id": [
            r"\b(?:ai|kecerdasan\s+buatan)\s+(?:milik\s+sendiri|eksklusif|proprietari)\b",
            r"\b(?:algoritma|model)\s+(?:proprietari|eksklusif|rahasia)\b",
            r"\bmoat\s*(?:adalah|:)\s*(?:ai|algoritma|teknologi)\b",
        ],
    },
    "BANNED_SWOT": {
        "en": [r"\bswot\b", r"\bstrengths?\b[^.\n]{0,80}\bweakness(?:es)?\b"],
        "id": [r"\bswot\b", r"\bkekuatan\b[^.\n]{0,80}\bkelemahan\b"],
    },
    "BANNED_DISCLAIMER": {
        "en": [
            r"\bdisclaimer\b",
            r"\bforward[- ]looking\s+statements?\b",
            r"\bnot\s+(?:an?\s+)?offer\s+to\s+sell\b",
            r"\bfor\s+informational\s+purposes\s+only\b",
        ],
        "id": [r"\bdisklaimer\b", r"\bsanggahan\b", r"\bpenafian\b", r"\bhanya\s+untuk\s+tujuan\s+informasi\b"],
    },
}

# Soft warnings: vague hype the benchmarks tell founders to avoid ("zero buzzwords").
BUZZWORDS = {
    "en": [r"\brevolution(?:ary|i[sz](?:e|es|ed|ing))\b", r"\bdisrupt(?:ive|ing|or)\b", r"\bgame[- ]chang(?:er|ing)\b",
           r"\bcutting[- ]edge\b", r"\bnext[- ]gen(?:eration)?\b", r"\bworld[- ]class\b", r"\bbest[- ]in[- ]class\b",
           r"\bsynerg(?:y|ies)\b", r"\bparadigm\b", r"\bai[- ]powered\b", r"\bseamless(?:ly)?\b", r"\bleverag(?:e|ing)\b"],
    "id": [r"\brevolusioner\b", r"\bmendisrupsi\b", r"\bkelas\s+dunia\b", r"\bterdepan\b", r"\bcanggih\b",
           r"\bberbasis\s+ai\b", r"\bsinergi\b"],
}

# ---------------------------------------------------------------------------
# Keyword sets used by slide-level checks (one regex per concept; both languages)
# ---------------------------------------------------------------------------
MOAT_KEYWORDS = (
    r"(?:data|flywheel|integrat|network\s+effect|switching|lock-?in|distribution|channel|regulat|licen[sc]"
    r"|exclusive|partner|ecosystem|workflow|embedded|certif|complian"
    r"|efek\s+jaringan|biaya\s+pindah|integrasi|jaringan|distribusi|regulasi|lisensi|izin|eksklusif"
    r"|kemitraan|ekosistem|alur\s+kerja|sertifikasi|kepatuhan)"
)
STATUS_QUO_KEYWORDS = (
    r"(?:status\s+quo|manual|spreadsheet|excel|in-house|internal|pen\s+and\s+paper|whatsapp|agenc"
    r"|do\s+nothing|cara\s+lama|saat\s+ini|buku|tradisional|kertas|konsultan)"
)
FUNDS_KEYWORDS = r"(?:use\s+of\s+funds|allocation|penggunaan\s+dana|alokasi)"
MILESTONE_KEYWORDS = r"(?:milestone|unlock|tonggak|capaian)"
HORIZON_KEYWORDS = r"\b\d{1,2}\s*[- ]?(?:month|mo\b|bulan)"
# Lines on the title slide that may carry digits without a provenance tag.
EXEMPT_LABELS = r"(?:contact|e-?mail|website|web|stage|round|kontak|situs|surel|tahap|putaran|location|lokasi)"

# Row-label detectors for the financial table
FIN_ROW_ARR = r"(?:\barr\b|\bmrr\b|annual\s+recurring|revenue|pendapatan)"
FIN_ROW_CUSTOMERS = r"(?:customer|client|account|pelanggan|klien|pengguna|user|distributor|merchant)"
FIN_ROW_MARGIN = r"(?:gross\s+margin|margin\s+kotor|\bgm\b)"
FIN_ROW_BURN = r"(?:burn)"

TRACTION_MOM = [
    r"(\d+(?:[.,]\d+)?)\s*%\s*(?:mom\b|m/m\b|month[- ]over[- ]month|per\s+month|monthly|per\s+bulan|bulanan)",
    r"(?:mom\b|month[- ]over[- ]month|pertumbuhan\s+bulanan)\s*(?:growth)?\s*(?:of|:|sebesar)?\s*(\d+(?:[.,]\d+)?)\s*%",
]

# ---------------------------------------------------------------------------
# Language detection (stop-word voting) — good enough to choose en vs id
# ---------------------------------------------------------------------------
STOPWORDS = {
    "en": {"the", "and", "for", "with", "of", "to", "in", "is", "are", "we", "our", "that", "this", "by", "from",
           "on", "as", "at", "it", "their", "your", "they", "you", "every", "into", "than", "has", "have"},
    "id": {"yang", "dan", "untuk", "dengan", "di", "dari", "ini", "itu", "pada", "kami", "ke", "adalah", "tidak",
           "atau", "dalam", "akan", "oleh", "para", "bagi", "kita", "sebagai", "secara", "tanpa", "lebih", "setiap",
           "sudah", "masih", "karena", "agar", "bisa"},
}

# Number words: Indonesian "M" means miliar, "jt" juta, "rb" ribu (see deckkit.unit_mult)

# ---------------------------------------------------------------------------
# UI strings for the HTML renderer
# ---------------------------------------------------------------------------
UI = {
    "en": {
        "prev": "Previous", "next": "Next", "notes": "Notes", "grid": "Overview", "print": "Print / PDF",
        "fullscreen": "Fullscreen", "theme": "Theme", "help": "Shortcuts", "close": "Close",
        "slide": "Slide", "of": "of", "no_notes": "No speaker notes for this slide.",
        "overflow": "Text overflows on slide(s):", "notes_title": "Speaker script",
        "sources": "Sources", "legend": "Provenance",
        "notes_total": "About {n} min at 150 words per minute.", "notes_secs": "About {n} s",
        "tag_VERIFIED": "Verified", "tag_SOURCED": "Sourced", "tag_BOTTOMS-UP": "Bottoms-up",
        "tag_ASSUMPTION": "Assumption", "help_title": "Keyboard shortcuts",
        "help_rows": [("Right arrow, Space, Page Down", "Next slide"), ("Left arrow, Page Up", "Previous slide"),
                      ("Home, End", "First or last slide"), ("G", "Slide overview"), ("S", "Speaker notes"),
                      ("T", "Switch light or dark theme"), ("F", "Fullscreen"), ("Esc", "Close overlays")],
    },
    "id": {
        "prev": "Sebelumnya", "next": "Berikutnya", "notes": "Catatan", "grid": "Ringkasan", "print": "Cetak / PDF",
        "fullscreen": "Layar penuh", "theme": "Tema", "help": "Pintasan", "close": "Tutup",
        "slide": "Slide", "of": "dari", "no_notes": "Tidak ada catatan pembicara untuk slide ini.",
        "overflow": "Teks meluap pada slide:", "notes_title": "Naskah pembicara",
        "sources": "Sumber", "legend": "Asal data",
        "notes_total": "Sekitar {n} menit dengan 150 kata per menit.", "notes_secs": "Sekitar {n} detik",
        "tag_VERIFIED": "Terverifikasi", "tag_SOURCED": "Bersumber", "tag_BOTTOMS-UP": "Bottoms-up",
        "tag_ASSUMPTION": "Asumsi", "help_title": "Pintasan keyboard",
        "help_rows": [("Panah kanan, Spasi, Page Down", "Slide berikutnya"), ("Panah kiri, Page Up", "Slide sebelumnya"),
                      ("Home, End", "Slide pertama atau terakhir"), ("G", "Ringkasan slide"),
                      ("S", "Catatan pembicara"), ("T", "Ganti tema terang atau gelap"), ("F", "Layar penuh"),
                      ("Esc", "Tutup panel")],
    },
}
