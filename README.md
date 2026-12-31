# Web scraping vs web crawling: one small shop, two programs

Scripts behind the article [Web Scraping vs Web Crawling: One Finds Pages, the Other Takes Data](https://www.alekseialeinikov.com/en/blog/topics/programming/web-scraping-vs-web-crawling-2026).

A shop on localhost has 240 linked products, tracking parameters, sorted listings, a calendar without an end and 60 prices that need JavaScript. Because the right answer is known, the scripts can count what a crawler and a scraper each miss. No third-party website is contacted.

| File | What it does |
| --- | --- |
| `shop.py` | The test shop, standard library only, with four variants |
| `crawler.py` | The crawler printed in the article |
| `scraper.py` | The scraper printed in the article |
| `experiments.py` | All request, product and price counts |
| `robots_check.py` | One `robots.txt` read by `urllib.robotparser` and by Protego |
| `spider.py` | The same crawl with Scrapy |

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python experiments.py

playwright install chromium
python experiments.py --browser
```

To try the two programs by hand, start the shop in one terminal and the scraper in another:

```bash
python shop.py --port 18100 --variant base
python scraper.py
```

Variants: `base`, `redesign` (the price class is renamed), `loadmore` (pagination links become a button), `newurls` (product URLs move and the old ones answer 404).

The counts are deterministic for the scripts here. Scrapy runs requests in parallel, so its count at a page limit varies a little. The shop is synthetic: the shares of duplicates and trap pages describe this shop, not the web.

## License

MIT, see [LICENSE](LICENSE).
