# SEO Keyword Gap Finder

Find keywords your competitors rank for on Google, group related searches into page ideas, and see which existing URLs could cover them. This open-source Python app runs on your computer. It works with ecommerce stores, service businesses and content sites.

[Get DataForSEO API access](https://l.dataforseo.com/4kED6OF) · [API credentials](https://app.dataforseo.com/api-access) · [Pricing](https://dataforseo.com/pricing/dataforseo-labs)

The signup link is an affiliate link. I may earn a commission if you use it. The software is free under the MIT license. DataForSEO charges for API requests.

## Quick start

Install Python 3.10 or later. No pip packages or Node installation required. Download and extract the GitHub ZIP, or clone this repository.

```sh
git clone https://github.com/IncomeStreamSurfer/seo-keyword-gap-finder.git
cd seo-keyword-gap-finder
python3 app.py
```

On Windows use `py app.py`. On macOS you can also open `start.command` in the project folder. Use **http://127.0.0.1:8765** in your browser. Opening index.html directly won't start the API server. Press Ctrl+C in the terminal to stop it.

1. Paste your website URL and choose the Google market. The scan covers the domain, even if you paste a product URL.
2. Enter your DataForSEO API login and API password from API Access. To remember them, enable encrypted storage and choose a separate local passphrase.
3. For automatic discovery, leave competitors blank. For a new website with few rankings, enter one or two competing domains. Add a topic such as “running shoes” to limit the results to searches containing that phrase.
4. For better matching, paste existing page URLs from your CMS or sitemap, one per line. These additional URLs are compared locally.
5. Click **Find gaps**. Expand any topic to see the keywords, estimated monthly volume, CPC, ranking positions and competitor URLs. Filter by action or search term and export the visible groups to CSV.

## What counts as a missing page?

The app requests up to 15 organic competitors using [Competitors Domain](https://docs.dataforseo.com/v3/dataforseo_labs/google/competitors_domain/live/), skips common marketplaces and social platforms, and selects up to two rivals by shared rankings. It gets up to 80 URLs from [Relevant Pages](https://docs.dataforseo.com/v3/dataforseo_labs/google/relevant_pages/live/) and up to 150 organic keyword gaps per rival from [Domain Intersection](https://docs.dataforseo.com/v3/dataforseo_labs/google/domain_intersection/live/) with `intersections=false`.

A gap means DataForSEO found the rival in its results and did not find your domain for that query in the selected database. This is sampled data. A gap does not prove that a page is missing.

The app merges duplicate terms, groups word variants and related keywords sharing a rival URL, and prioritises topics seen across both rivals. It compares topic words with URL paths. **Improve** suggests a close match. **Review** flags an uncertain match or insufficient page data. **New page** and **Guide** are candidates to validate against your catalogue and search intent. Review competitor names and irrelevant queries before acting. A full crawl, AI model and Search Console access are unnecessary.

Google markets include the US, UK, Ireland, Australia, Canada, India, New Zealand and South Africa. All use English. Volumes are estimates and may overlap. Blank metrics mean the source did not return a value.

## Cost and privacy

At $0.012 per request plus $0.00012 per returned item, four requests and 395 rows cost up to **$0.0954 per automatic scan**. One manually selected rival and 80 pages cost up to $0.0516. Each click starts a new paid scan. Prices may change. The app checks estimated costs before sending requests. It cannot enforce a provider-side billing limit. Failed responses may leave charges unreported. Check your account before retrying.

The server binds only to 127.0.0.1. It sends credentials, domains, optional topic and market to DataForSEO over HTTPS. There is no analytics service. The browser remembers settings, pasted URLs and the latest report in local storage. Optional credential storage uses AES-GCM with a key derived from your local passphrase using PBKDF2-SHA256. Unlock after reopening. Anyone with access to your unlocked browser may see the report or credentials. Use **Clear local data** to remove this browser's saved data. Do not expose the server on a public network or commit your credentials.

## Tests

Run `python3 -m unittest -v` for offline tests with simulated API responses. The tests use no credits. The app has no demo data.
