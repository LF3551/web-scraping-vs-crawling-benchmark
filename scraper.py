import requests
from bs4 import BeautifulSoup


def scrape(url, http=requests):
    response = http.get(url, timeout=10)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    def field(selector):
        node = soup.select_one(selector)
        return node.get_text(strip=True) or None if node else None

    return {"url": url, "title": field("h1"), "sku": field(".sku"), "price": field(".price")}


if __name__ == "__main__":
    from crawler import crawl

    urls = [u for u in crawl("http://127.0.0.1:18100/") if "/product/" in u]
    rows = [scrape(u) for u in urls]
    missing = [r["url"] for r in rows if r["price"] is None]
    print(f"{len(rows)} rows, {len(missing)} without a price")
    if len(missing) > len(rows) * 0.05:
        raise SystemExit(f"stop: price missing on {len(missing)} pages, first: {missing[0]}")
