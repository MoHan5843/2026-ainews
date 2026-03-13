"""人民日报采集器 — 通过人民日报客户端热门 API"""

from src.crawlers.base import BaseCrawler, NewsItem


class PeoplesDailyCrawler(BaseCrawler):
    """人民日报热门新闻

    数据源：人民日报客户端接口（公开 API）
    """

    SOURCE_NAME = "人民日报"
    # 人民日报客户端推荐新闻接口
    API_URL = "https://app.peopleapp.com/Api/600/HomeStay498/requestData?type=0&page=1"
    # 备用：人民网国内新闻 RSS feed
    RSS_URL = "http://www.people.com.cn/rss/politics.xml"

    async def crawl(self) -> list[NewsItem]:
        items = []

        # 方式1：尝试 API 接口
        try:
            data = await self.fetch_json(self.API_URL)
            if data and data.get("data"):
                for news in data["data"].get("list", [])[:self.max_items * 2]:
                    title = news.get("title", "").strip()
                    if not title:
                        continue
                    summary = news.get("summary", "").strip() or news.get("brief", "").strip()
                    url = news.get("url", "") or news.get("share_url", "")

                    items.append(NewsItem(
                        title=title,
                        summary=summary,
                        url=url,
                        source=self.SOURCE_NAME,
                        category="official",
                    ))
                    if len(items) >= self.max_items:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] API 接口异常: {e}")

        # 方式2：若 API 失败，尝试 RSS
        if not items:
            try:
                import feedparser
                text = await self.fetch(self.RSS_URL)
                if text:
                    feed = feedparser.parse(text)
                    for entry in feed.entries[:self.max_items]:
                        title = entry.get("title", "").strip()
                        summary = entry.get("summary", "").strip()
                        url = entry.get("link", "")
                        if title:
                            items.append(NewsItem(
                                title=title,
                                summary=summary[:200],
                                url=url,
                                source=self.SOURCE_NAME,
                                category="official",
                            ))
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] RSS 解析异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
