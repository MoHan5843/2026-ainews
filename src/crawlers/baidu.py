"""百度热搜爬虫"""

from parsel import Selector
from src.crawlers.base import BaseCrawler, NewsItem


class BaiduCrawler(BaseCrawler):
    """百度热搜实时榜"""

    SOURCE_NAME = "百度热搜"
    URL = "https://top.baidu.com/board?tab=realtime"

    async def crawl(self) -> list[NewsItem]:
        html = await self.fetch(self.URL)
        if not html:
            return []

        sel = Selector(text=html)
        items = []

        cards = sel.css("div.category-wrap_iQLoo")
        for card in cards[: self.max_items]:
            title = card.css("div.c-single-text-ellipsis::text").get("").strip()
            summary = card.css("div.hot-desc_1m_jR span.hot-desc_1m_jR::text").get("").strip()
            if not summary:
                summary = card.css("div.hot-desc_1m_jR a.hot-desc_1m_jR::text").get("").strip()
            url = card.css("a.title_dIF3B::attr(href)").get("")
            hot_text = card.css("div.hot-index_1Bl1a::text").get("0")
            hot_score = int(hot_text) if hot_text.isdigit() else 0
            img_url = card.css("a.img-wrapper_29V76 img::attr(src)").get("")

            if title:
                items.append(NewsItem(
                    title=title,
                    summary=summary,
                    url=url,
                    source=self.SOURCE_NAME,
                    hot_score=hot_score,
                    image_url=img_url,
                ))

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
