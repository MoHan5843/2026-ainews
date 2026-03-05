"""爬虫基类"""

import httpx
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class NewsItem:
    """新闻条目数据结构"""
    title: str
    summary: str = ""
    url: str = ""
    source: str = ""
    hot_score: int = 0
    category: str = ""
    crawled_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    image_url: str = ""

    def __repr__(self):
        return f"[{self.source}] {self.title} (热度:{self.hot_score})"


class BaseCrawler:
    """爬虫基类"""

    SOURCE_NAME = "base"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    def __init__(self, max_items: int = 10):
        self.max_items = max_items

    async def fetch(self, url: str, **kwargs) -> Optional[str]:
        """发起 HTTP 请求"""
        try:
            async with httpx.AsyncClient(
                headers=self.HEADERS,
                follow_redirects=True,
                timeout=15.0,
            ) as client:
                resp = await client.get(url, **kwargs)
                resp.raise_for_status()
                return resp.text
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 请求失败: {e}")
            return None

    async def fetch_json(self, url: str, **kwargs) -> Optional[dict]:
        """发起请求并解析 JSON"""
        try:
            async with httpx.AsyncClient(
                headers=self.HEADERS,
                follow_redirects=True,
                timeout=15.0,
            ) as client:
                resp = await client.get(url, **kwargs)
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 请求失败: {e}")
            return None

    async def crawl(self) -> list[NewsItem]:
        """采集入口，子类必须实现"""
        raise NotImplementedError
