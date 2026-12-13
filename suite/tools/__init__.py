"""Tool registry for the ISS Open SEO Suite.

Each YouTube episode ships a new module here so viewers simply run `git pull`
to unlock the latest DataForSEO-powered tool inside the same local workspace.
"""
from __future__ import annotations

SUITE_TOOLS = [
    {
        "id": "gap-finder",
        "episode": "EP 01",
        "name": "Keyword Gap & Money Pages",
        "short_name": "Gap Finder",
        "status": "live",
        "version": "2.0",
        "tagline": "Crawl your real site for $0, pull rival gaps with KD/intent/trends, detect title fixes, X-ray live SERPs, and export Claude Code briefs.",
        "replaces": "Ahrefs Content Gap ($129/mo)",
        "est_cost": "~$0.08–$0.16 / scan",
    },
    {
        "id": "easy-keywords",
        "episode": "EP 02",
        "name": "Weak-SERP Easy Keyword Hunter",
        "short_name": "Easy Keywords",
        "status": "coming_soon",
        "tagline": "Find commercial keywords where Reddit, Quora, forums, and mismatched titles rank on Page 1.",
        "replaces": "LowFruits / Keyword Chef ($79/mo)",
        "est_cost": "~$0.05 / run",
    },
    {
        "id": "maps-grid",
        "episode": "EP 03",
        "name": "Google Maps 7x7 Geo-Grid Tracker",
        "short_name": "Maps Grid",
        "status": "coming_soon",
        "tagline": "Interactive 49-pin local ranking heatmap across your city or county using DataForSEO Google Maps coordinates.",
        "replaces": "LocalFalcon / BrightLocal ($99/mo)",
        "est_cost": "~$0.10 / grid",
    },
    {
        "id": "onpage-optimizer",
        "episode": "EP 04",
        "name": "Live On-Page Content Optimizer",
        "short_name": "Content Scorer",
        "status": "coming_soon",
        "tagline": "Pull top 10 Google headings & entities, score your live URL 0–100, and highlight exact missing sections.",
        "replaces": "Surfer SEO ($99/mo)",
        "est_cost": "~$0.02 / keyword",
    },
    {
        "id": "client-prospector",
        "episode": "EP 05",
        "name": "SEO Client Prospector",
        "short_name": "Client Finder",
        "status": "coming_soon",
        "tagline": "Find local businesses bleeding organic traffic and auto-generate an evidence-backed 1-page audit report.",
        "replaces": "Agency Prospecting Suites ($199/mo)",
        "est_cost": "~$0.12 / city",
    },
    {
        "id": "ai-citations",
        "episode": "EP 06",
        "name": "ChatGPT & AI Citation Tracker",
        "short_name": "AI Citations",
        "status": "coming_soon",
        "tagline": "Track where competitors are cited in AI answers vs. your brand using DataForSEO LLM Mentions.",
        "replaces": "AI Visibility Platforms ($150/mo)",
        "est_cost": "~$0.06 / brand",
    },
]
