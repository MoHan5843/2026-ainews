"""科技垂直采集器 — 36Kr + IT之家 + 量子位

专注采集 AI/机器人/芯片/科技前沿新闻，
特别关注 OpenClaw、OpenAI、Claude、GPT、大模型等内容
"""

from src.crawlers.base import BaseCrawler, NewsItem


# OpenClaw / AI 相关高优先关键词（匹配到的优先采集）
AI_PRIORITY_KEYWORDS = [
    "openclaw", "open claw", "openai", "claude", "gpt", "gemini",
    "deepseek", "chatgpt", "copilot", "sora", "midjourney",
    "大模型", "人工智能", "AI", "机器人", "芯片", "半导体",
    "算力", "具身智能", "AGI", "多模态", "智能体", "agent",
    "自动驾驶", "量子计算", "脑机接口", "AIGC",
    "英伟达", "NVIDIA", "台积电", "TSMC", "华为", "苹果",
    "微软", "谷歌", "Meta", "字节", "百度", "阿里", "腾讯",
    "科大讯飞", "商汤", "寒武纪", "中芯国际",
]


def _is_ai_related(title: str, summary: str = "") -> bool:
    """检查标题或摘要是否涉及 AI/科技核心话题"""
    text = (title + " " + summary).lower()
    return any(kw.lower() in text for kw in AI_PRIORITY_KEYWORDS)


class Tech36KrCrawler(BaseCrawler):
    """36Kr 科技快讯

    数据源：36Kr RSS + 快讯 API（备用）
    重点：AI/机器人/芯片/科技前沿
    """

    SOURCE_NAME = "36Kr"
    # 36Kr RSS（主力方案，gateway API 已失效）
    RSS_URL = "https://36kr.com/feed"
    # 备用 RSS
    RSS_URL_BACKUP = "https://36kr.com/feed-article"

    async def crawl(self) -> list[NewsItem]:
        items = []
        ai_items = []  # AI 相关的优先

        # 方式1：RSS Feed（主力方案）
        for rss_url in [self.RSS_URL, self.RSS_URL_BACKUP]:
            try:
                text = await self.fetch(rss_url)
                if text:
                    import re
                    # 解析 RSS XML
                    titles = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', text)
                    if not titles:
                        titles = re.findall(r'<title>(.*?)</title>', text)
                    links = re.findall(r'<link>(https?://(?:www\.)?36kr\.com[^<]+)</link>', text)
                    descs = re.findall(r'<description><!\[CDATA\[(.*?)\]\]></description>', text)

                    for i, title in enumerate(titles[:self.max_items * 2]):
                        title = re.sub(r'<[^>]+>', '', title).strip()
                        if not title or title in ("36氪", "36Kr"):
                            continue

                        url = links[i].strip() if i < len(links) else ""
                        summary = ""
                        if i < len(descs):
                            summary = re.sub(r'<[^>]+>', '', descs[i]).strip()[:200]

                        item = NewsItem(
                            title=title,
                            summary=summary,
                            url=url,
                            source=self.SOURCE_NAME,
                            category="tech",
                        )

                        if _is_ai_related(title, summary):
                            ai_items.append(item)
                        else:
                            items.append(item)

                    if items or ai_items:
                        break  # RSS 成功就不试备用了
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] RSS 异常 ({rss_url}): {e}")

        # 方式2：新浪科技频道快讯（兜底）
        if not items and not ai_items:
            try:
                sina_tech_url = (
                    "https://feed.mix.sina.com.cn/api/roll/get"
                    "?pageid=153&lid=2515&num={count}&page=1"
                )
                data = await self.fetch_json(sina_tech_url.format(count=self.max_items * 2))
                if data:
                    result = data.get("result", {})
                    if result.get("status", {}).get("code") == 0:
                        for news in result.get("data", []):
                            title = news.get("title", "").strip()
                            if not title:
                                continue
                            summary = news.get("intro", "").strip()
                            url = news.get("url", "")

                            item = NewsItem(
                                title=title,
                                summary=summary,
                                url=url,
                                source=f"{self.SOURCE_NAME}(新浪科技)",
                                category="tech",
                            )

                            if _is_ai_related(title, summary):
                                ai_items.append(item)
                            else:
                                items.append(item)
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 新浪科技兜底异常: {e}")

        # AI 相关的排在前面，非 AI 的排后面
        combined = ai_items + items
        combined = combined[:self.max_items]

        if ai_items:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条（其中 AI 相关 {len(ai_items)} 条）")
        else:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条")

        return combined


class ITHomeCrawler(BaseCrawler):
    """IT之家科技新闻

    数据源：IT之家热榜 API
    重点：消费科技、AI、手机、芯片
    """

    SOURCE_NAME = "IT之家"
    # IT之家热榜 API
    API_URL = "https://api.ithome.com/xml/newslist/news.xml"
    # 备用：IT之家排行 API
    HOT_URL = "https://m.ithome.com/api/news/newslistpageget?type=0&page=1&listcount={count}"

    async def crawl(self) -> list[NewsItem]:
        items = []
        ai_items = []

        # 方式1：热榜 API
        try:
            data = await self.fetch_json(
                self.HOT_URL.format(count=self.max_items * 3)
            )
            if data and isinstance(data, dict):
                news_list = data.get("Result", []) or data.get("result", [])
                for news in news_list:
                    title = news.get("title", "").strip() or news.get("Title", "").strip()
                    if not title:
                        continue

                    summary = news.get("description", "").strip() or news.get("Description", "").strip()
                    url = news.get("url", "") or news.get("Url", "")
                    news_id = news.get("newsid", "") or news.get("NewsId", "")
                    if not url and news_id:
                        url = f"https://www.ithome.com/0/{str(news_id)[:3]}/{str(news_id)[3:]}.htm"

                    item = NewsItem(
                        title=title,
                        summary=summary,
                        url=url,
                        source=self.SOURCE_NAME,
                        category="tech",
                    )

                    if _is_ai_related(title, summary):
                        ai_items.append(item)
                    else:
                        items.append(item)

                    if len(ai_items) + len(items) >= self.max_items * 2:
                        break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 热榜接口异常: {e}")

        # 方式2：解析 XML 格式的新闻列表
        if not items and not ai_items:
            try:
                text = await self.fetch(self.API_URL)
                if text:
                    import re
                    # 简单提取 title 和 url
                    titles = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', text)
                    urls = re.findall(r'<link>(https?://[^<]+)</link>', text)
                    descs = re.findall(r'<description><!\[CDATA\[(.*?)\]\]></description>', text)

                    for i, title in enumerate(titles[:self.max_items * 2]):
                        title = title.strip()
                        if not title:
                            continue
                        url = urls[i].strip() if i < len(urls) else ""
                        summary = descs[i].strip() if i < len(descs) else ""

                        item = NewsItem(
                            title=title,
                            summary=summary,
                            url=url,
                            source=self.SOURCE_NAME,
                            category="tech",
                        )

                        if _is_ai_related(title, summary):
                            ai_items.append(item)
                        else:
                            items.append(item)
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] XML 解析异常: {e}")

        # AI 相关优先
        combined = ai_items + items
        combined = combined[:self.max_items]

        if ai_items:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条（其中 AI 相关 {len(ai_items)} 条）")
        else:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条")

        return combined


class QuantumbitCrawler(BaseCrawler):
    """量子位 AI 专业采集器

    数据源：量子位（qbitai.com）RSS（主力） / WP API（备用）
    专注：AI 前沿、大模型、OpenClaw、GPT、AGI、具身智能
    """

    SOURCE_NAME = "量子位"
    # 量子位 RSS（主力方案，WP REST API 已 404）
    RSS_URL = "https://www.qbitai.com/feed"
    # 备用：WP REST API（如果恢复了可用）
    API_URL = "https://www.qbitai.com/wp-json/wp/v2/posts?per_page={count}&_fields=id,title,excerpt,link"

    async def crawl(self) -> list[NewsItem]:
        items = []
        ai_items = []

        # 方式1：RSS Feed（主力方案）
        try:
            text = await self.fetch(self.RSS_URL)
            if text:
                import re
                titles = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', text)
                if not titles:
                    titles = re.findall(r'<title>(.*?)</title>', text)
                links = re.findall(r'<link>(https?://www\.qbitai\.com[^<]+)</link>', text)
                descs = re.findall(r'<description><!\[CDATA\[(.*?)\]\]></description>', text)

                for i, title in enumerate(titles[:self.max_items * 2]):
                    title = re.sub(r'<[^>]+>', '', title).strip()
                    if not title or title == "量子位":
                        continue

                    url = links[i].strip() if i < len(links) else ""
                    summary = ""
                    if i < len(descs):
                        summary = re.sub(r'<[^>]+>', '', descs[i]).strip()[:200]

                    item = NewsItem(
                        title=title,
                        summary=summary,
                        url=url,
                        source=self.SOURCE_NAME,
                        category="tech",
                    )

                    if _is_ai_related(title, summary):
                        ai_items.append(item)
                    else:
                        items.append(item)
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] RSS 解析异常: {e}")

        # 方式2：WP REST API（备用）
        if not items and not ai_items:
            try:
                data = await self.fetch_json(self.API_URL.format(count=self.max_items * 2))
                if data and isinstance(data, list):
                    import re
                    for post in data:
                        title = post.get("title", "")
                        if isinstance(title, dict):
                            title = title.get("rendered", "")
                        title = re.sub(r'<[^>]+>', '', str(title)).strip()
                        if not title:
                            continue

                        summary = post.get("excerpt", "")
                        if isinstance(summary, dict):
                            summary = summary.get("rendered", "")
                        summary = re.sub(r'<[^>]+>', '', str(summary)).strip()[:200]

                        url = post.get("link", "")

                        item = NewsItem(
                            title=title,
                            summary=summary,
                            url=url,
                            source=self.SOURCE_NAME,
                            category="tech",
                        )

                        if _is_ai_related(title, summary):
                            ai_items.append(item)
                        else:
                            items.append(item)
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] API 异常: {e}")

        # AI 相关优先
        combined = ai_items + items
        combined = combined[:self.max_items]

        if ai_items:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条（其中 AI 相关 {len(ai_items)} 条）")
        else:
            print(f"[{self.SOURCE_NAME}] 采集到 {len(combined)} 条")

        return combined
