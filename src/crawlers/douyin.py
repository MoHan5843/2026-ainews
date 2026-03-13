"""抖音热榜采集器"""

from src.crawlers.base import BaseCrawler, NewsItem


class DouyinCrawler(BaseCrawler):
    """抖音热榜

    数据源：抖音热搜 API（公开接口）
    """

    SOURCE_NAME = "抖音热榜"
    # 抖音热搜 API
    API_URL = "https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.douyin.com/",
    }

    async def crawl(self) -> list[NewsItem]:
        items = []

        try:
            data = await self.fetch_json(self.API_URL)
            if data and data.get("data"):
                word_list = data["data"].get("word_list", [])
                for hot in word_list[:self.max_items * 2]:
                    title = hot.get("word", "").strip()
                    if not title:
                        continue

                    hot_value = hot.get("hot_value", 0)
                    event_time = hot.get("event_time", "")

                    items.append(NewsItem(
                        title=title,
                        summary="",
                        url=f"https://www.douyin.com/search/{title}",
                        source=self.SOURCE_NAME,
                        hot_score=int(hot_value) if hot_value else 0,
                    ))
                    if len(items) >= self.max_items:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 热榜 API 异常: {e}")

        # 备用：通过抖音热搜页面抓取
        if not items:
            try:
                from parsel import Selector
                html = await self.fetch("https://www.douyin.com/hot")
                if html:
                    sel = Selector(text=html)
                    # 尝试从 script 标签中提取 JSON 数据
                    scripts = sel.css("script::text").getall()
                    import json
                    for script in scripts:
                        if "word_list" in script or "hotList" in script:
                            # 尝试提取 JSON
                            import re
                            matches = re.findall(r'\[.*?\]', script)
                            for match in matches:
                                try:
                                    data = json.loads(match)
                                    for item in data[:self.max_items]:
                                        if isinstance(item, dict):
                                            title = item.get("word", "") or item.get("title", "")
                                            if title:
                                                items.append(NewsItem(
                                                    title=title.strip(),
                                                    source=self.SOURCE_NAME,
                                                ))
                                except (json.JSONDecodeError, TypeError):
                                    continue
                            if items:
                                break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 页面解析异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
