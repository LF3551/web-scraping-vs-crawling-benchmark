from collections import deque
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from protego import Protego

TRACKING = {"ref", "pos", "from", "gclid", "fbclid"}


def normalize(url):
    """One page, one spelling: no fragment, no tracking, sorted query."""
    p = urlsplit(url)
    query = sorted(
        (k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
        if k not in TRACKING and not k.startswith("utm_")
    )
    return p._replace(netloc=p.netloc.lower(), path=p.path or "/",
                      query=urlencode(query), fragment="").geturl()


def crawl(seed, agent="shop-crawler", max_pages=2000):
    http = requests.Session()
    http.headers["User-Agent"] = agent
    robots = Protego.parse(http.get(urljoin(seed, "/robots.txt"), timeout=10).text)

    seed = normalize(seed)
    queue, seen, pages = deque([seed]), {seed}, []
    while queue and len(pages) < max_pages:
        url = queue.popleft()
        if not robots.can_fetch(url, agent):
            continue
        response = http.get(url, timeout=10)
        pages.append(url)
        if not response.ok:
            continue
        for a in BeautifulSoup(response.text, "html.parser").select("a[href]"):
            link = normalize(urljoin(url, a["href"]))
            if urlsplit(link).netloc == urlsplit(seed).netloc and link not in seen:
                seen.add(link)
                queue.append(link)
    return pages


if __name__ == "__main__":
    pages = crawl("http://127.0.0.1:18100/")
    products = [u for u in pages if "/product/" in u]
    print(f"{len(pages)} pages fetched, {len(products)} product URLs")
