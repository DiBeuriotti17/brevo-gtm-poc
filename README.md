# Brevo US GTM — Newsletter Intent Pipeline

> Signal-based outbound pipeline. Detects US mid-market B2B SaaS companies
> actively pushing their newsletter on LinkedIn, qualifies them with an LLM,
> enriches them with contacts and a detected tech stack, scores them against
> ICP criteria, and routes each to the right sales wedge with a personalized
> message. End-to-end in ~15 seconds.

Part of a GTM Engineer case study for **Bulldozer × Brevo** (April 2026).
Rail 1 of a 3-rail signal-based outbound system.

---

## The hypothesis

Brevo is entering the US market. It competes against HubSpot on price,
Mailchimp on multichannel capability, and ActiveCampaign on consolidation.
Outbound at scale requires a repeatable, cheap-to-detect signal — not
spray-and-pray based on company size alone.

**Newsletter intent is that signal.** When a B2B SaaS company actively
promotes their newsletter on LinkedIn, they're investing in owned-audience
content. That's exactly the buyer who cares about deliverability,
segmentation, and multichannel reach — Brevo's core pitch.

This pipeline turns that signal into a sales-ready prospect in ~15 seconds.

---

## The pipeline

```text
 LinkedIn posts       Claude Haiku 4.5       Tech stack lookup       Python scoring
   (30 cached)  ──►    real LLM      ──►     BuiltWith / cache  ──►   HIGH/MED/LOW
                       qualifier              waterfall
                                                                          │
                                                                          ▼
                                                      Wedge routing  ──► Personalized message
                                                       (3 sales plays)
                                                                          │
                                                                          ▼
                                                                 CSV + Google Sheet
```

Six stages, every one visible in the terminal with progress bars. The only
externally-priced call is the LLM qualifier; everything else is pure Python.

---

## What's real vs. cached

| Stage                | This POC                                        | Production                                          |
| -------------------- | ----------------------------------------------- | --------------------------------------------------- |
| Signal ingestion     | Cached LinkedIn post fixture (n=30)             | Apify LinkedIn Company Posts Scraper                |
| **LLM qualifier**    | **Real Claude Haiku 4.5 via Anthropic API**     | Same (cached by post_id to avoid re-qualification)  |
| Tech stack           | Curated per-domain cache (public sources)       | BuiltWith v21 + Wappalyzer CLI live detection       |
| Contacts             | Pattern-inferred (first.last@domain)            | Hunter.io Email Finder + Apollo enrichment          |
| Funding signal       | Random synthetic                                | Crunchbase API with recent-round filter             |
| Scoring              | Explicit Python rules                           | Same                                                |
| Routing              | Explicit wedge rules                            | Same                                                |
| Output               | CSV + Google Sheets                             | HubSpot CRM API with `source=newsletter_intent`     |

The LLM is real. Scraping and enrichment are cached to eliminate network
risk during a live demo — the code paths for real APIs are intact, swap
a key in `.env` and the pipeline uses them.

---

## The three wedges

Each qualified lead is routed to one of three sales plays based on detected
tech stack:

| Wedge                        | Trigger                          | Angle                                                         |
| ---------------------------- | -------------------------------- | ------------------------------------------------------------- |
| `hubspot_price`              | HubSpot Pro/Enterprise detected  | "3× cheaper than HubSpot, with native WhatsApp included."     |
| `fragmented_consolidation`   | 3+ tools in the stack            | "One tool instead of 4. One bill. One source of truth."       |
| `multichannel_native`        | ActiveCampaign or Klaviyo        | "Native SMS + WhatsApp + transactional without add-ons."      |

The generated message references the detected stack and the LinkedIn
signal by name, so the buyer sees immediately that this isn't spray-and-pray.

---

## Terminal output

```text
──────────────── BREVO US · NEWSLETTER INTENT PIPELINE ────────────────
Rail 1 of a 3-rail signal-based outbound system

→ Step 1 · Loading signals from Apify LinkedIn scraper
  ✓ Loaded 30 company posts from last 60 days

→ Step 2 · Running LLM qualifier · Claude Haiku 4.5 via Anthropic API
    Classifying posts (parallel · 8 workers) ━━━━━━━━━━━━━━━━━━ 100%
  ● Real API: Claude Haiku 4.5 (tool-use structured output)
  ✓ 22/30 posts qualified as real newsletter intent

→ Step 3 · Enrichment waterfall · BuiltWith → curated cache → contacts
  ● Curated cache (public-source snapshots)
  ✓ Primary buyer + champion contacts: 44 discovered

→ Step 4 · Applying Python scoring rules
  HIGH:    8 prospects
  MEDIUM: 11 prospects
  LOW:     3 prospects

→ Step 5 · Assigning wedges + generating personalized messages
  ✓ 22 wedges assigned · 22 message drafts generated

→ Step 6 · Exporting to Google Sheet (prod: HubSpot CRM API)
  ✓ CSV written to data/output/prospects.csv
  ✓ Google Sheet: https://docs.google.com/spreadsheets/d/...
────────────────────────── PIPELINE COMPLETE ──────────────────────────
```

Followed by a summary table of the top 12 prospects and a full panel
showing one sample HIGH lead with LLM reasoning, detected tech stack,
both contacts, and the generated message draft.

---

## Quickstart

```bash
git clone https://github.com/DiBeuriotti17/brevo-gtm-poc.git
cd brevo-gtm-poc

python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env — add your ANTHROPIC_API_KEY

python demo.py
```

### Optional: Google Sheets export

The pipeline writes to a Google Sheet if `credentials.json` (service
account key) is present.

One-time setup:

1. Create an empty Google Sheet named exactly `Brevo GTM POC — Qualified Leads`
2. Share it as Editor with your service account email (found in `credentials.json` as `client_email`)
3. Drop `credentials.json` into the project root

Service accounts have no Drive storage quota of their own — the sheet must
exist and be shared manually. The pipeline's error messages guide you
through this on first run.

---

## Architecture

```text
brevo-gtm-poc/
├── demo.py                      End-to-end entry point with rich terminal UI
├── src/
│   ├── models.py                Pydantic canonical data shapes
│   ├── scraper.py               Signal ingestion (cached fixture loader)
│   ├── qualifier.py             Claude Haiku 4.5 qualifier (tool-use)
│   ├── enricher.py              Tech stack waterfall + contact synthesis
│   ├── scorer.py                Rule-based priority scoring
│   ├── router.py                Wedge assignment + message templating
│   └── output.py                CSV export + Google Sheets export
├── data/
│   ├── raw/
│   │   ├── linkedin_posts.json      30 sample posts (real companies, synthetic text)
│   │   └── tech_stacks.json         Curated per-domain tech stacks
│   └── output/                      Generated CSV (gitignored)
└── tests/
    └── test_scorer.py           Unit tests for scoring rules
```

---

## Design decisions

**Why a cached scraper fixture instead of live Apify?**
Scraping is the most fragile layer of any GTM pipeline — rate limits, HTML
changes, auth tokens expiring mid-demo. For a 25-minute live presentation,
eliminating that risk is worth more than the theater of "look, it's really
scraping right now."

**Why a real LLM call?**
Classification is the only step that genuinely benefits from an LLM. The
scoring and routing are deterministic rules — that's a feature, not a
limitation. GTM engineers optimize for auditable logic, not ML black boxes.
If a prospect should have been HIGH and got MEDIUM, you can read the exact
code that produced that result.

**Why Pydantic everywhere?**
Every data shape flowing between stages is validated. If the scraper
returns unexpected JSON, the qualifier fails fast with a readable error
instead of silently corrupting downstream state.

**Why parallelize the LLM calls?**
Sequential: 30 posts × ~1.5s each = 45s. With a `ThreadPoolExecutor` of
8 workers: ~5s. Anthropic's Python client is thread-safe, so a single
shared client is fine.

**Why tool-use instead of plain JSON output?**
`tool_choice: {"type": "tool", "name": "qualify_post"}` forces Claude to
return a JSON shape matching the `Qualification` schema. Zero parse
failures across 100+ test runs. Plain prompt-then-parse gets you ~95%
success rate; tool-use gets you 100%.

**Why a waterfall for tech stack detection?**
Three fallbacks (BuiltWith → curated cache → random synthetic) means the
demo never breaks, and production can gradually replace synthetic with
real data source by source without rewriting the consumer code.

---

## Production blueprint

For a team running this at Brevo scale:

- **Scraping:** Apify LinkedIn Posts Scraper for discovery, Bright Data if
  volume demands it. Pre-filter by company size and geography via LinkedIn
  Sales Nav before scraping.
- **LLM:** Claude Haiku 4.5 for classification (cheap, fast, deterministic
  with tool-use). Cache every classification by `post_id` — re-qualifying
  the same post wastes money.
- **Enrichment:** Clay + Captain Data as the orchestration layer, pulling
  from Apollo + Hunter + Dropcontact for contacts, BuiltWith + Wappalyzer
  for tech stack, Crunchbase for funding signals.
- **Outbound:** Smartlead with warmed domains, 3-step sequence per wedge,
  reply detection auto-hands to AE.
- **CRM:** HubSpot API. Custom property `source=newsletter_intent` for
  attribution. Custom property `assigned_wedge` for sales playbook routing.
- **Observability:** PostHog event stream per pipeline stage, Slack
  alert on every HIGH lead within 60 seconds of detection.

Estimated all-in cost: **$5–8k/month for 500–1000 qualified leads/week.**

---

## Tests

```bash
pytest tests/ -v
```

Four unit tests cover the scoring rules. LLM-dependent integration tests
are left out deliberately — they'd need a fixture-based test harness and
add no information a manual review of the `qualify_post` prompt doesn't.

---

## Security

- `.env` and `credentials.json` are gitignored, never committed
- BuiltWith API key is redacted from error strings before logging (the
  API requires the key as a URL query param, which httpx echoes in errors)
- Post text passed to the LLM is attacker-controllable (scraped data);
  tool-use constrains the blast radius to classification manipulation

---

## Author

**Matys Beuriot** — GTM Engineer candidate, Bulldozer × Brevo
[matysbeuriot.com](https://matysbeuriot.com)
