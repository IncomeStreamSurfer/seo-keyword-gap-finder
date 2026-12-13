"""ISS Open SEO Suite — local-first modular SEO workbench (Python 3.10+, zero pip packages).

Run:
    python3 app.py

Opens http://127.0.0.1:8765 automatically. Set PORT=8766 or NO_BROWSER=1 to customize.
"""
from __future__ import annotations

import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from suite import SUITE_VERSION
from suite.brief import build_action_brief
from suite.crawler import crawl_site_inventory
from suite.dataforseo import MARKETS, check_balance, clean_domain
from suite.llm import generate_ai_brief
from suite.tools import SUITE_TOOLS
from suite.tools.gap_finder import (
    analyze_live_serp,
    cluster_and_match,
    discover_rivals,
    run_gap_scan,
)

ROOT = Path(__file__).resolve().parent
SCAN_LOCK = threading.Lock()


def load_dotenv(path: Path) -> dict[str, str]:
    """Load optional local gitignored .env credentials (DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD)."""
    vals: dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                vals[k] = v
    return vals


def resolve_creds(body: dict) -> tuple[str, str]:
    """Use browser-supplied credentials if present, else fall back to local .env / env vars."""
    login = (body.get("login") or "").strip()
    password = body.get("password") or ""
    if login and password:
        return login, password
    env = load_dotenv(ROOT / ".env")
    env_login = (os.environ.get("DATAFORSEO_LOGIN") or env.get("DATAFORSEO_LOGIN") or "").strip()
    env_pass = os.environ.get("DATAFORSEO_PASSWORD") or env.get("DATAFORSEO_PASSWORD") or ""
    return env_login, env_pass


def server_env_login() -> str:
    env = load_dotenv(ROOT / ".env")
    login = (os.environ.get("DATAFORSEO_LOGIN") or env.get("DATAFORSEO_LOGIN") or "").strip()
    pw = os.environ.get("DATAFORSEO_PASSWORD") or env.get("DATAFORSEO_PASSWORD") or ""
    return login if (login and pw) else ""

# Backward-compatible aliases for scripts/tests importing from app
domain = clean_domain
scan = run_gap_scan


def cluster(rows, pages):
    """Backward-compatible wrapper returning opportunity groups."""
    site_pages = [{"url": p, "title": "", "h1": "", "description": ""} for p in pages]
    groups, _ = cluster_and_match(
        rows=rows,
        site="example.com",
        market_name="United States",
        site_pages=site_pages,
        rivals=[],
        enrich_live_meta=False,
    )
    return groups


def make_handler():
    class SuiteHandler(BaseHTTPRequestHandler):
        def _expected_host(self) -> str:
            return f"127.0.0.1:{self.server.server_port}"

        def _send_bytes(self, body: bytes, mime: str = "application/json", status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, payload: dict, status: int = 200) -> None:
            self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json", status=status)

        def _host_ok(self) -> bool:
            return self.headers.get("Host") == self._expected_host()

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            return origin == f"http://{self._expected_host()}"

        def _read_json(self, max_bytes: int = 2_000_000) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= max_bytes:
                raise ValueError("Request payload is empty or exceeds size limit.")
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self) -> None:
            if not self._host_ok():
                return self.send_error(404)
            path = self.path.split("?", 1)[0]
            if path == "/api/suite":
                env_login = server_env_login()
                return self._send_json({
                    "version": SUITE_VERSION,
                    "tools": SUITE_TOOLS,
                    "env_connected": bool(env_login),
                    "env_login": env_login,
                    "markets": [
                        {"id": mid, "name": info["name"], "code": info["code"], "lang": info["lang"]}
                        for mid, info in MARKETS.items()
                    ],
                })
            static_files = {
                "/": ("index.html", "text/html"),
                "/app.js": ("app.js", "text/javascript"),
                "/style.css": ("style.css", "text/css"),
            }
            if path in static_files:
                fname, mime = static_files[path]
                return self._send_bytes((ROOT / fname).read_bytes(), mime)
            return self.send_error(404)

        def do_POST(self) -> None:
            if (
                not self._host_ok()
                or not self._origin_ok()
                or not (self.headers.get("Content-Type") or "").startswith("application/json")
            ):
                return self.send_error(403)

            path = self.path.split("?", 1)[0]
            try:
                body = self._read_json()

                if path == "/api/balance":
                    login, password = resolve_creds(body)
                    res = check_balance(login, password)
                    return self._send_json(res)

                if path == "/api/tools/gap-finder/crawl-preview":
                    site = clean_domain(body.get("site", ""))
                    crawl = crawl_site_inventory(site, max_meta=20)
                    return self._send_json({
                        "site": site,
                        "total_urls": crawl["total_urls"],
                        "meta_fetched": crawl["meta_fetched"],
                        "sources": crawl["sources"],
                        "sample": crawl["pages"][:12],
                    })

                if path == "/api/tools/gap-finder/rivals":
                    login, password = resolve_creds(body)
                    res = discover_rivals(dict(body, login=login, password=password))
                    return self._send_json(res)

                if path in ("/api/tools/gap-finder/scan", "/scan"):
                    if not SCAN_LOCK.acquire(False):
                        return self._send_json({"error": "Another scan is already running. Wait a moment."}, status=409)
                    try:
                        login, password = resolve_creds(body)
                        res = run_gap_scan(dict(body, login=login, password=password))
                    finally:
                        SCAN_LOCK.release()
                    return self._send_json(res)

                if path == "/api/tools/gap-finder/xray":
                    login, password = resolve_creds(body)
                    xray = analyze_live_serp(dict(body, login=login, password=password))
                    # If caller sent the group + site context, regenerate an upgraded brief including PAA & SERP signals
                    updated_brief = None
                    if isinstance(body.get("group"), dict) and body.get("site"):
                        grp = dict(body["group"])
                        grp["xray"] = xray
                        market_id = int(body.get("market", 2840))
                        market_name = MARKETS.get(market_id, {}).get("name", "United States")
                        updated_brief = build_action_brief(clean_domain(body["site"]), market_name, grp)
                    return self._send_json({"xray": xray, "brief": updated_brief})

                if path == "/api/tools/gap-finder/ai-brief":
                    site = clean_domain(body.get("site", ""))
                    grp = body.get("group") or {}
                    market_id = int(body.get("market", 2840))
                    market_name = MARKETS.get(market_id, {}).get("name", "United States")
                    base_brief = build_action_brief(site, market_name, grp)
                    ai = generate_ai_brief(
                        provider=body.get("provider", "openai"),
                        api_key=body.get("api_key", ""),
                        model=body.get("model", ""),
                        site=site,
                        group=grp,
                        base_brief=base_brief,
                    )
                    return self._send_json(ai)

                return self.send_error(404)
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, status=400)
            except Exception:
                return self._send_json(
                    {"error": "Unexpected server error. Check DataForSEO task history before retrying."},
                    status=500,
                )

        def log_message(self, *args) -> None:
            pass

    return SuiteHandler


def create_server(port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler())


def main() -> None:
    port = int(os.environ.get("PORT", "8765"))
    server = create_server(port)
    url = f"http://127.0.0.1:{port}"
    print(f"ISS Open SEO Suite v{SUITE_VERSION} running at {url}  (Ctrl+C to stop)", flush=True)
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(0.4, webbrowser.open, args=[url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
