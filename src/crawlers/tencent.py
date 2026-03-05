"""腾讯新闻热点爬虫"""

from src.crawlers.base import BaseCrawler, NewsItem


class TencentCrawler(BaseCrawler):
    """腾讯新闻热点榜"""

    SOURCE_NAME = "腾讯新闻"
    # 腾讯新闻热点 API
    API_URL = "https://r.inews.qq.com/gw/event/hot_ranking_list?page_size={count}"

    async def crawl(self) -> list[NewsItem]:
        data = await self.fetch_json(self.API_URL.format(count=self.max_items * 2))
        if not data:
            return []

        items = []
        news_list = data.get("idlist", [{}])
        if not news_list:
            return []

        for group in news_list:
            for news in group.get("newslist", []):
                title = news.get("title", "").strip()
                if not title or title == "置顶":
                    continue
                summary = news.get("abstract", "").strip()
                url = news.get("url", "") or news.get("surl", "")
                hot_score = int(news.get("hotEvent", {}).get("hotScore", 0) or 0)
                img_url = news.get("miniProShareImage", "") or news.get("thumbnails_qqnews", [""])[0] if news.get("thumbnails_qqnews") else ""

                items.append(NewsItem(
                    title=title,
                    summary=summary,
                    url=url,
                    source=self.SOURCE_NAME,
                    hot_score=hot_score,
                    image_url=img_url if isinstance(img_url, str) else "",
                ))

                if len(items) >= self.max_items:
                    break
            if len(items) >= self.max_items:
                break

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
