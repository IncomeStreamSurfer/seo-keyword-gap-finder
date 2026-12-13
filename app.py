"""Loopback-only SEO Keyword Gap Finder. Python 3.10+, no packages."""
import base64
import json
import re
import threading
import webbrowser
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote
from urllib.request import build_opener, Request, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parent
HOST = '127.0.0.1:8765'
MARKETS = {2840, 2826, 2372, 2124, 2036, 2356, 2554, 2710}
SKIP = {'youtube','wikipedia','reddit','pinterest','facebook','amazon','ebay',
        'instagram','tiktok','linkedin','quora','yelp','etsy','google','x'}
BUSY = threading.Lock()


def domain(value):
    raw = value.strip()
    u = urlsplit(raw if '://' in raw else 'https://' + raw)
    host = (u.hostname or '').encode('idna').decode().removeprefix('www.').rstrip('.')
    if (u.scheme not in ('http','https') or u.username is not None or len(host)>253
        or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', host)):
        raise ValueError('Enter a website like example.com.')
    return host


def tokens(text):
    words = re.findall(r'[^\W_]+', unquote(text).lower().replace("'",'' ).replace('’',''))
    return {w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith('ss') else w
            for w in words if w not in {'a','the','in','on','to','and','for','of','from','with','buy','online','best','www','html'}}


def path_words(url):
    return tokens(urlsplit(url).path) - {'collection','category','product','blog','store','shop','page','en'}


def cluster(rows, pages):
    """Combine duplicate keywords, then group close terms sharing a ranking URL."""
    unique = {}
    for row in rows:
        key = ' '.join(row['q'].lower().split())
        if not key or not tokens(key):
            continue
        x = unique.setdefault(key, dict(q=key, volume=None, cpc=None, hits=[]))
        for field in ('volume','cpc'):
            if row.get(field) is not None:
                x[field] = max(x[field] or 0, row[field])
        x['hits'].append({k: row[k] for k in ('host','rank','url')})
    groups = []
    for x in sorted(unique.values(), key=lambda r: -(r['volume'] or 0)):
        words = tokens(x['q'])
        urls = {h['url'] for h in x['hits'] if h['url'] and urlsplit(h['url']).path.strip('/')}
        for g in groups:
            if words == g['words'] or (urls & g['urls'] and len(words & g['words'])/len(words | g['words']) >= .6):
                g['terms'].append(x)
                break
        else:
            groups.append(dict(words=words, urls=urls, terms=[x]))
    index = [(p, path_words(p)) for p in set(pages) if path_words(p)]
    for g in groups:
        words = g.pop('words')
        g.pop('urls')
        terms = g['terms']
        g['topic'] = terms[0]['q']
        g['volume'] = sum(t['volume'] or 0 for t in terms) if any(t['volume'] is not None for t in terms) else None
        g['sites'] = len({h['host'] for t in terms for h in t['hits']})
        score, page = max(((2*len(words & w)/(len(words)+len(w)), p) for p,w in index), default=(0,None))
        g['page'] = page if score >= .45 else None
        g['action'] = ('Improve' if score >= .78 else 'Review' if score >= .55 or not index
                       else 'Guide' if re.match(r'^(how|why|what|when|can|does|is|are)\b',g['topic'])
                       else 'New page')
        g['slug'] = '-'.join(re.findall(r'[^\W_]+',g['topic']))
    return sorted(groups, key=lambda g: (-g['sites'], -(g['volume'] or 0)))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(endpoint, task, auth):
    url = 'https://api.dataforseo.com/v3/dataforseo_labs/google/' + endpoint + '/live'
    req = Request(url, json.dumps([task]).encode(), {
        'Authorization':'Basic '+auth, 'Content-Type':'application/json'})
    try:
        with build_opener(NoRedirect).open(req, timeout=40) as response:
            return json.load(response)
    except Exception:
        raise ValueError('No valid DataForSEO response. Check your connection, API login and balance before retrying.') from None


def scan(form, send=request):
    site = domain(form['site'])
    market = int(form['market'])
    login, password = form['login'].strip(), form['password']
    if market not in MARKETS or not login or not password or ':' in login:
        raise ValueError('Select a market and enter both API credentials.')
    auth = base64.b64encode((login+':'+password).encode()).decode()
    focus = form.get('focus','').strip().lower()
    if focus and not re.fullmatch(r"[\w '’-]{1,60}",focus) or '_' in focus:
        raise ValueError('Use letters, numbers, spaces or hyphens in the topic.')
    rivals = list(dict.fromkeys(domain(x) for x in form.get('rivals','').split(',') if x.strip()))
    if len(rivals)>2 or site in rivals:
        raise ValueError('Enter one or two competing domains, excluding your site.')
    pages = []
    for p in form.get('pages','').splitlines()[:5000]:
        p = p.strip()
        if p.startswith('/') and not p.startswith('//'):
            p = 'https://' + site + p
        if p.startswith(('https://','http://')) and domain(p) == site:
            pages.append(p.split('?')[0].split('#')[0])
    cost = reserved = calls = 0

    def get(endpoint, limit, **opts):
        nonlocal cost, reserved, calls
        # Millionths of a dollar, at the documented standard Labs rates.
        estimate = 12000 + 120*limit
        if max(reserved,round(cost*1e6)) + estimate > 100000:
            raise ValueError('Stopped at the estimated $0.10 scan limit.')
        reserved += estimate
        data = send(endpoint, dict(opts,location_code=market,language_code='en',limit=limit), auth)
        cost += float(data.get('cost') or 0)
        calls += 1
        task = (data.get('tasks') or [data])[0]
        if task.get('status_code') not in (20000,40102):
            raise ValueError(f"DataForSEO {task.get('status_code')} on {endpoint}. Check API access, credits and inputs.")
        return ((task.get('result') or [{}])[0].get('items') or [])

    if not rivals:
        candidates = get('competitors_domain',15,target=site,exclude_top_domains=True)
        for c in sorted(candidates,key=lambda x: -(x.get('intersections') or 0)):
            try:
                host = domain(c['domain'])
            except ValueError:
                continue
            if (host != site and not host.endswith('.'+site) and not site.endswith('.'+host)
                and host not in rivals and not SKIP.intersection(host.split('.'))):
                rivals.append(host)
            if len(rivals)==2:
                break
    rows = []
    warning = ''
    try:
        if rivals:
            pages.extend(i['page_address'] for i in get('relevant_pages',80,target=site,item_types=['organic']) if i.get('page_address'))
        else:
            warning = 'No rivals found. Enter competitor domains manually under Options.'
        for host in rivals:
            opts = dict(target1=host,target2=site,intersections=False,item_types=['organic'],
                        order_by=['keyword_data.keyword_info.search_volume,desc'])
            if focus:
                opts['filters'] = ['keyword_data.keyword','like','%'+focus+'%']
            for i in get('domain_intersection',150,**opts):
                k = i['keyword_data']
                info = k.get('keyword_info') or {}
                hit = i.get('first_domain_serp_element') or {}
                rows.append(dict(q=k['keyword'],volume=info.get('search_volume'),cpc=info.get('cpc'),
                                 host=host,rank=hit.get('rank_group'),url=hit.get('url')))
    except ValueError as exc:
        warning = 'Incomplete scan. '+str(exc)
    return dict(site=site, market=market, rivals=rivals, pages=len(set(pages)), groups=cluster(rows,pages),
                cost=round(cost,6), calls=calls, warning=warning, focus=focus)


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        files = {'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
        if self.headers.get('Host') != HOST or self.path not in files:
            return self.send_error(404)
        name,mime = files[self.path]
        self.reply((ROOT/name).read_bytes(),mime)

    def do_POST(self):
        if (self.path != '/scan' or self.headers.get('Host') != HOST or
            self.headers.get('Origin') != 'http://'+HOST or self.headers.get('Content-Type') != 'application/json'):
            return self.send_error(403)
        if not BUSY.acquire(False):
            return self.reply(b'{"error":"Another scan is running."}',status=409)
        try:
            n = int(self.headers.get('Content-Length',0))
            if not 0 < n <= 1200000:
                raise ValueError('Keep the request under 1.2 MB.')
            form = json.loads(self.rfile.read(n))
            result = scan(form)
        except ValueError as e:
            result = {'error':str(e)}
        except Exception:
            result = {'error':'Unexpected response. Check DataForSEO task history before retrying.'}
        finally:
            BUSY.release()
        self.reply(json.dumps(result).encode())

    def log_message(self,*args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',8765),Handler) as server:
        print('Open http://'+HOST+'  •  Ctrl+C to stop', flush=True)
        threading.Timer(.4,webbrowser.open,args=['http://'+HOST]).start()
        server.serve_forever()
