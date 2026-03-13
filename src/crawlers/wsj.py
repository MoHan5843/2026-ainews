"""华尔街日报中文版 / 国际财经采集器

数据源（按优先级）：
1. WSJ 中文版 RSS（支持重定向）
2. 新浪财经环球市场频道（兜底）

注：WSJ RSS 已 308→401 禁止，金十数据 502，改为新浪环球市场兜底
"""

from src.crawlers.base import BaseCrawler, NewsItem


class WSJCrawler(BaseCrawler):
    """华尔街日报中文版 / 国际财经

    数据源：WSJ RSS + 新浪环球市场
    """

    SOURCE_NAME = "华尔街日报"
    # WSJ 中文版 RSS（多个地址轮试，包含重定向后地址）
    RSS_URLS = [
        "https://cn.wsj.com/rss-news-and-feeds/zh-hans",  # 重定向目标地址
        "https://cn.wsj.com/zh-hans/rss",  # 原地址
    ]
    # 新浪财经环球市场频道（国际财经兜底）
    SINA_GLOBAL_URL = (
        "https://feed.mix.sina.com.cn/api/roll/get"
        "?pageid=153&lid=2514&num={count}&page=1"
    )

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    async def crawl(self) -> list[NewsItem]:
        items = []

        # 方式1：WSJ 中文版 RSS
        for rss_url in self.RSS_URLS:
            try:
                import feedparser
                text = await self.fetch(rss_url)
                if text:
                    feed = feedparser.parse(text)
                    for entry in feed.entries[:self.max_items]:
                        title = entry.get("title", "").strip()
                        summary = entry.get("summary", "").strip()
                        url = entry.get("link", "")
                        if title and not any(n.title == title for n in items):
                            items.append(NewsItem(
                                title=title,
                                summary=summary[:200],
                                url=url,
                                source=self.SOURCE_NAME,
                                category="finance",
                            ))
                    if items:
                        break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] RSS 解析异常: {e}")

        # 方式2：新浪财经环球市场频道（国际财经新闻兜底）
        if len(items) < self.max_items // 2:
            try:
                data = await self.fetch_json(self.SINA_GLOBAL_URL.format(count=self.max_items * 2))
                if data:
                    result = data.get("result", {})
                    if result.get("status", {}).get("code") == 0:
                        for news in result.get("data", []):
                            title = news.get("title", "").strip()
                            if not title or len(title) < 8:
                                continue
                            # 排除广告
                            if any(kw in title for kw in ["广告", "推广"]):
                                continue

                            intro = news.get("intro", "").strip()
                            url = news.get("url", "")

                            if not any(n.title == title for n in items):
                                items.append(NewsItem(
                                    title=title,
                                    summary=intro[:200],
                                    url=url,
                                    source=f"{self.SOURCE_NAME}(环球市场)",
                                    category="finance",
                                ))
                            if len(items) >= self.max_items:
                                break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 新浪环球市场异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
