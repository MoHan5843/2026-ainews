"""澎湃新闻采集器 — 热门新闻"""

from src.crawlers.base import BaseCrawler, NewsItem


class PengpaiCrawler(BaseCrawler):
    """澎湃新闻热门

    数据源：澎湃新闻客户端热点接口
    """

    SOURCE_NAME = "澎湃新闻"
    # 澎湃新闻热门 API
    API_URL = "https://cache.thepaper.cn/contentapi/wwwIndex/rightSidebar"
    # 备用：澎湃财经频道
    FINANCE_URL = "https://cache.thepaper.cn/contentapi/nodeCont/3?page=1&pageSize={count}"

    async def crawl(self) -> list[NewsItem]:
        items = []

        # 方式1：热门侧栏
        try:
            data = await self.fetch_json(self.API_URL)
            if data and data.get("data"):
                hot_list = data["data"].get("hotNews", []) or data["data"].get("list", [])
                for news in hot_list[:self.max_items * 2]:
                    title = news.get("name", "").strip() or news.get("title", "").strip()
                    if not title:
                        continue
                    summary = news.get("summary", "").strip()
                    cid = news.get("contId", "") or news.get("id", "")
                    url = f"https://www.thepaper.cn/newsDetail_forward_{cid}" if cid else ""

                    items.append(NewsItem(
                        title=title,
                        summary=summary,
                        url=url,
                        source=self.SOURCE_NAME,
                        hot_score=int(news.get("praiseTimes", 0) or 0),
                    ))
                    if len(items) >= self.max_items:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 热门接口异常: {e}")

        # 方式2：财经频道
        if len(items) < self.max_items // 2:
            try:
                data = await self.fetch_json(self.FINANCE_URL.format(count=self.max_items))
                if data and data.get("data"):
                    for news in data["data"].get("list", []):
                        title = news.get("name", "").strip() or news.get("title", "").strip()
                        if not title:
                            continue
                        summary = news.get("summary", "").strip()
                        cid = news.get("contId", "") or news.get("id", "")
                        url = f"https://www.thepaper.cn/newsDetail_forward_{cid}" if cid else ""

                        # 去重
                        if any(n.title == title for n in items):
                            continue

                        items.append(NewsItem(
                            title=title,
                            summary=summary,
                            url=url,
                            source=f"{self.SOURCE_NAME}(财经)",
                            category="finance",
                        ))
                        if len(items) >= self.max_items:
                            break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 财经频道异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
