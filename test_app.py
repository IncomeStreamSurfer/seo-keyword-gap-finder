"""Comprehensive offline test suite for ISS Open SEO Suite v2.0.

Zero DataForSEO credits or network access required.
Run: python3 -m unittest -v
"""
from __future__ import annotations

import json
import threading
import unittest
from urllib.request import Request, urlopen

from app import create_server, domain
from suite.crawler import crawl_site_inventory
from suite.dataforseo import check_balance
from suite.tools.gap_finder import analyze_live_serp, discover_rivals, run_gap_scan

MONTHLY_RISING = [
    {"year": 2026, "month": m, "search_volume": 400 + m * 60}
    for m in range(1, 13)
]


def fake_site_fetcher(url: str, timeout: int = 8, max_bytes: int = 600_000):
    if url == "https://claddagh.test/robots.txt":
        return b"User-agent: *\nSitemap: https://claddagh.test/sitemap.xml\n"
    if url == "https://claddagh.test/sitemap.xml":
        return (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b"<urlset>"
            b"<url><loc>https://claddagh.test/</loc></url>"
            b"<url><loc>https://claddagh.test/collections/claddagh-rings</loc></url>"
            b"<url><loc>https://claddagh.test/collections/mens-claddagh-rings</loc></url>"
            b"<url><loc>https://claddagh.test/collections/silver-claddagh-rings</loc></url>"
            b"<url><loc>https://claddagh.test/collections/gold-claddagh-rings</loc></url>"
            b"<url><loc>https://claddagh.test/guides/how-to-wear-a-claddagh-ring</loc></url>"
            b"</urlset>"
        )
    html_pages = {
        "https://claddagh.test/": b"<html><head><title>Claddagh Rings | Handcrafted in Galway</title></head><body><h1>Claddagh Rings</h1></body></html>",
        "https://claddagh.test/collections/claddagh-rings": b"<html><head><title>Claddagh Rings Collection</title></head><body><h1>Claddagh Rings</h1></body></html>",
        "https://claddagh.test/collections/mens-claddagh-rings": b"<html><head><title>Mens Claddagh Rings</title></head><body><h1>Mens Claddagh Rings</h1></body></html>",
        "https://claddagh.test/collections/silver-claddagh-rings": b"<html><head><title>Silver Claddagh Rings</title></head><body><h1>Silver Claddagh Rings</h1></body></html>",
        "https://claddagh.test/collections/gold-claddagh-rings": b"<html><head><title>Gold Claddagh Rings</title></head><body><h1>Gold Claddagh Rings</h1></body></html>",
        "https://claddagh.test/guides/how-to-wear-a-claddagh-ring": b"<html><head><title>How to Wear a Claddagh Ring</title></head><body><h1>How to Wear a Claddagh Ring</h1></body></html>",
    }
    return html_pages.get(url)


class TestSuiteEngine(unittest.TestCase):
    def setUp(self):
        self.calls: list[tuple[str, object]] = []

    def transport(self, path: str, payload, auth: str) -> dict:
        self.calls.append((path, payload))
        if path == "/appendix/user_data":
            return {"tasks": [{"status_code": 20000, "result": [{"login": "test@example.org", "money": {"balance": 4.87, "total": 5.0}}]}]}

        task = payload[0]
        if "competitors_domain" in path:
            items = [
                {"domain": "reddit.com", "intersections": 900, "full_domain_metrics": {"organic": {"count": 5000000}}},
                {"domain": "claddagh.test", "intersections": 500},
                {"domain": "glencara.test", "intersections": 320, "avg_position": 8.4, "full_domain_metrics": {"organic": {"count": 4200, "etv": 15000}}},
                {"domain": "shanore.test", "intersections": 260, "avg_position": 11.2, "full_domain_metrics": {"organic": {"count": 2100, "etv": 8200}}},
                {"domain": "megastore.test", "intersections": 340, "avg_position": 14.0, "full_domain_metrics": {"organic": {"count": 200000, "etv": 900000}}},
            ]
            return {"cost": 0.015, "tasks": [{"status_code": 20000, "result": [{"items": items}]}]}

        if "domain_intersection" in path:
            rival = task["target1"]
            items = [
                # 1. Existing page matches 'claddagh rings', but missing 'irish' in <title> -> Title Fix!
                {
                    "keyword_data": {
                        "keyword": "irish claddagh ring",
                        "keyword_info": {"search_volume": 14800, "cpc": 1.45, "competition_level": "HIGH", "monthly_searches": MONTHLY_RISING},
                        "keyword_properties": {"keyword_difficulty": 28},
                        "search_intent_info": {"main_intent": "commercial"},
                        "avg_backlinks_info": {"referring_domains": 18},
                    },
                    "first_domain_serp_element": {
                        "rank_group": 3,
                        "url": f"https://{rival}/irish-claddagh-ring",
                        "title": "Authentic Irish Claddagh Rings | Made in Ireland",
                        "etv": 1820.5,
                    },
                },
                # Synonym sharing the same rival URL (must NOT double-count Primary Volume)
                {
                    "keyword_data": {
                        "keyword": "claddagh irish ring",
                        "keyword_info": {"search_volume": 9900, "cpc": 1.20, "monthly_searches": MONTHLY_RISING},
                        "keyword_properties": {"keyword_difficulty": 29},
                        "search_intent_info": {"main_intent": "commercial"},
                    },
                    "first_domain_serp_element": {
                        "rank_group": 4,
                        "url": f"https://{rival}/irish-claddagh-ring",
                        "title": "Authentic Irish Claddagh Rings | Made in Ireland",
                        "etv": 900.0,
                    },
                },
                # 2. Brand new commercial money page gap (white gold engagement ring)
                {
                    "keyword_data": {
                        "keyword": "white gold claddagh engagement ring",
                        "keyword_info": {"search_volume": 1900, "cpc": 2.40, "monthly_searches": MONTHLY_RISING},
                        "keyword_properties": {"keyword_difficulty": 19},
                        "search_intent_info": {"main_intent": "transactional"},
                    },
                    "first_domain_serp_element": {
                        "rank_group": 2,
                        "url": f"https://{rival}/white-gold-claddagh-engagement-rings",
                        "title": "White Gold Claddagh Engagement Rings",
                        "etv": 410.0,
                    },
                },
                # 3. Informational guide gap
                {
                    "keyword_data": {
                        "keyword": "claddagh ring meaning heart hands crown",
                        "keyword_info": {"search_volume": 3600, "cpc": 0.25, "monthly_searches": MONTHLY_RISING},
                        "keyword_properties": {"keyword_difficulty": 22},
                        "search_intent_info": {"main_intent": "informational"},
                    },
                    "first_domain_serp_element": {
                        "rank_group": 5,
                        "url": f"https://{rival}/blog/claddagh-ring-meaning",
                        "title": "Claddagh Ring Meaning: Heart, Hands & Crown",
                        "etv": 210.0,
                    },
                },
                # 4. Competitor brand noise -> must be quarantined in noise[]!
                {
                    "keyword_data": {
                        "keyword": "glencara claddagh ring review",
                        "keyword_info": {"search_volume": 2400, "cpc": 0.40},
                        "keyword_properties": {"keyword_difficulty": 12},
                        "search_intent_info": {"main_intent": "navigational"},
                    },
                    "first_domain_serp_element": {
                        "rank_group": 1,
                        "url": f"https://{rival}/reviews",
                        "title": "Glencara Reviews",
                        "etv": 600.0,
                    },
                },
            ]
            return {"cost": 0.03, "tasks": [{"status_code": 20000, "result": [{"items": items}]}]}

        if "serp/google/organic" in path:
            return {
                "cost": 0.002,
                "tasks": [{
                    "status_code": 20000,
                    "result": [{
                        "items": [
                            {"type": "ai_overview"},
                            {"type": "people_also_ask", "items": [{"title": "Can a Claddagh ring be an engagement ring?"}, {"title": "Which hand do you wear a Claddagh engagement ring on?"}]},
                            {"type": "organic", "rank_group": 1, "domain": "www.reddit.com", "url": "https://www.reddit.com/r/EngagementRings/claddagh", "title": "Anyone have a white gold Claddagh? (2022)", "description": "Posted in 2022"},
                            {"type": "organic", "rank_group": 2, "domain": "rival.test", "url": "https://rival.test/rings", "title": "Irish Rings Collection", "description": "Handmade rings"},
                            {"type": "organic", "rank_group": 3, "domain": "quora.com", "url": "https://quora.com/claddagh-gold", "title": "Is white gold good for Irish rings?", "description": "Answered 2023"},
                        ]
                    }],
                }],
            }

        raise AssertionError(f"Unexpected endpoint {path}")

    def test_balance_check(self):
        res = check_balance("test@example.org", "secret", transport=self.transport)
        self.assertTrue(res["ok"])
        self.assertEqual(res["balance"], 4.87)

    def test_free_crawler(self):
        crawl = crawl_site_inventory("claddagh.test", fetcher=fake_site_fetcher)
        self.assertEqual(crawl["total_urls"], 6)
        self.assertEqual(crawl["meta_fetched"], 6)
        col = next(p for p in crawl["pages"] if p["url"].endswith("/collections/claddagh-rings"))
        self.assertEqual(col["title"], "Claddagh Rings Collection")

    def test_discover_rivals_penalizes_megastore(self):
        res = discover_rivals(
            {"site": "claddagh.test", "market": 2840, "login": "u@t.com", "password": "pw"},
            transport=self.transport,
        )
        domains = [p["domain"] for p in res["peers"]]
        self.assertNotIn("reddit.com", domains)
        self.assertNotIn("claddagh.test", domains)
        # Tight peers rank ahead of 200k-keyword megastore
        self.assertEqual(domains[0], "glencara.test")
        self.assertEqual(domains[1], "shanore.test")

    def test_full_gap_scan_title_fix_noise_and_briefs(self):
        res = run_gap_scan(
            {
                "site": "https://www.claddagh.test/shop",
                "market": 2840,
                "rival_count": 2,
                "login": "u@t.com",
                "password": "secret-pass",
            },
            transport=self.transport,
            fetcher=fake_site_fetcher,
        )
        # Never leaks password
        self.assertNotIn("secret-pass", json.dumps(res))
        # Skipped paid relevant_pages because free sitemap crawl found 6 URLs!
        called_paths = [c[0] for c in self.calls]
        self.assertFalse(any("relevant_pages" in p for p in called_paths))
        self.assertEqual(res["rivals"], ["glencara.test", "shanore.test"])

        # Brand noise quarantined cleanly
        self.assertEqual(len(res["noise"]), 1)
        self.assertIn("glencara", res["noise"][0]["topic"])
        self.assertFalse(any("glencara" in g["topic"] for g in res["groups"]))

        # Verify Title Fix detection + deduplicated primary volume
        irish_grp = next(g for g in res["groups"] if g["topic"] == "irish claddagh ring")
        self.assertEqual(irish_grp["action"], "Title Fix")
        self.assertIn("irish", irish_grp["missing_title_words"])
        self.assertEqual(irish_grp["primary_volume"], 14800)  # NOT inflated 24700!
        self.assertEqual(irish_grp["cluster_volume"], 24700)
        self.assertEqual(irish_grp["kd"], 28)
        self.assertEqual(irish_grp["trend"]["label"], "Rising")
        self.assertTrue(len(irish_grp["internal_links"]) >= 2)
        self.assertIn("MISSING HIGH-VALUE WORDS", irish_grp["brief"]["agent_prompt"].upper())

        # Verify Money Page & Guide actions
        wg_grp = next(g for g in res["groups"] if "white gold" in g["topic"])
        self.assertEqual(wg_grp["action"], "Money Page")
        self.assertEqual(wg_grp["intent"], "transactional")

        guide_grp = next(g for g in res["groups"] if "meaning" in g["topic"])
        self.assertEqual(guide_grp["action"], "Guide")

    def test_live_serp_xray(self):
        x = analyze_live_serp(
            {"keyword": "white gold claddagh engagement ring", "market": 2840, "login": "u@t.com", "password": "pw"},
            transport=self.transport,
        )
        self.assertEqual(x["forum_count"], 2)
        self.assertGreaterEqual(x["beatable_score"], 72)
        self.assertEqual(x["verdict"], "Easy Pickings")
        self.assertIn("AI Overview", x["features"])
        self.assertEqual(len(x["paa"]), 2)

    def test_validation_and_budget_guard(self):
        for bad in ("localhost", "127.0.0.1", "file:///etc/passwd", "https://user:pass@site.com"):
            with self.assertRaises(ValueError):
                domain(bad)

        def pricey(path, payload, auth):
            out = self.transport(path, payload, auth)
            out["cost"] = 0.14
            return out

        res = run_gap_scan(
            {"site": "claddagh.test", "market": 2840, "budget": 0.15, "login": "u@t.com", "password": "pw"},
            transport=pricey,
            fetcher=fake_site_fetcher,
        )
        self.assertIn("safety cap", res["warning"])

    def test_http_server_routes(self):
        server = create_server(0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/suite", timeout=5) as resp:
                data = json.load(resp)
            self.assertEqual(data["version"], "2.0.0")
            self.assertGreaterEqual(len(data["tools"]), 6)
            self.assertEqual(data["tools"][0]["id"], "gap-finder")

            with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                html = resp.read().decode("utf-8")
            self.assertIn("ISS SEO Suite", html)

            # POST without matching Origin must be blocked (403)
            req = Request(
                f"http://127.0.0.1:{port}/api/balance",
                data=b'{"login":"a","password":"b"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(Exception) as ctx:
                urlopen(req, timeout=5)
            self.assertIn("403", str(ctx.exception))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
