<div align="center">

<img src="docs/logo.svg" alt="Tallymark logo" width="120">

# Tallymark

**Catch it in the draft.**

Bill of lading checks that show the source line behind every value.

**[Try the live demo](https://tallymark-app.vercel.app)** (works on a phone, no login) · **[One-page overview](docs/Tallymark-Overview.pdf)** · **[Architecture](docs/ARCHITECTURE.md)** · [Report a wrong verdict](https://github.com/Tynashe13/Tallymark/issues/new)

[![Tests](https://github.com/Tynashe13/Tallymark/actions/workflows/tests.yml/badge.svg)](https://github.com/Tynashe13/Tallymark/actions/workflows/tests.yml) ![Python 3.12](https://img.shields.io/badge/Python%203.12-3776AB?logo=python&logoColor=white) ![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white) ![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?logo=supabase&logoColor=white) ![Vercel](https://img.shields.io/badge/Vercel-000000?logo=vercel&logoColor=white) ![Gemini optional](https://img.shields.io/badge/Gemini%20optional-8E75B2?logo=googlegemini&logoColor=white)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img alt="Tallymark showing one digit off in a draft bill of lading's gross weight" src="docs/screenshot.png">
</picture>

</div>

## Why this exists

A mistake in a draft Bill of Lading (BL) is easiest to fix before the bill is issued. Tallymark reads a shipping
inbox, finds the emails that ask for a document check, and compares the Shipping Instruction (SI) with the draft BL
on seven fields: shipper, consignee, notify party, port of loading, port of discharge, container count and gross
weight. Every value comes with the line it was read from. Anything Tallymark cannot decide goes to a person.

Built by a team of four for the Averis x Monash Hackathon 2026 (as "SDOC Check"), starting from a teammate's
prototype. It is a demo on synthetic data, not a production system. The original
[hackathon overview](docs/SDOC-Check-Overview.pdf) is kept for reference.

## Try it in two minutes

Open the live demo and use the search box, or add `#email_004` to the address to open an email directly.

| Email | What it shows |
|---|---|
| `email_001` | A clean check: "No mismatch detected" |
| `email_416` | One digit off in the gross weight (the landing page sample) |
| `email_004` | Two mismatches (consignee, notify party), each with the exact SI and BL line it was read from |
| `email_003` | A request for the draft BL: nothing to compare yet, and it says so instead of passing |
| `email_516` | A blank value: the case goes to review. Fill it in, press *Save & re-check*, then *Undo* |
| `email_501` | Wrong document: the "BL" attachment is really an invoice |
| `email_512`, `513`, `514` | Scanned pages: read by Gemini as a *suggestion*, tagged **AI-assisted**, with a disclaimer |
| `email_519`, `520` | Blank values: Gemini was asked and found nothing, so a grey note says so |
| Any quoted line | Click it, or an attachment, to open the **Test lab**: the whole document with the line each value was read from marked green, red or amber |

## How it decides

![How one email becomes a verdict](docs/architecture.png)

- **Rules decide.** Keyword rules sort the emails, label patterns find the seven fields, and fixed normalisation
  rules compare them. The AI is never asked whether two values match.
- **Every value shows its evidence:** the exact line of the source document, with the file name and line number.
  The tests check that each quote is verbatim.
- **Anything uncertain goes to a person:** a blank value, an unreadable scan, the wrong document or wording the
  extractor does not know. It never guesses and never reports a silent pass.
- **Gemini is optional and guarded.** It can classify an email the rules cannot place, fill a missing field only if
  it quotes a line that really is in the document, read a scanned page as a suggestion, and write a plain-language
  reason from the compared values. Anything it touches is tagged, and the verdict still comes from the rules.
- **No live AI calls while browsing.** Results and explanations are built offline and saved. For the three scanned
  emails (512 to 514), Gemini's readings were checked against the pages by hand: 21 of 21 values matched.

## What was measured

| | |
|---|---|
| Emails in the demo inbox | 520 (220 document checks: 63 clean, 46 mismatch, 20 for review, 91 waiting for the draft BL) |
| Field fuzzer | 1,274 formatting-only changes still match, 1,572 real defects caught, 988 blanked values sent to a person |
| Document fuzzer | 890 layout changes keep their verdict; unfamiliar wording is always escalated (267 of 267); 1,948 injected defects found in the right field |
| Organisers' ground truth | 100% on the given data and three freshly generated datasets (synthetic, so this is saturated: the fuzzers are the harder test) |
| A real bug found by the fuzzers | Weights 1 kg apart counted as equal. Fixed and covered by a test |
| Automated tests | 130 (2 are skipped on a default local run) |

Details, the method and the limits: [`validation/REPORT.md`](validation/REPORT.md). The team-labelled sample
(60 emails labelled by hand, blind to the system) is built but not yet labelled, and the report says so.

## Run it locally

You need Python 3.10 or newer (3.12 recommended).

```
git clone https://github.com/Tynashe13/Tallymark.git
cd Tallymark
pip install -r requirements.txt
python app.py
```

Open **http://localhost:5000**. On Mac or Linux use `python3` and `pip3`.

**Gemini is optional.** The app works without a key. To turn on live AI, copy `.env.example` to `.env`, add a free
key from [AI Studio](https://aistudio.google.com) as `GEMINI_API_KEY`, and check it with `python check_gemini.py`.

| Problem | Fix |
|---|---|
| `No module named 'flask'` (or another module) | Run `pip install -r requirements.txt` again. |
| Sidebar says "AI off" although you added a key | The file must be named exactly `.env`, sit beside `app.py`, and the app must be restarted. |
| A 404 error mentioning the model | Set `GEMINI_MODEL` in `.env` to a model listed by `python check_gemini.py --models`. |
| `Address already in use` | Mac or Linux: `PORT=5001 python app.py`. Windows PowerShell: `$env:PORT=5001; python app.py`. |

### Tests and scoring

```
python -m unittest discover -s tests -t . -v
python pipeline.py data
python tools/score_cli.py submission.json --ground-truth path/to/ground_truth.json
```

The tests use a simulated AI, so they need no key. The scoring tool needs the organisers' `ground_truth.json`, which
is not in this repository.

### Rebuild the saved AI results (optional)

```
python precompute.py --with-ai
python explain.py
```

The first rebuilds `results.json` and refuses to write it if any AI call failed. The second writes
`explanations.json`, the plain-language reasons.

## Deploy (Vercel + Supabase)

The app runs on Vercel and keeps reviewer decisions in Supabase. Pushing to `main` deploys it; other branches
get a private preview.

1. In Vercel, import the GitHub repo (it detects Flask from `vercel.json`).
2. Add Supabase to the project (Storage tab). This sets `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
3. In Supabase, open the SQL Editor and run `supabase/schema.sql` once.
4. Optional: add `GEMINI_API_KEY` (and `GEMINI_MODEL`) in the project's environment variables. Without a
   key the app runs rules-only. Environment changes need a redeploy.
5. Check `/healthz` on the live URL: it should say `"ready":true` and `"reviews":"supabase"`.

`results.json` holds the checked results for every email, so the app is ready as soon as it starts. It is tied to
the data and the checking code by a fingerprint. After changing either, run `python precompute.py` and commit the new
file (`python precompute.py --check` says whether it is up to date). `.gitattributes` marks attachments as binary,
because Git on Windows can otherwise rewrite line endings inside small PDFs and break them.

## Known limits

- All data is synthetic, and there is no login: reviewer decisions are stored per email, not per user.
- The demo database is shared, so one visitor's changes show for the next. The baseline is 63 no mismatch,
  46 mismatches, 20 needing review and 91 awaiting the draft BL.
- The keyword rules that classify emails were written from this dataset's wording. A real inbox would need them widened.
- On scanned emails only the SI page is read by Gemini; the BL side is left for the reviewer.
- Only cases that need review can be edited in the app.

## Roadmap

- **In-app document viewer, next step.** The Test lab already opens a document with the differing line marked; the
  next step is two documents side by side, with editing right where the line is marked.
- **Provider resilience.** A second AI provider, with every scan reading re-validated against the pages, because our
  AI evidence so far was gathered on Gemini only.
- **Authentication and reviewer identity.** Sign-in, with every decision recorded against a named reviewer.
- **Real user testing.** Try it with real shipping/forwarding staff and report what they find.
- **Real-time monitoring.** Watch errors, AI failures and usage as they happen.
- **Widen the sorting rules.** Extend the keyword rules beyond this dataset's wording for a real inbox.

## Validation lab

`python -m validation.run` writes [`validation/REPORT.md`](validation/REPORT.md) (seeded, rules only, no API calls):

- **Field fuzzer** (`validation/fuzz.py`): real value pairs that agree are rewritten. Formatting changes must
  still match, changes of meaning must be flagged, blanked values must go to a person.
- **Document fuzzer** (`validation/fuzz_docs.py`): real SI/BL text files are re-laid-out, given wording the
  extractor does not know (it must escalate, never report a clean pass), or given a real defect (it must be
  found in the right field).
- **Organisers' ground truth** (`python -m validation.run --organiser DIR`): the organisers' scorer on their
  data and on three fresh datasets. Their files are not in this repository; only the scores are saved.
- **Team-labelled sample**: `validation/label_packet/packet.html` holds 60 emails with no system answers.
  Teammates label them, drop the CSVs into `validation/labels/`, and the report compares them with the system.

The tests in `tests/test_validation.py` run the same fuzzers, so a change to the checking rules that breaks
one fails the suite.

## Project layout

| File | Job |
|---|---|
| `classify.py` | Stage 1: what kind of email is it? |
| `readers.py`  | Turn txt / pdf / docx / xlsx attachments into plain text |
| `extract.py`  | Find the 7 fields, whatever the label wording, and keep the source line of each |
| `compare.py`  | Normalise values and compare SI vs BL |
| `llm.py`      | Optional Gemini helpers (cached, retried, capped, with a fallback model; never crash the run) |
| `explain.py`  | Gemini-written plain-language reasons for mismatches and review cases (checked, saved, never deciding) |
| `pipeline.py` | Runs everything and produces one result per email |
| `app.py` + `static/index.html` | The web app (API + Apple-Mail-style interface) |
| `store.py`    | Where reviewer decisions live: Supabase, or a local file |
| `snapshot.py`, `precompute.py`, `results.json` | Precomputed results with a fingerprint, so start-up is instant |
| `validation/` | Fuzzers, the labelling packet and the validation report |
| `docs/` | Logo, screenshot, diagrams, overview and the architecture document |
| `supabase/schema.sql` | The one table the app needs |
| `vercel.json` | Vercel settings |
| `tests/` | 130 automated tests. 2 skip because the saved results include Gemini output; 3 more skip without Node |
