# Guided discovery (Mode A)

Use when the founder gives one to three sentences, or says they do not know what goes into a pitch deck.

## Rules

- **At most 2 questions per turn.** Each question asks for **one thing**. (The old Question 4 asked five; split them.)
- Ask in the founder's language. Plain, jargon-free words: if a normal person at a bar would not say it, rephrase it
  (the "bar test"). Never say TAM, ACV or ICP in a question.
- Skip anything you can infer from their message, an attached file, or `scan_context.py` output.
- Where the client supports tappable choices, use the options listed; always allow a free-text answer.
- Every answer that is a *fact* becomes `[VERIFIED: founder brief]` (or a named file/export). Answers like
  "probably" or "around" become `[ASSUMPTION]`.
- If the founder says "skip questions" or "just generate a draft": stop asking, draft immediately, use the fallbacks below,
  and finish with a checklist of what you assumed.
- Stop interviewing as soon as you can write a deck that passes the validator. Perfect is the enemy of reviewed.

## Question bank (ask roughly in this order)

| # | Purpose | English | Bahasa Indonesia | Feeds | If unknown |
|---|---|---|---|---|---|
| 1 | What it does | "In one or two plain sentences, what does your product do?" | "Dalam satu atau dua kalimat sederhana, produk Anda melakukan apa?" | Purpose, Solution | cannot proceed; ask again simpler |
| 2 | Who buys | "Who exactly is the customer (their job, the size of their company, their country)?" | "Siapa persisnya pelanggan Anda (jabatan, ukuran perusahaan, negara)?" | Purpose, Market | pick the narrowest plausible group, `[ASSUMPTION]` |
| 3 | How many | "Roughly how many of those customers exist, and how do you know?" | "Kira-kira ada berapa pelanggan seperti itu, dan dari mana Anda tahu?" | Market | build from any list the founder has; else `[ASSUMPTION]` and say so |
| 4 | Status quo | "How do they solve this problem today, and who does the work?" | "Bagaimana mereka mengatasi masalah ini sekarang, dan siapa yang mengerjakannya?" | Problem, Competition | name the likely status quo (spreadsheet, agency), `[ASSUMPTION]` |
| 5 | Cost of the pain | "How much time or money does the old way waste per customer, per month or per year?" | "Berapa waktu atau uang yang terbuang dengan cara lama itu per pelanggan, per bulan atau per tahun?" | Problem, Solution | omit the number; describe the pain in words |
| 6 | Proof | Choices: "Paying customers" / "Pilots or letters of intent" / "Waitlist or interviews only" / "Nothing yet" | Pilihan: "Pelanggan berbayar" / "Pilot atau surat minat" / "Hanya daftar tunggu atau wawancara" / "Belum ada" | Traction | "Nothing yet" -> qualitative status line, no digits |
| 7 | Proof, numbers | "What are the numbers, and which export or document shows them?" | "Berapa angkanya, dan ekspor atau dokumen mana yang menunjukkan itu?" | Traction | no source = no number |
| 8 | Price | Choices: "Per seat" / "By usage or volume" / "Flat subscription" / "Not decided" | Pilihan: "Per pengguna" / "Berdasarkan pemakaian" / "Langganan tetap" / "Belum ditentukan" | Business Model, Market | `[ASSUMPTION]` price from the nearest comparable product |
| 9 | Price, amount | "How much does one customer pay in a year?" | "Berapa yang dibayar satu pelanggan dalam setahun?" | Market, Financials | `[ASSUMPTION]`, mark clearly |
| 10 | Why now | "What changed in the last year or two that makes this possible now?" | "Apa yang berubah dalam satu atau dua tahun terakhir sehingga ini mungkin dilakukan sekarang?" | Why Now | search for a sourced catalyst or drop the slide |
| 11 | Edge | "What do you have that a well-funded copycat could not copy in a quarter?" | "Apa yang Anda miliki yang tidak bisa ditiru pesaing berdana besar dalam tiga bulan?" | Competition (moat) | state the honest answer; never write "our AI" |
| 12 | Team | "Who are the founders, and what have they built or run before that matters here?" | "Siapa para pendiri, dan apa yang pernah mereka bangun atau pimpin yang relevan?" | Team | cannot be invented; ask again |
| 13 | Raise | "How much are you raising, and for how many months of runway?" | "Berapa dana yang ingin Anda galang, dan untuk berapa bulan operasional?" | Ask | `[ASSUMPTION]` sized to 18 months of a plausible team |
| 14 | Milestone | "What should the money get you in 18 months (customers, revenue, a launch)?" | "Apa yang harus dicapai dengan dana itu dalam 18 bulan (pelanggan, pendapatan, peluncuran)?" | Ask | `[ASSUMPTION]` derived from the Financials table |
| 15 | Money split | "Roughly how would you split it between building the product, selling it and running the company?" | "Kira-kira bagaimana pembagiannya antara membangun produk, menjual, dan operasional?" | Ask | 45 / 40 / 15, `[ASSUMPTION]` |

Optional, only when relevant: brand colour and logo (`render_deck.py --accent --logo`), the investor audience, the
meeting length (picks the profile: 3 minutes -> `demo-day`, email first look -> `teaser`).

## Order of priority when time is short

1, 2, 4, 6/7, 13. Everything else can be drafted as an `[ASSUMPTION]` or a qualitative line and confirmed in the review.

## Closing the interview

Read back, in three lines, what you understood (customer, pain, proof, ask) and ask: "Anything here that is wrong?"
Then draft. Do not ask permission to start.
