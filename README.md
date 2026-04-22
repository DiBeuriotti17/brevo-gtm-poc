# Brevo US GTM — Newsletter Intent POC

Signal-based outbound pipeline — Rail 1 of a 3-rail system designed for
Brevo's US market entry.

Part of a GTM Engineer case study for **Bulldozer × Brevo** (April 2026).

## What it does

Identifies US mid-market B2B companies actively pushing their newsletter on
LinkedIn, enriches them with buyer + champion contacts, scores them against
ICP criteria, routes them to the right wedge, and generates personalized
outbound messages — end-to-end in ~15 seconds.

## The pipeline

```
LinkedIn posts  ─►  Claude Haiku 4.5  ─►  Enrichment waterfall  ─►  Scoring
  (30 posts)       (real LLM qualifier)      (tech stack + contacts)     (HIGH/MED/LOW)

                                                                          │
                                                                          ▼
                                               Wedge routing  ─►  Personalized message
                                                                          │
                                                                          ▼
                                                                  CSV + Google Sheet
```

## Architecture

```
src/
├── models.py       # Pydantic canonical data shapes
├── scraper.py      # Signal ingestion (cached Apify fixture)
├── qualifier.py    # Real Claude Haiku 4.5 call (tool-use structured output)
├── enricher.py     # Tech stack waterfall: BuiltWith → curated cache → synthetic
├── scorer.py       # Rule-based Python scoring (HIGH/MEDIUM/LOW)
├── router.py       # Wedge assignment + message generation
└── output.py       # CSV + Google Sheets export

data/
├── raw/
│   ├── linkedin_posts.json   # 30 sample LinkedIn company posts
│   └── tech_stacks.json      # Curated per-company tech stacks (public sources)
└── output/                   # Generated CSV (gitignored)
```

## What's real vs. synthetic in this POC

| Layer | POC | Production |
|---|---|---|
| Signal ingestion | Cached JSON (30 posts) | Apify LinkedIn Company Posts Scraper |
| **LLM qualifier** | **Real Claude Haiku 4.5 via Anthropic API** | Same |
| Tech stack | Curated per-domain cache (public sources) | BuiltWith + Wappalyzer live detection |
| Contacts | Pattern-inferred (first.last@domain) | Hunter.io email-finder + Apollo |
| Funding | Random synthetic | Crunchbase API |
| Scoring | Real Python rules | Same |
| Routing | Real wedge assignment | Same |
| Output | CSV + optional Google Sheets | HubSpot CRM API with custom `source=newsletter_intent` property |

The LLM call is the star of the show — it's doing the heavy lifting of
classifying newsletter intent with reasoning. The enrichment layer is
abstracted behind a graceful waterfall: if BuiltWith is available it's used
live; otherwise the pipeline falls back to the curated cache.

## Setup

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your ANTHROPIC_API_KEY to .env
```

## Run

```bash
python demo.py
```

Outputs:
- `data/output/prospects.csv` — sorted by priority
- Google Sheet (if `credentials.json` present)

## Tests

```bash
pytest tests/
```

## Production stack (out of POC scope)

- **Scraping:** Apify LinkedIn Posts Scraper (or Bright Data for volume)
- **LLM:** Claude Haiku 4.5 for qualifier, Sonnet 4.5 for message generation at scale
- **Enrichment:** Clay + Captain Data orchestrating Apollo + Hunter + BuiltWith + Crunchbase
- **Outbound:** Smartlead with warmed domains
- **CRM:** HubSpot API with custom `source=newsletter_intent` property
- **Observability:** PostHog events + Slack alerts on HIGH leads

Estimated cost: $5-8k/month for 500-1000 qualified leads/week.

## Author

Matys Beuriot — [matysbeuriot.com](https://matysbeuriot.com)
