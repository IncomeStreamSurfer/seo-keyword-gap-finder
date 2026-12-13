"""Shared DataForSEO v3 HTTP client, market definitions, filter builder, and spend guard.

Zero external dependencies (Python 3.10+ stdlib only).
"""
from __future__ import annotations

import base64
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_BASE = "https://api.dataforseo.com/v3"

MARKETS = {
    2840: {"name": "United States", "code": "US", "lang": "en"},
    2826: {"name": "United Kingdom", "code": "UK", "lang": "en"},
    2372: {"name": "Ireland", "code": "IE", "lang": "en"},
    2124: {"name": "Canada", "code": "CA", "lang": "en"},
    2036: {"name": "Australia", "code": "AU", "lang": "en"},
    2554: {"name": "New Zealand", "code": "NZ", "lang": "en"},
    2710: {"name": "South Africa", "code": "ZA", "lang": "en"},
    2356: {"name": "India", "code": "IN", "lang": "en"},
    2276: {"name": "Germany", "code": "DE", "lang": "de"},
    2250: {"name": "France", "code": "FR", "lang": "fr"},
    2724: {"name": "Spain", "code": "ES", "lang": "es"},
    2528: {"name": "Netherlands", "code": "NL", "lang": "nl"},
}

# Non-peer megasites, marketplaces, social networks, and publishers excluded from auto-rivals.
MEGA_DOMAINS = {
    "youtube", "wikipedia", "reddit", "pinterest", "facebook", "amazon", "ebay",
    "instagram", "tiktok", "linkedin", "quora", "yelp", "etsy", "google", "x",
    "twitter", "walmart", "target", "alibaba", "aliexpress", "temu", "shein",
    "tripadvisor", "trustpilot", "medium", "forbes", "nytimes", "bbc", "cnn",
    "theguardian", "wikihow", "dictionary", "merriam-webster", "britannica",
    "apple", "microsoft", "github", "shopify", "wordpress", "wix", "squarespace",
    "yellowpages", "bbb", "glassdoor", "indeed", "crunchbase", "g2", "capterra",
    "groupon", "craigslist", "gumtree", "donedeal", "adverts", "argos", "currys",
    "wayfair", "homedepot", "lowes", "bestbuy", "costco", "macys", "nordstrom",
    "asos", "zara", "hm", "ikea", "booking", "airbnb", "expedia", "hotels",
    "vimeo", "flickr", "tumblr", "fandom", "imdb", "goodreads", "spotify",
}

FORUM_AND_UGC_DOMAINS = {
    "reddit.com", "quora.com", "pinterest.com", "pinterest.ie", "pinterest.co.uk",
    "youtube.com", "tiktok.com", "facebook.com", "instagram.com", "x.com",
    "twitter.com", "medium.com", "substack.com", "linkedin.com", "tumblr.com",
    "boards.ie", "mumsnet.com", "tripadvisor.com", "tripadvisor.ie", "yelp.com",
    "stackexchange.com", "stackoverflow.com", "github.com", "wikia.com", "fandom.com",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def clean_domain(value: str) -> str:
    """Validate and normalize a public domain name (rejecting localhost, IPs, and credentials)."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Enter a website like example.com.")
    u = urlsplit(raw if "://" in raw else "https://" + raw)
    host = (u.hostname or "").encode("idna").decode().lower().removeprefix("www.").rstrip(".")
    if (
        u.scheme not in ("http", "https")
        or u.username is not None
        or u.password is not None
        or len(host) > 253
        or host in ("localhost",)
        or re.fullmatch(r"\d+(?:\.\d+){3}", host)
        or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
    ):
        raise ValueError("Enter a valid public website like example.com.")
    return host


def root_label(host: str) -> str:
    """Extract the primary registrable brand label from a domain (e.g. 'shop.claddaghring.ie' -> 'claddaghring')."""
    parts = host.lower().split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net", "gov", "ac", "edu"):
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else parts[0]


def is_mega_domain(host: str) -> bool:
    parts = set(host.lower().split("."))
    return bool(MEGA_DOMAINS.intersection(parts))


def encode_auth(login: str, password: str) -> str:
    login = (login or "").strip()
    password = password or ""
    if not login or not password or ":" in login:
        raise ValueError("Enter both your DataForSEO API login and API password.")
    return base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")


def build_filters(conditions: list[list]) -> list | None:
    """Combine DataForSEO filter triples with 'and' connectors."""
    valid = [c for c in conditions if c]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]
    combined: list = []
    for idx, cond in enumerate(valid):
        if idx > 0:
            combined.append("and")
        combined.append(cond)
    return combined


def _http_json(method: str, path: str, auth: str, payload=None, timeout: int = 45) -> dict:
    url = API_BASE + path
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": "Basic " + auth,
        "Content-Type": "application/json",
        "User-Agent": "ISS-Open-SEO-Suite/2.0",
    }
    req = Request(url, data=body, headers=headers, method=method)
    try:
        with build_opener(NoRedirect).open(req, timeout=timeout) as resp:
            return json.load(resp)
    except HTTPError as exc:
        detail = ""
        try:
            err_body = json.loads(exc.read().decode("utf-8", errors="ignore"))
            detail = err_body.get("status_message") or ""
        except Exception:
            pass
        if exc.code == 401:
            raise ValueError("DataForSEO rejected your API login or password (401). Check app.dataforseo.com/api-access.") from None
        if exc.code == 402:
            raise ValueError("Your DataForSEO balance is empty (402). Add credit or verify your free $5 credit.") from None
        raise ValueError(f"DataForSEO HTTP {exc.code}{(': ' + detail) if detail else ''}.") from None
    except URLError:
        raise ValueError("Could not reach api.dataforseo.com. Check your internet connection.") from None
    except Exception:
        raise ValueError("Unexpected response from DataForSEO. Check your API login and balance before retrying.") from None


def default_transport(path: str, payload, auth: str) -> dict:
    method = "GET" if payload is None else "POST"
    return _http_json(method, path, auth, payload=payload)


class DataForSEOClient:
    """Budget-capped DataForSEO API client with per-call cost ledger."""

    def __init__(self, auth: str, budget_usd: float = 0.25, transport=default_transport):
        self.auth = auth
        self.budget_usd = max(0.02, min(float(budget_usd), 2.50))
        self.transport = transport
        self.cost = 0.0
        self.reserved = 0.0
        self.calls = 0
        self.ledger: list[dict] = []

    def estimate_labs(self, limit: int) -> float:
        return round(0.012 + 0.00012 * limit, 6)

    def estimate_serp(self, depth: int = 10) -> float:
        # Standard live advanced organic SERP depth<=10 is $0.002; extra pages add $0.0015
        pages = max(1, (depth + 9) // 10)
        return round(0.002 + 0.0015 * (pages - 1), 6)

    def _guard(self, estimated: float, label: str) -> None:
        projected = max(self.reserved, self.cost) + estimated
        if projected > self.budget_usd + 1e-9:
            raise ValueError(
                f"Stopped at your ${self.budget_usd:.2f} safety cap before {label} "
                f"(already spent ${self.cost:.4f}). Raise the scan budget in Options to run deeper."
            )
        self.reserved += estimated

    def post_labs(self, endpoint: str, task: dict, limit: int) -> list[dict]:
        est = self.estimate_labs(limit)
        self._guard(est, endpoint)
        task_payload = dict(task, limit=limit)
        data = self.transport(f"/dataforseo_labs/google/{endpoint}/live", [task_payload], self.auth)
        return self._unwrap(data, endpoint, est)

    def post_serp_organic(self, keyword: str, location_code: int, language_code: str = "en", depth: int = 10) -> dict:
        est = self.estimate_serp(depth)
        self._guard(est, f"SERP X-Ray ({keyword})")
        task = {
            "keyword": keyword,
            "location_code": location_code,
            "language_code": language_code,
            "device": "desktop",
            "os": "macos",
            "depth": depth,
        }
        data = self.transport("/serp/google/organic/live/advanced", [task], self.auth)
        task_obj = (data.get("tasks") or [data])[0]
        call_cost = float(data.get("cost") or task_obj.get("cost") or 0.0)
        self.cost += call_cost
        self.calls += 1
        self.ledger.append({"endpoint": "serp/organic", "label": keyword, "cost": round(call_cost, 6)})
        status = task_obj.get("status_code")
        if status not in (20000, 40102):
            raise ValueError(f"DataForSEO error {status} on live SERP ({task_obj.get('status_message', '')}).")
        return (task_obj.get("result") or [{}])[0] or {}

    def _unwrap(self, data: dict, endpoint: str, est: float) -> list[dict]:
        task_obj = (data.get("tasks") or [data])[0]
        call_cost = float(data.get("cost") or task_obj.get("cost") or 0.0)
        self.cost += call_cost
        self.calls += 1
        self.ledger.append({"endpoint": endpoint, "cost": round(call_cost, 6), "estimated": est})
        status = task_obj.get("status_code")
        if status == 40102:
            return []
        if status != 20000:
            msg = task_obj.get("status_message") or "Check API access, credits and inputs."
            raise ValueError(f"DataForSEO {status} on {endpoint}: {msg}")
        result = task_obj.get("result") or []
        if not result or not isinstance(result[0], dict):
            return []
        return result[0].get("items") or []


def check_balance(login: str, password: str, transport=default_transport) -> dict:
    """Free ($0.00) DataForSEO balance and account verification check."""
    auth = encode_auth(login, password)
    data = transport("/appendix/user_data", None, auth)
    task = (data.get("tasks") or [data])[0]
    if task.get("status_code") != 20000:
        raise ValueError(task.get("status_message") or "Could not verify DataForSEO credentials.")
    res = (task.get("result") or [{}])[0] or {}
    money = res.get("money") or {}
    return {
        "ok": True,
        "login": res.get("login") or login.strip(),
        "balance": round(float(money.get("balance") or 0.0), 4),
        "total_spent": round(float(money.get("total") or 0.0), 4),
    }
