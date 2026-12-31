"""Runs every measurement of the article and prints the tables.

    python experiments.py            # everything except the browser part
    python experiments.py --browser  # also opens the product pages in Chromium
"""
import argparse
import re
import threading
from collections import Counter


import requests
from protego import Protego

import crawler
import shop
from scraper import scrape

PORT = 18101
CAP = 2000


class Everything:
    @staticmethod
    def can_fetch(url, agent):
        return True


class running:
    """Starts the shop in this process and exposes its request counter."""

    def __init__(self, variant="base"):
        self.server = shop.serve(PORT, variant)

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{PORT}"
        self.hits = self.server.RequestHandlerClass.hits
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def product_id(url):
    m = re.search(r"/(?:product|p)/(\d+)", url)
    return int(m[1]) if m else None


def run_crawl(base, normalized=True, robots=True, cap=CAP):
    keep_norm, keep_parse = crawler.normalize, crawler.Protego.parse
    if not normalized:
        crawler.normalize = lambda url: url
    if not robots:
        crawler.Protego = type("P", (), {"parse": staticmethod(lambda text: Everything())})
    try:
        return crawler.crawl(base + "/", max_pages=cap)
    finally:
        crawler.normalize = keep_norm
        crawler.Protego = Protego


def describe(label, pages):
    kinds = Counter("product" if product_id(u) else "listing" if "/c/" in u else "calendar" if "/events/" in u else "other" for u in pages)
    products = {product_id(u) for u in pages} - {None}
    print(f"{label:32} fetched {len(pages):6}  {dict(kinds)}  different products {len(products)}")
    return products


def crawl_table():
    print("\n== 1. what each crawler rule removes (cap 2,000 pages)")
    with running() as site:
        for norm in (False, True):
            for rob in (False, True):
                pages = run_crawl(site.base, norm, rob)
                describe(f"normalize={norm} robots={rob}", pages)
        print("without a cap, robots only:")
        describe("normalize=False robots=True", run_crawl(site.base, False, True, cap=50_000))
        print("without robots, higher caps (is there an end?):")
        for cap in (5_000, 10_000):
            describe(f"normalize=True robots=False {cap}", run_crawl(site.base, True, False, cap=cap))


def cap_table():
    print("\n== 1b. no rules, small page limits: how many products are missing")
    with running() as site:
        for cap in (50, 273, 500, 1000):
            describe(f"no rules, cap {cap}", run_crawl(site.base, False, False, cap))


def sitemap_table():
    print("\n== 2. crawl against sitemap")
    with running() as site:
        crawled = {product_id(u) for u in run_crawl(site.base)} - {None}
        xml = requests.get(site.base + "/sitemap.xml", timeout=10).text
        listed = {product_id(u) for u in re.findall(r"<loc>(.*?)</loc>", xml)}
        print(f"crawl {len(crawled)}, sitemap {len(listed)}, only in sitemap {len(listed - crawled)}, only in crawl {len(crawled - listed)}")


def change_table():
    print("\n== 3. the site changes: fresh crawl against a scraper on yesterday's URL list")
    with running() as site:
        saved = [u for u in run_crawl(site.base) if product_id(u)]
    for variant in ("base", "redesign", "loadmore", "newurls"):
        with running(variant) as site:
            pages = run_crawl(site.base)
            found = {product_id(u) for u in pages} - {None}
            rows, errors = [], Counter()
            for url in saved:
                try:
                    rows.append(scrape(url))
                except requests.HTTPError as e:
                    errors[e.response.status_code] += 1
            prices = sum(r["price"] is not None for r in rows)
            print(f"{variant:9} crawler: {len(pages)} pages, {len(found)} products | scraper: {len(rows)} rows, {prices} prices, errors {dict(errors)}")


def browser_table():
    from playwright.sync_api import sync_playwright

    print("\n== 4. plain HTTP against a browser on the same 240 product URLs")
    with running() as site:
        urls = [u for u in run_crawl(site.base) if product_id(u)]
        site.hits.clear()
        rows = [scrape(u) for u in urls]
        print(f"requests  {sum(site.hits.values()):4} requests {dict(site.hits)}, prices {sum(r['price'] is not None for r in rows)}, "
              f"correct {sum(r['price'] == shop.price(product_id(r['url'])) for r in rows)}")

        def open_all(targets):
            good = 0
            with sync_playwright() as p:
                browser = p.chromium.launch()
                version = browser.version
                for url in targets:
                    page = browser.new_context().new_page()
                    page.goto(url)
                    page.wait_for_function("document.querySelector('.price').textContent !== ''")
                    good += page.inner_text(".price") == shop.price(product_id(url))
                    page.context.close()
                browser.close()
            return good, version

        site.hits.clear()
        good, version = open_all(urls)
        print(f"browser   {sum(site.hits.values()):4} requests {dict(site.hits)}, correct {good}, Chromium {version}")

        site.hits.clear()
        rows = [scrape(u) for u in urls]
        missing = [r["url"] for r in rows if r["price"] is None]
        good, _ = open_all(missing)
        print(f"fallback  {sum(site.hits.values()):4} requests {dict(site.hits)}, correct {good + len(rows) - len(missing)}")

        site.hits.clear()
        good = 0
        for r in rows:
            pid = product_id(r["url"])
            value = r["price"] or requests.get(f"{site.base}/api/price/{pid}", timeout=10).json()["price"]
            good += value == shop.price(pid)
        print(f"json api  {len(rows) + sum(site.hits.values()):4} requests in total, correct {good}")


def load_more_check():
    from playwright.sync_api import sync_playwright

    with running("loadmore") as site, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(site.base + "/c/lamps")
        items = page.locator("ul").first.locator("li")
        before = items.count()
        while page.locator("[data-next]").count():
            count = items.count()
            page.click("[data-next]")
            page.wait_for_function(f"document.querySelectorAll('ul li').length > {count}")
        print(f"\n== 5. 'Load more' in a browser: {before} products before the clicks, {items.count()} after")
        browser.close()


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--browser", action="store_true")
    opts = args.parse_args()
    crawl_table()
    cap_table()
    sitemap_table()
    change_table()
    if opts.browser:
        browser_table()
        load_more_check()
