# ISS Open SEO Suite (Keyword Gap & Money Pages v2.0)

**The free, open-source local alternative to $129–$200/mo SEO suites — powered by DataForSEO + real site crawling.**

Built step-by-step on the [Income Stream Surfers](https://www.youtube.com/@Incomestreamsurfers) YouTube channel. Every new episode unlocks another live module directly inside this repo — just run `git pull`.

[Get $5 Free DataForSEO Credit (No Card Needed)](https://l.dataforseo.com/4kED6OF) · [API Credentials](https://app.dataforseo.com/api-access) · [DataForSEO Pricing](https://dataforseo.com/pricing/dataforseo-labs)

> *Note: The DataForSEO signup link above is an affiliate link. Using it supports free open-source releases at zero extra cost to you. The software is 100% free under the MIT license.*

---

## Quick Start (Zero Dependencies — Python 3.10+ Only)

No `pip install`. No Node. No Docker.

```sh
git clone https://github.com/IncomeStreamSurfer/seo-keyword-gap-finder.git
cd seo-keyword-gap-finder
python3 app.py
```

- **Windows:** `py app.py`
- **macOS:** Double-click `start.command` or run `python3 app.py`
- Opens automatically at **http://127.0.0.1:8765**

Already cloned v1? Just run `git pull` and `python3 app.py` to get v2.0!

---

## Module 01 (LIVE): Keyword Gap & Money Pages v2.0

Why this beats paying $129/mo for Ahrefs Content Gap:

1. **$0 Real Site Crawl (Ahrefs doesn't do this):** Automatically reads your `robots.txt`, sitemaps (including nested indexes), Shopify `/collections.json` + `/products.json`, and fetches your real `<title>` & `<h1>` tags locally before spending a single API credit.
2. **Missing Title Word Detector (`Title Fix`):** Spots pages you *already have* where your `<title>` tag is missing a high-volume search modifier (for example, ranking for `"claddagh rings"` while missing `"irish"` in your title) — the fastest ROI wins on your site.
3. **Full DataForSEO Intelligence (`$0.00` extra per row):** Uses every field DataForSEO already returns — **Keyword Difficulty (KD)**, **Search Intent** (`Transactional` / `Commercial` / `Informational`), **12-Month Trend Sparklines**, **CPC**, **ETV**, and exact **Competitor `<title>` Tags**.
4. **Zero Junk Credits:** Filters API-side to competitors ranking in the **Top 20** (not rank #78 noise), scores true niche peers over mega-directories, deduplicates primary cluster volume (no inflated synonym sums), and automatically quarantines **competitor brand names** into a separate Hidden Noise tab.
5. **On-Demand Live SERP Weakness X-Ray (`$0.002` / keyword):** Click **X-Ray** on any row to inspect the live Top 10 Google results for Reddit/Quora/UGC forums, weak `<title>` mismatches, outdated articles, AI Overviews, and real **People Also Ask** questions — generating a **0–100 Beatable Score**.
6. **Ready-to-Ship Briefs & Claude Code / Antigravity Prompts:** Click any row to open the Action Drawer with recommended URL, `<title>`, `<h1>`, H2 outline, real internal links from your own crawled sitemap, and a one-click **Copy Claude Code / Antigravity Prompt** button (plus an optional BYO AI strategist for OpenAI, Anthropic, OpenRouter, or local Ollama).

---

## Suite Roadmap (Unlocked via `git pull`)

| Episode | Module | Replaces | Status |
| :--- | :--- | :--- | :--- |
| **EP 01** | **Keyword Gap & Money Pages v2.0** | Ahrefs Content Gap ($129/mo) | **LIVE** |
| **EP 02** | Weak-SERP Easy Keyword Hunter | LowFruits / Keyword Chef ($79/mo) | Coming Soon |
| **EP 03** | Google Maps 7×7 Geo-Grid Tracker | LocalFalcon / BrightLocal ($99/mo) | Coming Soon |
| **EP 04** | Live On-Page Content Optimizer | Surfer SEO ($99/mo) | Coming Soon |
| **EP 05** | SEO Client Prospector & Auto-Audit | Agency Prospecting Tools ($199/mo) | Coming Soon |
| **EP 06** | ChatGPT & AI Citation Tracker | AI Visibility Trackers ($150/mo) | Coming Soon |

---

## Cost, Privacy & Safety

- **Typical full scan:** `~$0.07` (Quick, 2 rivals) to `~$0.12` (Standard, 3 rivals). Live SERP X-Ray is `$0.002` per keyword. Balance check & site crawl are **`$0.00`**.
- **Built-in Spend Cap:** Configurable safety cap (`$0.15` – `$1.00`) stops before overspending.
- **100% Local:** Server binds strictly to `127.0.0.1` with origin checks and CSP headers. Your credentials and scan history stay in your own browser's local storage — no telemetry, no backend server, no account required.

## Run Offline Tests

```sh
python3 -m unittest -v
```
