"""小红书热搜采集器 — 了解平台用户关注热点"""

from src.crawlers.base import BaseCrawler, NewsItem


class XiaohongshuHotCrawler(BaseCrawler):
    """小红书热搜

    数据源：小红书热搜接口
    作用：了解目标平台用户关注的热点话题，辅助内容选题
    """

    SOURCE_NAME = "小红书热搜"
    # 小红书热搜 API（edith 接口）
    API_URL = "https://edith.xiaohongshu.com/api/sns/v1/search/hot_list"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.xiaohongshu.com",
        "Referer": "https://www.xiaohongshu.com/",
    }

    async def crawl(self) -> list[NewsItem]:
        items = []

        try:
            data = await self.fetch_json(self.API_URL)
            if data and data.get("data"):
                hot_list = data["data"].get("items", []) or data["data"].get("list", [])
                for hot in hot_list[:self.max_items * 2]:
                    title = hot.get("title", "").strip() or hot.get("name", "").strip()
                    if not title:
                        # 尝试从嵌套结构中获取
                        title = hot.get("word", "").strip()
                    if not title:
                        continue

                    score = hot.get("score", 0) or hot.get("hot_value", 0)

                    items.append(NewsItem(
                        title=title,
                        summary="",
                        url=f"https://www.xiaohongshu.com/search_result?keyword={title}",
                        source=self.SOURCE_NAME,
                        hot_score=int(score) if score else 0,
                    ))
                    if len(items) >= self.max_items:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 热搜 API 异常: {e}")

        # 小红书接口鉴权较严，采集失败是常态，不影响整体流程
        if not items:
            print(f"[{self.SOURCE_NAME}] 未获取到数据（接口鉴权限制），跳过")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
