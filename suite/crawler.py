"""Free ($0.00) local website crawler for real site awareness.

Discovers sitemap URLs via robots.txt + common sitemap paths, detects Shopify
collections/products JSON if available, and fetches real <title> and <h1> tags
in parallel so keyword gap matching sees what your site ACTUALLY has.
"""
from __future__ import annotations

import gzip
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

USER_AGENT = "Mozilla/5.0 (compatible; ISS-Open-SEO-Suite/2.0; +https://github.com/IncomeStreamSurfer/seo-keyword-gap-finder)"
MAX_SITEMAPS = 20
MAX_URLS = 2500
MAX_META_FETCH = 45

ASSET_EXT_RE = re.compile(
    r"\.(?:jpg|jpeg|png|gif|webp|svg|ico|pdf|zip|xml|css|js|mp4|mp3|woff2?|ttf|eot|json|md|txt)$",
    re.IGNORECASE,
)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
META_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']|'
    r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']',
    re.IGNORECASE | re.DOTALL,
)
TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str) -> str:
    text = TAG_STRIP_RE.sub(" ", raw or "")
    text = html.unescape(text)
    return " ".join(text.split()).strip()


def _same_site(url: str, site: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    except Exception:
        return False
    return host == site or host.endswith("." + site)


def _normalize_url(url: str) -> str:
    u = urlsplit(url.strip())
    path = u.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    return f"{u.scheme.lower()}://{u.netloc.lower()}{path}"


def fetch_bytes(url: str, timeout: int = 8, max_bytes: int = 600_000) -> bytes | None:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, identity"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            if resp.status >= 400:
                return None
            raw = resp.read(max_bytes)
            if (resp.headers.get("Content-Encoding") or "").lower() == "gzip" or url.lower().endswith(".gz"):
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return raw
    except Exception:
        return None


def parse_sitemap_xml(raw: bytes, site: str) -> tuple[list[str], list[str]]:
    """Return (child_sitemaps, page_urls) from a sitemap XML payload.

    Uses a pure regex parser that never requires pyexpat and correctly handles
    Shopify query-string sitemaps (e.g. sitemap_products_1.xml?from=...&to=...)
    while ignoring <image:loc> tags.
    """
    child_sitemaps: list[str] = []
    page_urls: list[str] = []
    text = raw.decode("utf-8", errors="ignore")
    is_index = bool(re.search(r"<(?:\w+:)?sitemapindex\b", text, re.IGNORECASE))

    # Match <loc> (and optional default namespace) but NOT <image:loc> or <video:loc>
    for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text, re.IGNORECASE):
        loc = html.unescape(loc.strip())
        if not loc.startswith(("http://", "https://")):
            continue
        path = urlsplit(loc).path.lower()
        if is_index or path.endswith((".xml", ".xml.gz")):
            if loc not in child_sitemaps:
                child_sitemaps.append(loc)
        elif _same_site(loc, site) and not ASSET_EXT_RE.search(path):
            page_urls.append(_normalize_url(loc))
    return child_sitemaps, page_urls


def extract_page_meta(raw: bytes, url: str) -> dict:
    """Extract <title>, first <h1>, and meta description from raw HTML."""
    text = raw.decode("utf-8", errors="ignore")
    title_m = TITLE_RE.search(text)
    h1_m = H1_RE.search(text)
    desc_m = META_DESC_RE.search(text)
    desc = ""
    if desc_m:
        desc = _clean_text(desc_m.group(1) or desc_m.group(2) or "")
    return {
        "url": url,
        "title": _clean_text(title_m.group(1)) if title_m else "",
        "h1": _clean_text(h1_m.group(1)) if h1_m else "",
        "description": desc[:260],
    }


def crawl_site_inventory(
    site: str,
    manual_urls: list[str] | None = None,
    fetcher=fetch_bytes,
    max_meta: int = MAX_META_FETCH,
) -> dict:
    """Discover a site's URLs for $0 via robots.txt, sitemaps, and Shopify JSON, plus fetch key titles/H1s."""
    base = f"https://{site}"
    urls: dict[str, dict] = {}
    sources: list[str] = []

    def add_url(u: str, title: str = "", h1: str = "", source: str = "sitemap") -> None:
        if len(urls) >= MAX_URLS:
            return
        if not u or not _same_site(u, site):
            return
        norm = _normalize_url(u)
        if ASSET_EXT_RE.search(urlsplit(norm).path):
            return
        existing = urls.get(norm)
        if not existing:
            urls[norm] = {"url": norm, "title": title, "h1": h1, "description": "", "source": source}
        else:
            if title and not existing["title"]:
                existing["title"] = title
            if h1 and not existing["h1"]:
                existing["h1"] = h1

    # Always include homepage
    add_url(base + "/", source="homepage")

    # Add user-pasted URLs first
    for p in manual_urls or []:
        add_url(p, source="manual")

    # 1. Check robots.txt for Sitemap directives
    candidate_sitemaps: list[str] = []
    robots_raw = fetcher(f"{base}/robots.txt", timeout=6, max_bytes=120_000)
    if robots_raw:
        for line in robots_raw.decode("utf-8", errors="ignore").splitlines():
            if line.lower().startswith("sitemap:"):
                sm = line.split(":", 1)[1].strip()
                if sm and sm not in candidate_sitemaps:
                    candidate_sitemaps.append(sm)

    for default_sm in (f"{base}/sitemap_index.xml", f"{base}/sitemap.xml"):
        if default_sm not in candidate_sitemaps:
            candidate_sitemaps.append(default_sm)

    # 2. Traverse sitemaps (prioritize root English/primary sitemaps & collections/pages/products first)
    def _sitemap_priority(sm_url: str) -> tuple:
        path = urlsplit(sm_url).path.lower()
        # Penalize foreign-language prefix sitemaps (/de/, /fr/, /es/, /it/, /ja/, /nl/)
        is_foreign = 1 if re.match(r"^/(?:de|fr|es|it|pt|nl|ja|zh|ko|sv|da|no|fi|pl|ru|ar)(?:/|-)", path) else 0
        is_en_locale = 1 if re.match(r"^/en-[a-z]{2}/", path) else 0
        is_agentic = 1 if "agentic" in path or "image" in path or "tag" in path else 0
        is_core = 0 if any(k in path for k in ("collection", "category", "page", "product", "post", "blog")) else 1
        return (is_foreign, is_agentic, is_en_locale, is_core, len(path), sm_url)

    seen_sitemaps: set[str] = set()
    queue = sorted(dict.fromkeys(candidate_sitemaps), key=_sitemap_priority)
    sitemap_hits = 0
    while queue and len(seen_sitemaps) < MAX_SITEMAPS and len(urls) < MAX_URLS:
        queue.sort(key=_sitemap_priority)
        sm_url = queue.pop(0)
        if sm_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sm_url)
        raw = fetcher(sm_url, timeout=8, max_bytes=1_500_000)
        if not raw:
            continue
        children, found = parse_sitemap_xml(raw, site)
        if children:
            for child in children:
                if child not in seen_sitemaps and child not in queue:
                    queue.append(child)
        if found:
            sitemap_hits += len(found)
            for u in found:
                add_url(u, source="sitemap")

    if sitemap_hits:
        sources.append(f"sitemap ({sitemap_hits})")

    # 3. Bonus: Shopify public JSON endpoints ($0 instant titles for collections & products!)
    shopify_collections = fetcher(f"{base}/collections.json?limit=250", timeout=6, max_bytes=500_000)
    if shopify_collections:
        try:
            payload = json.loads(shopify_collections.decode("utf-8", errors="ignore"))
            cols = payload.get("collections") or []
            for c in cols:
                handle = c.get("handle")
                title = _clean_text(c.get("title") or "")
                if handle:
                    add_url(f"{base}/collections/{handle}", title=title, h1=title, source="shopify")
            if cols:
                sources.append(f"shopify collections ({len(cols)})")
        except Exception:
            pass

    shopify_products = fetcher(f"{base}/products.json?limit=250", timeout=6, max_bytes=800_000)
    if shopify_products:
        try:
            payload = json.loads(shopify_products.decode("utf-8", errors="ignore"))
            prods = payload.get("products") or []
            for p in prods:
                handle = p.get("handle")
                title = _clean_text(p.get("title") or "")
                if handle:
                    add_url(f"{base}/products/{handle}", title=title, h1=title, source="shopify")
            if prods:
                sources.append(f"shopify products ({len(prods)})")
        except Exception:
            pass

    # 4. Fetch real <title> and <h1> for homepage + top priority commercial/collection pages
    # (Skip ones that already got titles from Shopify JSON)
    candidates = [
        item["url"]
        for item in urls.values()
        if not item["title"]
    ]
    # Prioritize shallow paths (homepage, collections, categories, services, pages) over deep blog archives
    candidates.sort(
        key=lambda u: (
            0 if urlsplit(u).path in ("", "/") else 1,
            0 if any(k in u.lower() for k in ("/collection", "/category", "/service", "/product", "/wedding", "/stay", "/shop")) else 1,
            urlsplit(u).path.count("/"),
            len(u),
        )
    )
    to_fetch = candidates[:max_meta]
    meta_fetched = 0

    if to_fetch:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(fetcher, u, 6, 180_000): u for u in to_fetch}
            for fut in as_completed(futures):
                u = futures[fut]
                raw = fut.result()
                if not raw:
                    continue
                meta = extract_page_meta(raw, u)
                if meta["title"] or meta["h1"]:
                    urls[u]["title"] = meta["title"]
                    urls[u]["h1"] = meta["h1"]
                    urls[u]["description"] = meta["description"]
                    meta_fetched += 1

    # Also grab internal links from homepage if sitemap returned almost nothing
    if len(urls) <= 3:
        home_raw = fetcher(base + "/", timeout=8, max_bytes=300_000)
        if home_raw:
            meta = extract_page_meta(home_raw, base + "/")
            if meta["title"] or meta["h1"]:
                urls[base + "/"]["title"] = meta["title"]
                urls[base + "/"]["h1"] = meta["h1"]
            hrefs = re.findall(r'href=["\']([^"\'#]+)["\']', home_raw.decode("utf-8", errors="ignore"), re.I)
            for href in hrefs[:200]:
                joined = urljoin(base + "/", href)
                add_url(joined, source="homepage-links")
            if len(urls) > 1:
                sources.append(f"homepage links ({len(urls) - 1})")

    return {
        "pages": list(urls.values()),
        "total_urls": len(urls),
        "meta_fetched": meta_fetched,
        "sources": sources or ["homepage"],
    }


def enrich_page_meta(pages_by_url: dict[str, dict], target_urls: list[str], fetcher=fetch_bytes) -> int:
    """Fetch <title> and <h1> on-demand for specific matched site URLs that weren't in the first batch."""
    needed = [u for u in dict.fromkeys(target_urls) if u in pages_by_url and not pages_by_url[u].get("title")]
    if not needed:
        return 0
    fetched = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetcher, u, 6, 180_000): u for u in needed[:25]}
        for fut in as_completed(futures):
            u = futures[fut]
            raw = fut.result()
            if not raw:
                continue
            meta = extract_page_meta(raw, u)
            if meta["title"] or meta["h1"]:
                pages_by_url[u]["title"] = meta["title"]
                pages_by_url[u]["h1"] = meta["h1"]
                pages_by_url[u]["description"] = meta["description"]
                fetched += 1
    return fetched
