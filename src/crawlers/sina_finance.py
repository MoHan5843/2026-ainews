"""新浪财经滚动新闻爬虫"""

from src.crawlers.base import BaseCrawler, NewsItem


class SinaFinanceCrawler(BaseCrawler):
    """新浪财经滚动新闻

    lid 参数对应频道：
        2516 - 全部财经
        2517 - 股票
        2518 - 基金
        2519 - 外汇
        2520 - 期货
        2521 - 债券
        2522 - 理财
    """

    SOURCE_NAME = "新浪财经"
    API_URL = (
        "https://feed.mix.sina.com.cn/api/roll/get"
        "?pageid=153&lid={lid}&k=&num={count}&page=1"
    )

    def __init__(self, max_items: int = 20, lid: int = 2516):
        super().__init__(max_items=max_items)
        self.lid = lid

    async def crawl(self) -> list[NewsItem]:
        url = self.API_URL.format(lid=self.lid, count=self.max_items * 2)
        data = await self.fetch_json(url)
        if not data:
            return []

        result = data.get("result", {})
        if result.get("status", {}).get("code") != 0:
            print(f"[{self.SOURCE_NAME}] API 返回异常: {result}")
            return []

        items = []
        for news in result.get("data", []):
            title = news.get("title", "").strip()
            if not title:
                continue

            intro = news.get("intro", "").strip()
            url = news.get("url", "") or news.get("wapurl", "")
            media = news.get("media_name", "")

            items.append(NewsItem(
                title=title,
                summary=intro,
                url=url,
                source=f"{self.SOURCE_NAME}({media})" if media else self.SOURCE_NAME,
                category="finance",
            ))

            if len(items) >= self.max_items:
                break

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
