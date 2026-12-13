"""Deterministic SEO Action Brief and Claude Code / Antigravity prompt generator.

Works with zero LLM API keys required — turns real crawled site data, competitor
titles, keyword clusters, internal links, and live SERP X-Ray findings into
ready-to-ship page specs and copy-paste coding agent prompts.
"""
from __future__ import annotations

import re


def _title_case_smart(text: str) -> str:
    minor = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}
    words = text.strip().split()
    out = []
    for idx, w in enumerate(words):
        lw = w.lower()
        if idx > 0 and lw in minor:
            out.append(lw)
        elif re.fullmatch(r"\d+[a-z]{1,2}", lw):
            out.append(lw)
        else:
            out.append(lw.capitalize())
    return " ".join(out)


def _brand_from_domain(site: str) -> str:
    stem = site.split(".")[0].replace("-", " ").replace("_", " ")
    return _title_case_smart(stem)


def build_action_brief(site: str, market_name: str, group: dict) -> dict:
    """Build a structured page brief and a ready-to-paste Claude Code / Antigravity prompt."""
    topic = group.get("topic") or ""
    action = group.get("action") or "Money Page"
    intent = group.get("intent") or "commercial"
    primary_vol = group.get("primary_volume")
    kd = group.get("kd")
    cpc = group.get("cpc")
    page = group.get("page")
    page_title = group.get("page_title") or ""
    page_h1 = group.get("page_h1") or ""
    missing_words = group.get("missing_title_words") or []
    internal_links = group.get("internal_links") or []
    terms = group.get("terms") or []
    xray = group.get("xray") or None

    brand = _brand_from_domain(site)
    topic_title = _title_case_smart(topic)
    slug = group.get("slug") or re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")

    # Collect unique top rival pages & titles
    rival_examples: list[dict] = []
    seen_urls: set[str] = set()
    for t in terms:
        for h in t.get("hits") or []:
            u = h.get("url") or ""
            if u and u not in seen_urls:
                seen_urls.add(u)
                rival_examples.append({
                    "host": h.get("host") or "",
                    "rank": h.get("rank"),
                    "url": u,
                    "title": h.get("title") or "",
                    "keyword": t.get("q") or "",
                })
    rival_examples.sort(key=lambda r: (r["rank"] if r["rank"] is not None else 999))
    top_rivals = rival_examples[:5]

    secondary_kws = [t["q"] for t in terms[1:12]]
    paa = (xray.get("paa") or []) if xray else []

    # Proposed URL, Title, H1 tailored to Action type
    if action == "Title Fix" and page:
        recommended_url = page
        missing_str = ", ".join(missing_words)
        if page_title:
            proposed_title = f"{topic_title} | {brand}"
        else:
            proposed_title = f"{topic_title} | {brand}"
        proposed_h1 = topic_title
        summary_action = (
            f"Update existing page {page} — its current title is missing key search words ({missing_str}). "
            f"Keep the existing URL to preserve rankings, refresh <title>, <h1>, and intro copy."
        )
    elif action == "Optimize" and page:
        recommended_url = page
        proposed_title = page_title or f"{topic_title} | {brand}"
        proposed_h1 = page_h1 or topic_title
        summary_action = (
            f"Strengthen existing page {page} against top-ranking competitors. "
            f"Expand subheadings to cover secondary terms, tighten above-the-fold intent match, and add internal links."
        )
    elif action == "Guide":
        recommended_url = f"https://{site}/guides/{slug}"
        proposed_title = f"{topic_title}: Complete Guide | {brand}"
        proposed_h1 = topic_title
        summary_action = (
            f"Publish an answer-first informational guide targeting '{topic}' and link directly "
            f"into your core commercial pages."
        )
    else:
        recommended_url = f"https://{site}/{slug}"
        proposed_title = f"{topic_title} | {brand}"
        proposed_h1 = topic_title
        summary_action = (
            f"Create a dedicated commercial landing/collection page for '{topic}' — "
            f"{group.get('sites', 1)} competitor(s) already rank in Google top 20 for this cluster."
        )

    # Suggested H2 structure
    h2s: list[str] = []
    if action == "Guide":
        h2s = [
            f"Quick Answer: {topic_title}",
            f"Key Things to Know About {topic_title}",
            "Step-by-Step Breakdown & Examples",
            "Common Mistakes to Avoid",
            "Frequently Asked Questions",
        ]
    else:
        h2s = [
            f"Featured {topic_title}",
            f"How to Choose the Right {topic_title}",
            "Materials, Sizing & Key Details" if intent in ("transactional", "commercial") else f"What to Expect With {topic_title}",
            f"Why Choose {brand}",
            f"{topic_title} FAQs",
        ]
    for q in paa[:4]:
        if q not in h2s:
            h2s.append(f"FAQ: {q}")

    # Build the copy-paste Claude Code / Antigravity prompt
    lines = [
        f"You are an expert technical SEO and conversion engineer working on {site} (target market: {market_name}).",
        "",
        f"TASK ({action.upper()}): {summary_action}",
        "",
        "TARGET KEYWORD DATA (real DataForSEO evidence):",
        f"- Primary keyword: {topic}",
        f"- Primary monthly volume: {primary_vol if primary_vol is not None else 'n/a'} | Intent: {intent} | KD: {kd if kd is not None else 'n/a'} | CPC: {'$' + str(round(cpc, 2)) if cpc is not None else 'n/a'}",
    ]
    if secondary_kws:
        lines.append(f"- Secondary keywords to weave naturally into H2s, copy, and FAQs: {', '.join(secondary_kws)}")
    if page:
        lines.append("")
        lines.append("EXISTING PAGE ON SITE:")
        lines.append(f"- URL: {page}")
        if page_title:
            lines.append(f"- Current <title>: {page_title}")
        if page_h1:
            lines.append(f"- Current <h1>: {page_h1}")
        if missing_words:
            lines.append(f"- Missing high-value words in current title: {', '.join(missing_words)}")

    lines.extend([
        "",
        "RECOMMENDED TARGET SPEC:",
        f"- Target URL: {recommended_url}",
        f"- Proposed <title> (keep under 60 chars): {proposed_title}",
        f"- Proposed <h1>: {proposed_h1}",
        "- Suggested H2 outline:",
    ])
    for h in h2s:
        lines.append(f"  - {h}")

    if top_rivals:
        lines.append("")
        lines.append("TOP COMPETITOR PAGES CURRENTLY RANKING ON GOOGLE:")
        for r in top_rivals:
            title_note = f' — "{r["title"]}"' if r["title"] else ""
            lines.append(f"- #{r['rank']} {r['url']}{title_note}")

    if xray:
        lines.append("")
        lines.append(f"LIVE SERP X-RAY FINDINGS (Beatable Score: {xray.get('beatable_score')}/100 — {xray.get('verdict')}):")
        for sig in xray.get("signals") or []:
            lines.append(f"- {sig}")
        if paa:
            lines.append("- Real 'People Also Ask' questions from Google to answer in FAQ schema:")
            for q in paa[:6]:
                lines.append(f"  - {q}")

    if internal_links:
        lines.append("")
        lines.append("EXISTING SITE PAGES TO ADD INTERNAL LINKS FROM (crawled from sitemap):")
        for il in internal_links[:6]:
            t = f' ({il["title"]})' if il.get("title") else ""
            lines.append(f"- {il['url']}{t}")

    lines.extend([
        "",
        "REQUIREMENTS:",
        "1. Inspect the existing codebase first to match our exact layout, design tokens, metadata pattern, and schema conventions.",
        "2. Do not fabricate prices, stats, or reviews — pull real products/data from the codebase.",
        "3. Add clean JSON-LD schema (CollectionPage/Product/Article + FAQPage if FAQs are included) and wire internal links from the pages listed above.",
        "4. Verify TypeScript/build passes and preview the rendered page before finishing.",
    ])

    return {
        "summary": summary_action,
        "recommended_url": recommended_url,
        "proposed_title": proposed_title,
        "proposed_h1": proposed_h1,
        "h2s": h2s,
        "paa": paa,
        "top_rivals": top_rivals,
        "internal_links": internal_links,
        "agent_prompt": "\n".join(lines),
    }
