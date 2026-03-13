# 爬虫开发指南

## 新增爬虫的标准流程

### 第一步：创建爬虫文件

在 `src/crawlers/` 目录下创建新文件，继承 `BaseCrawler`：

```python
"""新闻源名称 爬虫"""
from .base import BaseCrawler, NewsItem

class NewSourceCrawler(BaseCrawler):
    """新闻源名称采集器"""

    def __init__(self):
        super().__init__("新闻源名称")  # source 标识

    async def crawl(self, max_items: int = 10) -> list[NewsItem]:
        """采集新闻列表"""
        try:
            url = "https://api.example.com/news"
            data = await self.fetch_json(url)

            news_list = []
            for item in data[:max_items]:
                news = NewsItem(
                    title=item["title"],
                    url=item.get("url", ""),
                    summary=item.get("summary", ""),
                    source=self.source_name,
                )
                news_list.append(news)

            return news_list

        except Exception as e:
            print(f"[{self.source_name}] 采集失败: {e}")
            return []
```

### 第二步：注册到配置文件

在 `config/config.yaml` 的 `crawlers` 段添加：

```yaml
crawlers:
  # ... 已有配置 ...
  new_source:
    enabled: true
    max_items: 10
```

### 第三步：注册到主流程

在 `main.py` 的 `multi_source_crawl()` 函数中添加：

```python
from src.crawlers.new_source import NewSourceCrawler

# 在 tasks 列表中添加
if cfg_crawlers.get("new_source", {}).get("enabled", True):
    max_items = cfg_crawlers.get("new_source", {}).get("max_items", 10)
    tasks.append(("新闻源名称", NewSourceCrawler().crawl(max_items)))
```

### 第四步：测试验证

```bash
# 单独测试爬虫
python3 -c "
import asyncio
from src.crawlers.new_source import NewSourceCrawler
async def test():
    crawler = NewSourceCrawler()
    news = await crawler.crawl(5)
    for n in news:
        print(f'[{n.source}] {n.title}')
asyncio.run(test())
"
```

## BaseCrawler 提供的方法

| 方法 | 说明 |
|------|------|
| `fetch(url, **kwargs)` | HTTP GET 请求，返回响应文本 |
| `fetch_json(url, **kwargs)` | HTTP GET 请求，返回解析后的JSON |
| `self.source_name` | 新闻源标识名 |

内部使用 `httpx.AsyncClient`，超时30秒，自动处理编码。

## 兜底机制设计模式

当主数据源不稳定时，实现主备双通道：

```python
async def crawl(self, max_items: int = 10) -> list[NewsItem]:
    # 主通道
    try:
        news = await self._crawl_primary(max_items)
        if news:
            return news
    except Exception as e:
        print(f"[{self.source_name}] 主通道失败: {e}")

    # 兜底通道
    try:
        print(f"[{self.source_name}] 切换到兜底通道")
        return await self._crawl_fallback(max_items)
    except Exception as e:
        print(f"[{self.source_name}] 兜底通道也失败: {e}")
        return []
```

参考实现：`wsj.py`（WSJ RSS → 新浪环球兜底）、`cctv.py`（央视RSS → 新浪时政兜底）

## RSS 源爬虫模式

使用 `feedparser` 解析 RSS/Atom feed：

```python
import feedparser

async def crawl(self, max_items: int = 10) -> list[NewsItem]:
    text = await self.fetch("https://example.com/rss.xml")
    feed = feedparser.parse(text)

    news_list = []
    for entry in feed.entries[:max_items]:
        news = NewsItem(
            title=entry.get("title", ""),
            url=entry.get("link", ""),
            summary=entry.get("summary", "")[:200],
            source=self.source_name,
        )
        news_list.append(news)
    return news_list
```

## 常见问题

| 问题 | 解决方案 |
|------|----------|
| API 返回 403/406 | 添加 User-Agent 和 Referer 头 |
| 数据格式变更 | 添加 try-except + 日志，不要让单个源影响全局 |
| 接口限流 | 控制 max_items，添加重试逻辑 |
| RSS 404 | 实现兜底通道 |
| 编码问题 | BaseCrawler 已处理，如有特殊编码可在 fetch() 指定 |
