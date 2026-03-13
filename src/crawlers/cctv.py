"""新闻联播（央视新闻）采集器

数据源（按优先级）：
1. 央视新闻 RSS Feed
2. 新浪时政新闻 API（兜底）
"""

from src.crawlers.base import BaseCrawler, NewsItem


class CCTVCrawler(BaseCrawler):
    """新闻联播 / 央视新闻

    数据源：央视新闻 RSS + 新浪时政新闻（兜底）
    注：旧版 news.cctv.com JSON API 已全部失效(404)，改用 RSS 方案
    """

    SOURCE_NAME = "新闻联播"
    # 央视新闻 RSS（多个地址轮试）
    RSS_URLS = [
        "https://news.cctv.com/rss/xwlb.xml",
        "http://news.cctv.com/rss/xwlb.xml",
        "https://news.cctv.com/rss/world.xml",
    ]
    # 新浪时政新闻 API（兜底）
    SINA_NEWS_URL = (
        "https://feed.mix.sina.com.cn/api/roll/get"
        "?pageid=153&lid=2509&num={count}&page=1"
    )

    async def crawl(self) -> list[NewsItem]:
        items = []

        # 方式1：央视新闻 RSS
        for rss_url in self.RSS_URLS:
            try:
                text = await self.fetch(rss_url)
                if text:
                    import re
                    # 尝试 feedparser 解析
                    try:
                        import feedparser
                        feed = feedparser.parse(text)
                        for entry in feed.entries[:self.max_items * 2]:
                            title = entry.get("title", "").strip()
                            summary = entry.get("summary", "").strip()
                            url = entry.get("link", "")
                            if title and not any(n.title == title for n in items):
                                items.append(NewsItem(
                                    title=title,
                                    summary=summary[:200],
                                    url=url,
                                    source=self.SOURCE_NAME,
                                    category="official",
                                ))
                                if len(items) >= self.max_items:
                                    break
                    except ImportError:
                        # feedparser 不可用，手动解析
                        titles = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', text)
                        if not titles:
                            titles = re.findall(r'<title>(.*?)</title>', text)
                        links = re.findall(r'<link>(https?://[^<]+)</link>', text)
                        descs = re.findall(r'<description><!\[CDATA\[(.*?)\]\]></description>', text)

                        for i, title in enumerate(titles[:self.max_items * 2]):
                            title = re.sub(r'<[^>]+>', '', title).strip()
                            if not title:
                                continue
                            url = links[i].strip() if i < len(links) else ""
                            summary = re.sub(r'<[^>]+>', '', descs[i]).strip()[:200] if i < len(descs) else ""

                            if not any(n.title == title for n in items):
                                items.append(NewsItem(
                                    title=title,
                                    summary=summary,
                                    url=url,
                                    source=self.SOURCE_NAME,
                                    category="official",
                                ))
                                if len(items) >= self.max_items:
                                    break

                    if items:
                        break  # 成功就不试下一个 RSS 地址了
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] RSS 异常 ({rss_url}): {e}")

        # 方式2：新浪时政新闻（兜底）
        if not items:
            try:
                data = await self.fetch_json(self.SINA_NEWS_URL.format(count=self.max_items * 2))
                if data:
                    result = data.get("result", {})
                    if result.get("status", {}).get("code") == 0:
                        for news in result.get("data", []):
                            title = news.get("title", "").strip()
                            if not title:
                                continue
                            # 排除广告推广
                            if any(kw in title for kw in ["广告", "推广"]):
                                continue

                            intro = news.get("intro", "").strip()
                            url = news.get("url", "")

                            if not any(n.title == title for n in items):
                                items.append(NewsItem(
                                    title=title,
                                    summary=intro,
                                    url=url,
                                    source=f"{self.SOURCE_NAME}(新浪)",
                                    category="official",
                                ))
                                if len(items) >= self.max_items:
                                    break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 新浪时政兜底异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
