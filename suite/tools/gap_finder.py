"""Module 01: Keyword Gap & Money Pages Engine (v2.0).

Upgrades over v1:
- $0 real site crawler (robots.txt + sitemaps + Shopify JSON + real <title>/<h1> tags)
- Uses ALL paid DataForSEO fields already returned in domain_intersection (KD, intent,
  12-month trend sparklines, CPC, ETV, rival <title>, avg referring domains)
- Smart rival peer scoring + interactive Discover Rivals preview
- API-side filtering (rival top-20 rank, min volume, max KD) so zero credits are wasted on rank-#78 junk
- Automatic competitor-brand noise detector (moved to Hidden Noise tab, never polluting money pages)
- Deduplicated Primary Volume (no inflated synonym sums) + transparent 0-100 Opportunity Score
- Real Title-Fix detector (spots missing high-value words in your existing page's <title>)
- On-demand Live SERP Weakness X-Ray ($0.002/keyword: forums, weak titles, stale years, PAA, AI Overview)
- Real internal-link suggestions from your crawled sitemap + copy-paste Claude Code / Antigravity prompts
"""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import unquote, urlsplit

from suite.brief import build_action_brief
from suite.crawler import crawl_site_inventory, enrich_page_meta, fetch_bytes
from suite.dataforseo import (
    FORUM_AND_UGC_DOMAINS,
    MARKETS,
    DataForSEOClient,
    build_filters,
    clean_domain,
    default_transport,
    encode_auth,
    is_mega_domain,
    root_label,
)

STOP_WORDS = {
    "a", "an", "the", "in", "on", "to", "and", "for", "of", "from", "with", "at", "by",
    "or", "as", "is", "are", "be", "this", "that", "it", "your", "our", "my",
    "buy", "online", "best", "top", "near", "me", "cheap", "sale", "shop", "store",
    "www", "html", "htm", "php", "index", "com", "org", "net", "ie", "uk", "co",
}

PATH_NOISE = {
    "collection", "collections", "category", "categories", "product", "products",
    "blog", "blogs", "post", "posts", "article", "articles", "guide", "guides",
    "store", "shop", "page", "pages", "en", "us", "uk", "ie", "en-us", "en-gb", "en-ie",
    "tag", "tags", "news", "archive", "item", "items",
}

GUIDE_PREFIX_RE = re.compile(
    r"^(?:how|why|what|when|where|who|which|can|does|do|is|are|should|meaning|history|guide|tips|ideas)\b",
    re.IGNORECASE,
)
GUIDE_SUFFIX_RE = re.compile(
    r"\b(?:meaning|history|symbolism|etiquette|rules|guide|tutorial|vs|versus|difference|meaning of|how to|what does|what finger)\b",
    re.IGNORECASE,
)
COMMERCIAL_RE = re.compile(
    r"\b(?:buy|price|prices|cost|shop|store|for sale|near me|wedding|engagement|mens|men|womens|women|"
    r"gold|silver|platinum|white gold|rose gold|diamond|emerald|custom|handcrafted|handmade|custom|venue|venues|package|packages|hire|book|booking)\b",
    re.IGNORECASE,
)
STALE_YEAR_RE = re.compile(r"\b(201[5-9]|202[0-4])\b")


def stem(word: str) -> str:
    w = word.lower()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def tokenize(text: str, extra_stop: set[str] | None = None) -> set[str]:
    clean = unquote(text or "").lower().replace("'", "").replace("’", "")
    words = re.findall(r"[a-z0-9]+", clean)
    blocked = STOP_WORDS | (extra_stop or set())
    return {stem(w) for w in words if len(w) > 1 and w not in blocked}


def page_tokens(page: dict) -> tuple[set[str], set[str]]:
    """Return (all_tokens, title_h1_tokens) for a crawled site page."""
    path_toks = tokenize(urlsplit(page["url"]).path, PATH_NOISE)
    title_toks = tokenize(page.get("title") or "")
    h1_toks = tokenize(page.get("h1") or "")
    return (path_toks | title_toks | h1_toks), (title_toks | h1_toks)


def compute_trend(monthly: list[dict] | None) -> dict:
    """Compute 12-month sparkline values and recent-vs-prior trend %."""
    if not monthly or not isinstance(monthly, list):
        return {"points": [], "pct": None, "label": "Steady"}
    ordered = sorted(
        [m for m in monthly if isinstance(m, dict) and m.get("year") and m.get("month")],
        key=lambda m: (m["year"], m["month"]),
    )[-12:]
    pts = [int(m.get("search_volume") or 0) for m in ordered]
    if len(pts) < 6 or sum(pts) == 0:
        return {"points": pts, "pct": None, "label": "Steady"}
    recent = sum(pts[-3:]) / 3.0
    prior = sum(pts[:3]) / 3.0
    if prior <= 0:
        pct = 100 if recent > 0 else 0
    else:
        pct = int(round(((recent - prior) / prior) * 100))
    pct = max(-99, min(999, pct))
    peak = max(pts)
    avg = sum(pts) / len(pts)
    if avg > 0 and peak >= avg * 2.4:
        label = "Seasonal"
    elif pct >= 20:
        label = "Rising"
    elif pct <= -20:
        label = "Declining"
    else:
        label = "Steady"
    return {"points": pts, "pct": pct, "label": label}


def build_rival_brand_stems(rivals: list[str], site: str) -> set[str]:
    """Build tokens likely to represent competitor brand names (excluding your own brand/niche words)."""
    site_words = set(re.findall(r"[a-z0-9]+", root_label(site).lower()))
    site_stem = root_label(site).lower()
    stems: set[str] = set()
    generic_niche = {
        "ring", "rings", "irish", "celtic", "gold", "silver", "jewelry", "jewellery", "jeweler", "jeweller",
        "wedding", "weddings", "house", "hotel", "park", "estate", "venue", "venues", "shop", "store",
        "online", "best", "official", "ireland", "galway", "dublin", "sligo", "seo", "marketing", "agency",
        "digital", "studio", "design", "group", "direct", "world", "club", "hub", "pro", "hq",
    }
    for host in rivals:
        label = root_label(host).lower()
        # Keep the full concatenated domain stem if it's distinct from the target site & not generic
        if len(label) >= 4 and label != site_stem and label not in generic_niche:
            stems.add(label)
        # Also split hyphenated brand tokens
        for part in re.split(r"[-_]+", label):
            if len(part) >= 4 and part not in generic_niche and part not in site_words and part not in site_stem:
                stems.add(part)
    return stems


def is_competitor_brand_query(keyword: str, intent: str | None, rival_stems: set[str], rival_hosts: list[str]) -> bool:
    kw_low = keyword.lower().strip()
    kw_compact = re.sub(r"[^a-z0-9]", "", kw_low)
    kw_words = set(re.findall(r"[a-z0-9]+", kw_low))
    for host in rival_hosts:
        if host in kw_low:
            return True
    for b in rival_stems:
        if b in kw_words or (len(b) >= 6 and b in kw_compact):
            return True
    # Navigational queries where no commercial/guide signal exists are almost always brand lookups
    if intent == "navigational" and not COMMERCIAL_RE.search(kw_low) and not GUIDE_PREFIX_RE.search(kw_low):
        return True
    return False


def infer_intent(df_intent: str | None, keyword: str, cpc: float | None) -> str:
    if df_intent in ("transactional", "commercial", "informational", "navigational"):
        return df_intent
    if GUIDE_PREFIX_RE.search(keyword) or GUIDE_SUFFIX_RE.search(keyword):
        return "informational"
    if COMMERCIAL_RE.search(keyword) or (cpc is not None and cpc >= 0.8):
        return "commercial"
    return "informational"


def opportunity_score(
    primary_vol: int | None,
    kd: int | None,
    cpc: float | None,
    etv: float | None,
    sites: int,
    intent: str,
    trend_pct: int | None,
    action: str,
) -> tuple[int, dict]:
    """Compute a transparent 0-100 Opportunity Score with component breakdown."""
    # 1. Commercial / Intent value (0-25)
    intent_pts = {"transactional": 25, "commercial": 22, "informational": 12, "navigational": 4}.get(intent, 14)
    if action == "Title Fix":
        intent_pts = min(25, intent_pts + 5)  # Fastest ROI!

    # 2. Winnability / KD (0-25)
    if kd is None:
        kd_pts = 14
    elif kd <= 15:
        kd_pts = 25
    elif kd <= 30:
        kd_pts = 21
    elif kd <= 45:
        kd_pts = 15
    elif kd <= 60:
        kd_pts = 9
    else:
        kd_pts = 4

    # 3. Multi-rival proof (0-20)
    rival_pts = min(20, 8 + (sites - 1) * 6)

    # 4. Demand & Traffic Value (0-22)
    v = primary_vol or 0
    if v >= 5000:
        vol_pts = 16
    elif v >= 1500:
        vol_pts = 14
    elif v >= 500:
        vol_pts = 11
    elif v >= 150:
        vol_pts = 8
    elif v >= 50:
        vol_pts = 5
    else:
        vol_pts = 2
    val_bonus = 6 if (cpc or 0) >= 1.5 or (etv or 0) >= 200 else 3 if (cpc or 0) >= 0.5 or (etv or 0) >= 50 else 0
    demand_pts = min(22, vol_pts + val_bonus)

    # 5. Trend momentum (0-8)
    if trend_pct is not None and trend_pct >= 25:
        trend_pts = 8
    elif trend_pct is not None and trend_pct >= 5:
        trend_pts = 6
    elif trend_pct is not None and trend_pct <= -25:
        trend_pts = 1
    else:
        trend_pts = 4

    total = max(1, min(100, intent_pts + kd_pts + rival_pts + demand_pts + trend_pts))
    return total, {
        "intent": intent_pts,
        "winnability": kd_pts,
        "rival_proof": rival_pts,
        "demand": demand_pts,
        "trend": trend_pts,
    }


def discover_rivals(form: dict, transport=default_transport) -> dict:
    """Preview and score organic peer competitors (~$0.015) so user can pick rivals before scanning."""
    site = clean_domain(form.get("site", ""))
    market = int(form.get("market", 2840))
    if market not in MARKETS:
        raise ValueError("Select a supported Google market.")
    auth = encode_auth(form.get("login", ""), form.get("password", ""))
    lang = MARKETS[market]["lang"]
    client = DataForSEOClient(auth, budget_usd=0.05, transport=transport)

    raw_items = client.post_labs(
        "competitors_domain",
        {
            "target": site,
            "location_code": market,
            "language_code": lang,
            "exclude_top_domains": True,
            "item_types": ["organic"],
        },
        limit=25,
    )

    peers = _rank_competitors(raw_items, site, limit=12)
    return {
        "site": site,
        "market": market,
        "peers": peers,
        "cost": round(client.cost, 6),
    }


def _rank_competitors(items: list[dict], site: str, limit: int = 12) -> list[dict]:
    """Score competitors by topical peer relevance rather than mega-store size."""
    peers: list[dict] = []
    seen: set[str] = set()
    for item in items:
        raw_dom = item.get("domain") or ""
        try:
            host = clean_domain(raw_dom)
        except ValueError:
            continue
        if (
            host == site
            or host.endswith("." + site)
            or site.endswith("." + host)
            or host in seen
            or is_mega_domain(host)
        ):
            continue
        seen.add(host)

        intersections = int(item.get("intersections") or 0)
        full_org = ((item.get("full_domain_metrics") or {}).get("organic") or {})
        rel_org = ((item.get("metrics") or {}).get("organic") or {})
        total_kws = int(full_org.get("count") or rel_org.get("count") or 0)
        etv = round(float(full_org.get("etv") or rel_org.get("etv") or 0.0), 1)
        avg_pos = round(float(item.get("avg_position") or 0.0), 1) if item.get("avg_position") is not None else None

        # Relevance score favors high shared keywords without being a 500k-keyword mega-retailer
        size_penalty = 1.0
        if total_kws > 50_000:
            size_penalty = 0.45
        elif total_kws > 15_000:
            size_penalty = 0.7
        peer_score = round(intersections * size_penalty, 2)

        peers.append({
            "domain": host,
            "intersections": intersections,
            "total_keywords": total_kws,
            "etv": etv,
            "avg_position": avg_pos,
            "peer_score": peer_score,
        })

    peers.sort(key=lambda p: (-p["peer_score"], -p["intersections"]))
    return peers[:limit]


def cluster_and_match(
    rows: list[dict],
    site: str,
    market_name: str,
    site_pages: list[dict],
    rivals: list[str],
    fetcher=fetch_bytes,
    enrich_live_meta: bool = True,
) -> tuple[list[dict], list[dict]]:
    """Cluster raw DataForSEO rows, separate brand noise, match against real site pages, and generate briefs."""
    rival_stems = build_rival_brand_stems(rivals, site)

    # 1. Deduplicate exact keywords across rivals
    unique: dict[str, dict] = {}
    for row in rows:
        q = " ".join((row.get("q") or "").lower().split())
        if not q or not tokenize(q):
            continue
        x = unique.setdefault(
            q,
            {
                "q": q,
                "volume": None,
                "cpc": None,
                "kd": None,
                "intent": None,
                "competition": None,
                "monthly": None,
                "ref_domains": None,
                "etv": 0.0,
                "hits": [],
            },
        )
        if row.get("volume") is not None:
            x["volume"] = max(x["volume"] or 0, int(row["volume"]))
        if row.get("cpc") is not None:
            x["cpc"] = max(x["cpc"] or 0.0, float(row["cpc"]))
        if row.get("kd") is not None:
            x["kd"] = int(row["kd"]) if x["kd"] is None else min(x["kd"], int(row["kd"]))
        if row.get("intent") and not x["intent"]:
            x["intent"] = row["intent"]
        if row.get("competition") and not x["competition"]:
            x["competition"] = row["competition"]
        if row.get("monthly") and not x["monthly"]:
            x["monthly"] = row["monthly"]
        if row.get("ref_domains") is not None:
            x["ref_domains"] = int(row["ref_domains"])
        if row.get("etv") is not None:
            x["etv"] = round(max(x["etv"], float(row["etv"])), 1)

        hit = {
            "host": row.get("host") or "",
            "rank": row.get("rank"),
            "url": row.get("url") or "",
            "title": row.get("title") or "",
            "etv": round(float(row["etv"]), 1) if row.get("etv") is not None else None,
        }
        # Avoid exact duplicate rival+url entries
        if not any(h["host"] == hit["host"] and h["url"] == hit["url"] for h in x["hits"]):
            x["hits"].append(hit)

    # 2. Group into topic clusters (same normalized token set OR shared competitor URL with strong lexical overlap)
    groups_raw: list[dict] = []
    for x in sorted(unique.values(), key=lambda r: (-(r["volume"] or 0), r["kd"] if r["kd"] is not None else 999)):
        words = tokenize(x["q"])
        urls = {
            h["url"].split("?")[0].rstrip("/")
            for h in x["hits"]
            if h.get("url") and urlsplit(h["url"]).path.strip("/")
        }
        placed = False
        for g in groups_raw:
            overlap = len(words & g["words"]) / max(1, len(words | g["words"]))
            if words == g["words"] or (urls & g["urls"] and overlap >= 0.45):
                g["terms"].append(x)
                g["urls"].update(urls)
                placed = True
                break
        if not placed:
            groups_raw.append({"words": words, "urls": set(urls), "terms": [x]})

    # 3. Build rich site page token index (URL path + real <title> + real <h1>)
    pages_by_url = {p["url"]: p for p in site_pages}
    indexed_pages = []
    for p in site_pages:
        all_toks, th_toks = page_tokens(p)
        if all_toks:
            indexed_pages.append((p, all_toks, th_toks))

    # First pass to find matched pages that might still need live <title>/<h1> enrichment
    prelim_matches: list[str] = []
    for g in groups_raw:
        words = g["words"]
        best_score = 0.0
        best_url = None
        for p, all_toks, _ in indexed_pages:
            score = (2.0 * len(words & all_toks)) / (len(words) + len(all_toks))
            if score > best_score:
                best_score = score
                best_url = p["url"]
        if best_url and best_score >= 0.45:
            prelim_matches.append(best_url)

    if enrich_live_meta and prelim_matches:
        updated = enrich_page_meta(pages_by_url, prelim_matches, fetcher=fetcher)
        if updated:
            indexed_pages = []
            for p in pages_by_url.values():
                all_toks, th_toks = page_tokens(p)
                if all_toks:
                    indexed_pages.append((p, all_toks, th_toks))

    # 4. Finalize each cluster: intent, volume, trend, site match, title-fix detection, internal links, brief
    opportunities: list[dict] = []
    noise: list[dict] = []

    for idx, g in enumerate(groups_raw):
        words = g["words"]
        terms = g["terms"]
        head = terms[0]
        topic = head["q"]

        # Sort hits inside each term by rank ascending
        for t in terms:
            t["hits"].sort(key=lambda h: h["rank"] if h["rank"] is not None else 999)

        # Primary volume = head term volume (never double-counted!); also provide cluster raw sum
        vols = [t["volume"] for t in terms if t["volume"] is not None]
        primary_vol = max(vols) if vols else None
        cluster_vol = sum(vols) if vols else None

        kds = [t["kd"] for t in terms if t["kd"] is not None]
        kd = min(kds) if kds else None

        cpcs = [t["cpc"] for t in terms if t["cpc"] is not None]
        cpc = round(max(cpcs), 2) if cpcs else None

        etv = round(sum(t["etv"] or 0.0 for t in terms), 1)
        ref_domains = next((t["ref_domains"] for t in terms if t["ref_domains"] is not None), None)
        best_rank = min(
            (h["rank"] for t in terms for h in t["hits"] if h.get("rank") is not None),
            default=None,
        )
        sites = len({h["host"] for t in terms for h in t["hits"] if h.get("host")})
        trend = compute_trend(head.get("monthly"))
        intent = infer_intent(head.get("intent"), topic, cpc)

        brand_noise = is_competitor_brand_query(topic, head.get("intent"), rival_stems, rivals)

        # Match against user's crawled site pages (weighted: title/H1 match counts extra)
        best_match = None
        best_score = 0.0
        scored_internal: list[tuple[float, dict]] = []

        for p, all_toks, th_toks in indexed_pages:
            shared = words & all_toks
            if not shared:
                continue
            dice = (2.0 * len(shared)) / (len(words) + len(all_toks))
            coverage = len(shared) / max(1, len(words))
            # Boost when title/H1 directly shares topic tokens
            th_boost = 0.08 if (words & th_toks) else 0.0
            combined = min(1.0, (0.65 * dice + 0.35 * coverage) + th_boost)
            if combined > best_score:
                best_score = combined
                best_match = (p, all_toks, th_toks)
            if len(shared) >= 1:
                scored_internal.append((combined, p))

        matched_page = None
        page_title = ""
        page_h1 = ""
        missing_title_words: list[str] = []

        if best_match and best_score >= 0.45:
            p, all_toks, th_toks = best_match
            matched_page = p["url"]
            page_title = p.get("title") or ""
            page_h1 = p.get("h1") or ""
            # Check for exact missing words in the page's actual <title> / <h1>!
            if th_toks:
                # Preserve original readable words from topic whose stem isn't in title/h1
                for raw_w in re.findall(r"[a-z0-9]+", topic.lower()):
                    if len(raw_w) <= 1 or raw_w in STOP_WORDS:
                        continue
                    if stem(raw_w) not in th_toks and raw_w not in missing_title_words:
                        missing_title_words.append(raw_w)

        # Subcategory modifiers that usually warrant their own dedicated landing/collection page
        DISTINCT_MODIFIERS = {
            "white", "rose", "yellow", "silver", "gold", "platinum", "diamond", "emerald", "sapphire", "ruby",
            "birthstone", "engagement", "wedding", "mens", "men", "womens", "women", "ladies", "kids", "child",
            "vintage", "antique", "custom", "engraved", "wholesale", "luxury", "budget", "small", "large", "elopement",
        }
        missing_distinct = [w for w in missing_title_words if w in DISTINCT_MODIFIERS]

        # Action classification
        if brand_noise:
            action = "Brand Noise"
        elif not indexed_pages:
            action = "Guide" if intent == "informational" else "Money Page"
        elif (
            matched_page
            and best_score >= 0.65
            and len(missing_title_words) == 1
            and not missing_distinct
            and (page_title or page_h1)
        ):
            # Existing page is the right page — just missing 1 non-subcategory search modifier in <title> (e.g. "irish")
            action = "Title Fix"
        elif matched_page and best_score >= 0.78 and not missing_distinct:
            action = "Optimize"
        elif matched_page and best_score >= 0.68 and not missing_title_words:
            action = "Optimize"
        elif intent == "informational" or GUIDE_PREFIX_RE.search(topic) or GUIDE_SUFFIX_RE.search(topic):
            action = "Guide"
        else:
            action = "Money Page"

        # Internal links: related pages from the user's site (excluding the matched page itself)
        scored_internal.sort(key=lambda pair: (-pair[0], len(pair[1]["url"])))
        internal_links = []
        for sc, p in scored_internal:
            if p["url"] == matched_page:
                continue
            internal_links.append({
                "url": p["url"],
                "title": p.get("title") or "",
                "relevance": round(sc, 2),
            })
            if len(internal_links) >= 5:
                break

        opp_score, breakdown = opportunity_score(
            primary_vol, kd, cpc, etv, sites, intent, trend["pct"], action
        )

        slug = "-".join(re.findall(r"[a-z0-9]+", topic.lower()))
        top_rival_title = next(
            (h["title"] for t in terms for h in t["hits"] if h.get("title")),
            "",
        )

        entry = {
            "id": f"grp-{idx + 1}",
            "topic": topic,
            "slug": slug,
            "action": action,
            "intent": intent,
            "score": opp_score,
            "score_breakdown": breakdown,
            "primary_volume": primary_vol,
            "cluster_volume": cluster_vol,
            "volume": primary_vol,  # backward-compatible alias
            "kd": kd,
            "cpc": cpc,
            "etv": etv,
            "ref_domains": ref_domains,
            "best_rival_rank": best_rank,
            "top_rival_title": top_rival_title,
            "sites": sites,
            "trend": trend,
            "page": matched_page,
            "page_title": page_title,
            "page_h1": page_h1,
            "match_score": round(best_score, 2) if matched_page else 0.0,
            "missing_title_words": missing_title_words,
            "internal_links": internal_links,
            "terms": [
                {
                    "q": t["q"],
                    "volume": t["volume"],
                    "cpc": t["cpc"],
                    "kd": t["kd"],
                    "intent": t["intent"],
                    "hits": t["hits"],
                }
                for t in terms
            ],
            "xray": None,
        }
        entry["brief"] = build_action_brief(site, market_name, entry)

        if brand_noise:
            noise.append(entry)
        else:
            opportunities.append(entry)

    opportunities.sort(key=lambda g: (-g["score"], -(g["primary_volume"] or 0)))
    noise.sort(key=lambda g: -(g["primary_volume"] or 0))
    return opportunities, noise


def run_gap_scan(form: dict, transport=default_transport, fetcher=fetch_bytes) -> dict:
    """Execute the full Module 01 Keyword Gap & Money Pages scan."""
    site = clean_domain(form.get("site", ""))
    market = int(form.get("market", 2840))
    if market not in MARKETS:
        raise ValueError("Select a supported Google market.")
    market_info = MARKETS[market]
    lang = market_info["lang"]
    auth = encode_auth(form.get("login", ""), form.get("password", ""))

    focus = (form.get("focus") or "").strip().lower()
    if focus and (not re.fullmatch(r"[\w '’-]{1,60}", focus) or "_" in focus):
        raise ValueError("Use letters, numbers, spaces or hyphens in the topic filter.")

    budget_usd = float(form.get("budget") or 0.25)
    rival_count = max(1, min(5, int(form.get("rival_count") or 3)))
    limit_per_rival = max(50, min(300, int(form.get("limit_per_rival") or 180)))
    max_rival_rank = max(3, min(100, int(form.get("max_rival_rank") or 20)))
    min_volume = max(0, int(form.get("min_volume") or 30))
    max_kd_raw = form.get("max_kd")
    max_kd = int(max_kd_raw) if str(max_kd_raw or "").strip().isdigit() else None
    crawl_enabled = form.get("crawl_site", True) is not False

    raw_rivals = [x.strip() for x in (form.get("rivals") or "").split(",") if x.strip()]
    rivals = list(dict.fromkeys(clean_domain(x) for x in raw_rivals))
    if len(rivals) > 5 or site in rivals:
        raise ValueError("Enter up to 5 competing domains, excluding your own site.")

    manual_pages: list[str] = []
    for p in (form.get("pages") or "").splitlines()[:5000]:
        p = p.strip()
        if p.startswith("/") and not p.startswith("//"):
            p = "https://" + site + p
        if p.startswith(("https://", "http://")):
            try:
                if clean_domain(p) == site:
                    manual_pages.append(p.split("?")[0].split("#")[0])
            except ValueError:
                continue

    # Step 1: $0 Real Site Crawl (sitemap.xml + Shopify JSON + real <title>/<h1> tags)
    if crawl_enabled:
        crawl_info = crawl_site_inventory(site, manual_urls=manual_pages, fetcher=fetcher)
    else:
        crawl_info = {
            "pages": [{"url": u, "title": "", "h1": "", "description": "", "source": "manual"} for u in dict.fromkeys(manual_pages)],
            "total_urls": len(set(manual_pages)),
            "meta_fetched": 0,
            "sources": ["manual"] if manual_pages else [],
        }

    site_pages = list(crawl_info["pages"])
    existing_urls = {p["url"] for p in site_pages}

    client = DataForSEOClient(auth, budget_usd=budget_usd, transport=transport)
    discovered_peers: list[dict] = []
    warning = ""

    # Step 2: Discover peer rivals if none supplied
    if not rivals:
        comp_items = client.post_labs(
            "competitors_domain",
            {
                "target": site,
                "location_code": market,
                "language_code": lang,
                "exclude_top_domains": True,
                "item_types": ["organic"],
            },
            limit=25,
        )
        discovered_peers = _rank_competitors(comp_items, site, limit=10)
        rivals = [p["domain"] for p in discovered_peers[:rival_count]]

    # Step 3: Only call relevant_pages ($0.022) if free sitemap crawl found fewer than 5 pages!
    rows: list[dict] = []
    try:
        if not rivals:
            warning = "No automatic rivals found for this domain. Add 1–3 competitor domains manually under Options."
        else:
            if len(site_pages) < 5:
                rel_items = client.post_labs(
                    "relevant_pages",
                    {"target": site, "location_code": market, "language_code": lang, "item_types": ["organic"]},
                    limit=80,
                )
                for item in rel_items:
                    addr = item.get("page_address")
                    if addr and addr not in existing_urls:
                        existing_urls.add(addr)
                        site_pages.append({"url": addr, "title": "", "h1": "", "description": "", "source": "dataforseo"})
                if rel_items:
                    crawl_info["sources"].append(f"DataForSEO pages ({len(rel_items)})")

            # Step 4: Pull filtered domain_intersection gaps per rival
            for host in rivals:
                conds = [["first_domain_serp_element.rank_group", "<=", max_rival_rank]]
                if min_volume > 0:
                    conds.append(["keyword_data.keyword_info.search_volume", ">=", min_volume])
                if max_kd is not None and 0 < max_kd < 100:
                    conds.append(["keyword_data.keyword_properties.keyword_difficulty", "<=", max_kd])
                if focus:
                    conds.append(["keyword_data.keyword", "like", f"%{focus}%"])

                task = {
                    "target1": host,
                    "target2": site,
                    "location_code": market,
                    "language_code": lang,
                    "intersections": False,
                    "item_types": ["organic"],
                    "order_by": ["keyword_data.keyword_info.search_volume,desc"],
                }
                filt = build_filters(conds)
                if filt:
                    task["filters"] = filt

                items = client.post_labs("domain_intersection", task, limit=limit_per_rival)
                for item in items:
                    kd_obj = item.get("keyword_data") or {}
                    info = kd_obj.get("keyword_info") or {}
                    props = kd_obj.get("keyword_properties") or {}
                    intent_obj = kd_obj.get("search_intent_info") or {}
                    bl_obj = kd_obj.get("avg_backlinks_info") or {}
                    hit = item.get("first_domain_serp_element") or {}
                    kw = kd_obj.get("keyword")
                    if not kw:
                        continue
                    rows.append({
                        "q": kw,
                        "volume": info.get("search_volume"),
                        "cpc": info.get("cpc"),
                        "competition": info.get("competition_level"),
                        "monthly": info.get("monthly_searches"),
                        "kd": props.get("keyword_difficulty"),
                        "intent": intent_obj.get("main_intent"),
                        "ref_domains": bl_obj.get("referring_domains"),
                        "host": host,
                        "rank": hit.get("rank_group"),
                        "url": hit.get("url"),
                        "title": hit.get("title"),
                        "etv": hit.get("etv"),
                    })
    except ValueError as exc:
        warning = f"Partial scan: {exc}"

    groups, noise = cluster_and_match(
        rows=rows,
        site=site,
        market_name=market_info["name"],
        site_pages=site_pages,
        rivals=rivals,
        fetcher=fetcher,
        enrich_live_meta=crawl_enabled,
    )

    # Summary stats
    action_counts = {
        "Title Fix": sum(1 for g in groups if g["action"] == "Title Fix"),
        "Money Page": sum(1 for g in groups if g["action"] == "Money Page"),
        "Optimize": sum(1 for g in groups if g["action"] == "Optimize"),
        "Guide": sum(1 for g in groups if g["action"] == "Guide"),
        "Brand Noise": len(noise),
    }
    easy_wins = sum(1 for g in groups if g["kd"] is not None and g["kd"] <= 30)
    total_primary_vol = sum(g["primary_volume"] or 0 for g in groups)

    return {
        "site": site,
        "market": market,
        "country": market_info["name"],
        "rivals": rivals,
        "discovered_peers": discovered_peers,
        "crawl": {
            "total_urls": len(site_pages),
            "meta_fetched": sum(1 for p in site_pages if p.get("title")),
            "sources": crawl_info["sources"],
        },
        "pages": len(site_pages),
        "groups": groups,
        "noise": noise,
        "summary": {
            "opportunities": len(groups),
            "unique_keywords": sum(len(g["terms"]) for g in groups),
            "easy_wins": easy_wins,
            "total_primary_volume": total_primary_vol,
            "action_counts": action_counts,
        },
        "cost": round(client.cost, 6),
        "calls": client.calls,
        "ledger": client.ledger,
        "warning": warning,
        "focus": focus,
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def analyze_live_serp(form: dict, transport=default_transport) -> dict:
    """On-demand Live SERP Weakness X-Ray ($0.002/keyword) — finds weak spots Ahrefs KD misses."""
    keyword = " ".join((form.get("keyword") or "").strip().split())
    if not keyword or len(keyword) > 120:
        raise ValueError("Provide a keyword to X-Ray.")
    market = int(form.get("market", 2840))
    if market not in MARKETS:
        raise ValueError("Select a supported Google market.")
    auth = encode_auth(form.get("login", ""), form.get("password", ""))
    lang = MARKETS[market]["lang"]

    client = DataForSEOClient(auth, budget_usd=0.05, transport=transport)
    result = client.post_serp_organic(keyword, location_code=market, language_code=lang, depth=10)
    items = result.get("items") or []

    kw_tokens = tokenize(keyword)
    organic: list[dict] = []
    paa: list[str] = []
    features: list[str] = []

    feature_labels = {
        "ai_overview": "AI Overview",
        "featured_snippet": "Featured Snippet",
        "local_pack": "Local Pack",
        "shopping": "Shopping Ads",
        "paid": "Google Ads",
        "video": "Video Pack",
        "images": "Image Pack",
        "people_also_ask": "People Also Ask",
    }

    for item in items:
        itype = item.get("type") or ""
        if itype in feature_labels and feature_labels[itype] not in features:
            features.append(feature_labels[itype])
        if itype == "people_also_ask":
            for q_item in item.get("items") or []:
                qt = (q_item.get("title") or "").strip()
                if qt and qt not in paa:
                    paa.append(qt)
        elif itype == "organic" and len(organic) < 10:
            dom = (item.get("domain") or "").lower().removeprefix("www.")
            title = (item.get("title") or "").strip()
            desc = (item.get("description") or "").strip()
            url = item.get("url") or ""
            title_toks = tokenize(title)

            is_forum = dom in FORUM_AND_UGC_DOMAINS or any(dom.endswith("." + f) for f in FORUM_AND_UGC_DOMAINS)
            title_cov = (len(kw_tokens & title_toks) / max(1, len(kw_tokens))) if kw_tokens else 1.0
            weak_title = title_cov < 0.65
            stale_match = STALE_YEAR_RE.search(title + " " + desc)
            is_stale = bool(stale_match)
            is_homepage = urlsplit(url).path.strip("/") == ""

            flags = []
            if is_forum:
                flags.append("Forum / UGC")
            if weak_title:
                flags.append("Weak Title")
            if is_stale:
                flags.append(f"Dated ({stale_match.group(1)})")
            if is_homepage:
                flags.append("Homepage")

            organic.append({
                "rank": item.get("rank_group") or len(organic) + 1,
                "domain": dom,
                "url": url,
                "title": title,
                "description": desc[:200],
                "flags": flags,
                "is_forum": is_forum,
                "weak_title": weak_title,
                "is_stale": is_stale,
            })

    forum_count = sum(1 for r in organic if r["is_forum"])
    weak_title_count = sum(1 for r in organic if r["weak_title"])
    stale_count = sum(1 for r in organic if r["is_stale"])

    # Beatable score (0-100): higher = easier to crack Page 1
    beatable = 35
    beatable += min(35, forum_count * 16)
    beatable += min(25, weak_title_count * 5)
    beatable += min(15, stale_count * 7)
    if "AI Overview" in features:
        beatable -= 5
    beatable = max(5, min(98, beatable))

    if beatable >= 72:
        verdict = "Easy Pickings"
    elif beatable >= 55:
        verdict = "Winnable"
    elif beatable >= 40:
        verdict = "Competitive"
    else:
        verdict = "Tough SERP"

    signals: list[str] = []
    if forum_count:
        signals.append(f"{forum_count} forum/UGC result{'s' if forum_count > 1 else ''} in Top 10 (Reddit/Quora/social)")
    if weak_title_count:
        signals.append(f"{weak_title_count}/{len(organic) or 10} top results don't target the exact keyword in <title>")
    if stale_count:
        signals.append(f"{stale_count} dated result{'s' if stale_count > 1 else ''} (2024 or older) in Top 10")
    if not signals:
        signals.append("Top 10 titles are tightly optimized — differentiate with deeper catalog/proof or stronger links.")

    return {
        "keyword": keyword,
        "beatable_score": beatable,
        "verdict": verdict,
        "forum_count": forum_count,
        "weak_title_count": weak_title_count,
        "stale_count": stale_count,
        "signals": signals,
        "features": features,
        "paa": paa[:8],
        "organic": organic,
        "cost": round(client.cost, 6),
    }
