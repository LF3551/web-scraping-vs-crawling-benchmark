"""The same crawl with Scrapy. Start the shop first: python shop.py --port 18100

    scrapy runspider spider.py -a rules=0 -s ROBOTSTXT_OBEY=False -s CLOSESPIDER_PAGECOUNT=2000
    scrapy runspider spider.py -a rules=1 -s ROBOTSTXT_OBEY=True  -O products.jsonl
"""
import re

import scrapy
from scrapy.linkextractors import LinkExtractor

from crawler import normalize


class ShopSpider(scrapy.Spider):
    name = "shop"
    start_urls = ["http://127.0.0.1:18100/"]
    custom_settings = {"LOG_LEVEL": "WARNING", "TELNETCONSOLE_ENABLED": False}

    def __init__(self, rules="1", **kwargs):
        super().__init__(**kwargs)
        self.links = LinkExtractor(process_value=normalize if rules == "1" else None)

    def parse(self, response):
        for link in self.links.extract_links(response):
            yield response.follow(link.url)
        if "/product/" in response.url:
            yield {"url": response.url, "price": response.css(".price::text").get()}

    def closed(self, reason):
        stats = self.crawler.stats
        print(reason, "responses", stats.get_value("response_received_count"), "items", stats.get_value("item_scraped_count"),
              "duplicates filtered", stats.get_value("dupefilter/filtered"), "robots forbidden", stats.get_value("robotstxt/forbidden"))
