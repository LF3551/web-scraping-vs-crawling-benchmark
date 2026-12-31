"""A small shop on localhost with the problems real sites have. Standard library only.

    python shop.py --port 18100 --variant base

240 products in 8 categories, 10 per listing page. Known answers make it a test bench:
  * product links carry tracking parameters that change with the place of the link
  * listings can be sorted, so each listing page exists in 4 orders
  * /events/ is a calendar without an end
  * 60 products get their price from JavaScript
  * 12 more products are linked from nowhere and appear only in sitemap.xml

Variants: base | redesign (price class renamed) | loadmore (pagination links become a button)
          | newurls (product URLs move, the old ones answer 404)
"""
import argparse
import json
import re
from collections import Counter
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

LINKED = 240
ORPHANS = 12
CATEGORIES = ["lamps", "chairs", "desks", "shelves", "rugs", "clocks", "mugs", "plants"]
PER_CATEGORY = LINKED // len(CATEGORIES)
PAGE_SIZE = 10
SORTS = ["price", "name", "newest"]
ROBOTS = "User-agent: *\nDisallow: /events/\nDisallow: /*?*sort=\nSitemap: {base}/sitemap.xml\n"
JS = """document.querySelectorAll('[data-price-id]').forEach(async (el) => {
  const r = await fetch('/api/price/' + el.dataset.priceId);
  el.textContent = (await r.json()).price;
});"""
MORE_JS = """document.querySelector('[data-next]').addEventListener('click', async (e) => {
  const page = e.target.dataset.next++;
  const html = await (await fetch(location.pathname + '?page=' + page)).text();
  const items = new DOMParser().parseFromString(html, 'text/html').querySelectorAll('ul li');
  document.querySelector('ul').append(...items);
  if (page * 10 >= 30) e.target.remove();
});"""


def price(pid):
    return f"{19 + pid * 37 % 380}.{pid * 13 % 100:02d}"


def name(pid):
    return f"{CATEGORIES[(pid - 1) // PER_CATEGORY % len(CATEGORIES)][:-1].title()} {pid * 91 % 997:03d}"


def js_priced(pid):
    return pid % 4 == 0


class Shop(BaseHTTPRequestHandler):
    variant = "base"
    protocol_version = "HTTP/1.1"
    hits = Counter()

    def log_message(self, *args):
        pass

    def product_path(self, pid):
        return f"/p/{pid}-{name(pid).lower().replace(' ', '-')}" if self.variant == "newurls" else f"/product/{pid}"

    def do_GET(self):
        url = urlsplit(self.path)
        path, query = url.path, parse_qs(url.query)
        if path == "/__reset":
            self.hits.clear()
            return self.reply("ok")
        if path == "/__stats":
            return self.reply(json.dumps(self.hits), "application/json")
        body, kind = self.route(path, query)
        self.hits[self.kind_of(path) if body is not None else "404"] += 1
        if body is None:
            return self.reply("<h1>Not found</h1>", status=404)
        self.reply(body, kind)

    def kind_of(self, path):
        for prefix, label in (("/product/", "product"), ("/p/", "product"), ("/c/", "listing"), ("/events/", "calendar"),
                              ("/api/", "api"), ("/static/", "static")):
            if path.startswith(prefix):
                return label
        return "other"

    def route(self, path, query):
        base = f"http://{self.headers['Host']}"
        if path == "/":
            return self.home(), "text/html"
        if path == "/robots.txt":
            return ROBOTS.format(base=base), "text/plain"
        if path == "/sitemap.xml":
            urls = "".join(f"<url><loc>{base}{self.product_path(i)}</loc></url>" for i in range(1, LINKED + ORPHANS + 1))
            return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>', "application/xml"
        if path == "/static/price.js":
            return JS, "text/javascript"
        if path == "/static/more.js":
            return MORE_JS, "text/javascript"
        if m := re.fullmatch(r"/api/price/(\d+)", path):
            return json.dumps({"price": price(int(m[1]))}), "application/json"
        if m := re.fullmatch(r"/c/(\w+)", path):
            if m[1] in CATEGORIES:
                return self.listing(m[1], int(query.get("page", ["1"])[0]), query.get("sort", [""])[0]), "text/html"
        if m := re.fullmatch(r"/events/(\d{4})-(\d\d)(?:-(\d\d))?", path):
            return self.calendar(int(m[1]), int(m[2]), m[3]), "text/html"
        if m := re.fullmatch(r"/p/(\d+)-[\w-]+" if self.variant == "newurls" else r"/product/(\d+)", path):
            if 1 <= int(m[1]) <= LINKED + ORPHANS:
                return self.product(int(m[1])), "text/html"
        return None, None

    def page(self, title, body):
        return f'<!doctype html><title>{title}</title><nav><a href="/">Home</a> <a href="/events/2027-01">Events</a></nav>{body}'

    def home(self):
        cats = "".join(f'<li><a href="/c/{c}">{c}</a></li>' for c in CATEGORIES)
        top = "".join(f'<li><a href="{self.product_path(1 + i * PER_CATEGORY)}?utm_source=home&utm_campaign=top">{name(1 + i * PER_CATEGORY)}</a></li>'
                      for i in range(len(CATEGORIES)))
        return self.page("Shop", f"<h1>Shop</h1><ul>{cats}</ul><ul>{top}</ul>")

    def listing(self, cat, page, sort):
        first = CATEGORIES.index(cat) * PER_CATEGORY + 1
        ids = list(range(first, first + PER_CATEGORY))
        ids.sort(key={"price": lambda i: float(price(i)), "name": name, "newest": lambda i: -i}.get(sort, lambda i: i))
        start = (page - 1) * PAGE_SIZE
        items = "".join(f'<li><a href="{self.product_path(i)}?ref=list&pos={start + n}">{name(i)}</a></li>'
                        for n, i in enumerate(ids[start:start + PAGE_SIZE], 1))
        keep = f"&sort={sort}" if sort else ""
        if self.variant == "loadmore":
            more = '<button data-next="2">Load more</button><script src="/static/more.js"></script>'
        else:
            more = "".join(f'<a href="/c/{cat}?page={p}{keep}">{p}</a> ' for p in range(1, PER_CATEGORY // PAGE_SIZE + 1))
        sorts = "".join(f'<a href="/c/{cat}?sort={s}">{s}</a> ' for s in SORTS)
        return self.page(cat, f"<h1>{cat}</h1><p>{sorts}</p><ul>{items}</ul><p>{more}</p>")

    def product(self, pid):
        css = "amount" if self.variant == "redesign" else "price"
        ld = {"@context": "https://schema.org", "@type": "Product", "name": name(pid), "sku": f"SKU-{pid:04d}"}
        if js_priced(pid):
            tag = f'<span class="{css}" data-price-id="{pid}"></span><script src="/static/price.js"></script>'
        else:
            tag = f'<span class="{css}">{price(pid)}</span>'
            ld["offers"] = {"@type": "Offer", "price": price(pid), "priceCurrency": "EUR"}
        first = (pid - 1) // PER_CATEGORY * PER_CATEGORY + 1 if pid <= LINKED else 1
        best = "".join(f'<li><a href="{self.product_path(b)}?ref=best&from={pid}#reviews">{name(b)}</a></li>' for b in (first, first + 1))
        return self.page(name(pid), f'<h1>{name(pid)}</h1>{tag}<p class="sku">SKU-{pid:04d}</p><ul>{best}</ul>'
                                    f'<script type="application/ld+json">{json.dumps(ld)}</script>')

    def calendar(self, year, month, day):
        first = date(year, month, 1)
        after = (first + timedelta(days=32)).replace(day=1)
        before = (first - timedelta(days=1)).replace(day=1)
        days = "" if day else "".join(f'<a href="/events/{first:%Y-%m}-{d:02d}">{d}</a> ' for d in range(1, 29))
        return self.page("Events", f'<h1>{first:%Y-%m}</h1><a href="/events/{before:%Y-%m}">Previous</a> '
                                   f'<a href="/events/{after:%Y-%m}">Next</a><p>{days}</p>')

    def reply(self, body, kind="text/html", status=200):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(ThreadingHTTPServer):
    daemon_threads = True


def serve(port, variant="base"):
    handler = type("Handler", (Shop,), {"variant": variant, "hits": Counter()})
    return Server(("127.0.0.1", port), handler)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, default=18100)
    args.add_argument("--variant", choices=["base", "redesign", "loadmore", "newurls"], default="base")
    opts = args.parse_args()
    print(f"http://127.0.0.1:{opts.port}/ ({opts.variant})", flush=True)
    serve(opts.port, opts.variant).serve_forever()
