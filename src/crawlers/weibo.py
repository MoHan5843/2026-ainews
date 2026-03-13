"""微博热搜采集器"""

from src.crawlers.base import BaseCrawler, NewsItem


class WeiboCrawler(BaseCrawler):
    """微博热搜榜

    数据源：微博热搜 API
    """

    SOURCE_NAME = "微博热搜"
    # 微博热搜 API
    API_URL = "https://weibo.com/ajax/side/hotSearch"
    # 备用：微博热搜榜（无需登录）
    BACKUP_URL = "https://weibo.com/ajax/statuses/hot_band"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://weibo.com/",
        "Cookie": "SUB=_2AkMR0;",  # 最小化 cookie
    }

    async def crawl(self) -> list[NewsItem]:
        items = []

        # 方式1：热搜 API
        try:
            data = await self.fetch_json(self.API_URL)
            if data and data.get("data"):
                realtime = data["data"].get("realtime", [])
                for hot in realtime[:self.max_items * 2]:
                    title = hot.get("word", "").strip() or hot.get("note", "").strip()
                    if not title:
                        continue

                    raw_hot = hot.get("raw_hot", 0) or hot.get("num", 0)
                    label_name = hot.get("label_name", "")
                    category = hot.get("category", "")

                    items.append(NewsItem(
                        title=title,
                        summary=f"热搜标签: {label_name}" if label_name else "",
                        url=f"https://s.weibo.com/weibo?q=%23{title}%23",
                        source=self.SOURCE_NAME,
                        hot_score=int(raw_hot) if raw_hot else 0,
                        category=category,
                    ))
                    if len(items) >= self.max_items:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 热搜 API 异常: {e}")

        # 方式2：备用热搜榜
        if not items:
            try:
                data = await self.fetch_json(self.BACKUP_URL)
                if data and data.get("data"):
                    band_list = data["data"].get("band_list", [])
                    for hot in band_list[:self.max_items]:
                        title = hot.get("word", "").strip() or hot.get("note", "").strip()
                        if not title:
                            continue
                        raw_hot = hot.get("raw_hot", 0) or hot.get("num", 0)

                        items.append(NewsItem(
                            title=title,
                            summary="",
                            url=f"https://s.weibo.com/weibo?q=%23{title}%23",
                            source=self.SOURCE_NAME,
                            hot_score=int(raw_hot) if raw_hot else 0,
                        ))
                        if len(items) >= self.max_items:
                            break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 备用接口异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
