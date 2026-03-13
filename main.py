"""主流程入口 - 支持分步执行

核心改造：
1. 多源采集（15个新闻源：新浪财经/腾讯/人民日报/澎湃/华尔街日报/微博/抖音/小红书/新闻联播
              + 36Kr/IT之家/量子位 + A股快评/北向南向资金/黄金行情）
2. 敏感话题过滤（关键词 + 正则多层拦截）
3. 增强筛选（多维度综合评分，聚焦科技/财经，优中选优，OpenClaw 等 AI 关键词加分）
4. 分类生成卡片（科技/财经分别生成，每张限6条，适配小红书图文）
"""

import os
import sys
import asyncio
import yaml
from dotenv import load_dotenv

from src.crawlers.tencent import TencentCrawler
from src.crawlers.sina_finance import SinaFinanceCrawler
from src.crawlers.peoples_daily import PeoplesDailyCrawler
from src.crawlers.pengpai import PengpaiCrawler
from src.crawlers.wsj import WSJCrawler
from src.crawlers.weibo import WeiboCrawler
from src.crawlers.douyin import DouyinCrawler
from src.crawlers.xiaohongshu_hot import XiaohongshuHotCrawler
from src.crawlers.cctv import CCTVCrawler
from src.crawlers.tech36kr import Tech36KrCrawler, ITHomeCrawler, QuantumbitCrawler
from src.crawlers.stock_finance import AStockCrawler, NorthSouthFundCrawler, GoldPriceCrawler
from src.processor.dedup import dedup_news
from src.processor.filter import filter_news
from src.processor.ai_filter import ai_filter_news
from src.processor.sensitive_filter import filter_sensitive_news
from src.storage.database import Database
from src.generator.rewriter import Rewriter
from src.generator.cover import CoverGenerator
from src.generator.card import CardGenerator
from src.publisher.xiaohongshu import XiaohongshuPublisher
from src.notifier.feishu import FeishuNotifier
from src.memory.memory_store import MemoryStore
from src.memory.analyzer import MemoryAnalyzer
from src.memory.trend_radar import TrendRadar, print_topic_candidates

load_dotenv()


def wait_for_network(max_wait: int = 180, interval: int = 5) -> bool:
    """等待网络就绪（Python 层面检测，比 shell curl 更可靠）

    Args:
        max_wait: 最大等待时间（秒），默认3分钟
        interval: 每次检测间隔（秒）

    Returns:
        True 表示网络已就绪，False 表示超时仍无网络
    """
    import time
    import urllib.request
    import urllib.error

    test_urls = [
        "https://www.baidu.com",
        "https://www.qq.com",
        "https://finance.sina.com.cn",
    ]

    attempts = max_wait // interval
    for i in range(1, attempts + 1):
        for url in test_urls:
            try:
                req = urllib.request.Request(url, method="HEAD")
                urllib.request.urlopen(req, timeout=5)
                print(f"✅ 网络就绪（第{i}次检测，via {url}）")
                return True
            except Exception:
                continue
        print(f"⏳ 等待网络连接... 第{i}/{attempts}次，{interval}秒后重试")
        time.sleep(interval)

    print(f"❌ 网络检测超时（等待 {max_wait} 秒），放弃执行")
    return False


def load_config() -> dict:
    with open("config/config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _update_env_value(key: str, value: str):
    """更新 .env 文件中的指定键值"""
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    updated = False
    for i, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            updated = True
            break
    if not updated:
        lines.append(f"{key}={value}\n")
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)


# ============================================================
# 步骤1：采集新闻并展示列表
# ============================================================
async def step_crawl(config: dict):
    """采集腾讯新闻热点，打印列表供用户选择"""
    print("\n" + "=" * 50)
    print("📡 步骤1：采集腾讯新闻热点")
    print("=" * 50)

    cc = config.get("crawlers", {}).get("tencent", {})
    crawler = TencentCrawler(max_items=cc.get("max_items", 10))
    all_news = await crawler.crawl()

    if not all_news:
        print("未采集到任何新闻")
        return

    fc = config.get("filter", {})
    all_news = dedup_news(all_news)
    all_news = filter_news(
        all_news,
        keywords=fc.get("keywords") or None,
        exclude_keywords=fc.get("exclude_keywords") or None,
    )

    if not all_news:
        print("过滤后无可用新闻")
        return

    print(f"\n{'─' * 50}")
    print(f"📋 腾讯新闻热点 TOP {len(all_news)}：")
    print(f"{'─' * 50}")
    for i, news in enumerate(all_news):
        hot = f"🔥{news.hot_score}" if news.hot_score else ""
        print(f"  [{i + 1:2d}] {news.title}  {hot}")
    print(f"{'─' * 50}")
    print("\n请用 --pick N 选择新闻，例如：python3 main.py --pick 3")


# ============================================================
# 步骤2：选择新闻 + AI改写 + 生成封面图
# ============================================================
async def step_pick_and_prepare(config: dict, db: Database, pick: int):
    """选择指定编号的新闻，进行改写和封面图生成"""
    # 2a. 采集并选择
    print("\n" + "=" * 50)
    print(f"📡 采集新闻并选择第 {pick} 条")
    print("=" * 50)

    cc = config.get("crawlers", {}).get("tencent", {})
    crawler = TencentCrawler(max_items=cc.get("max_items", 10))
    all_news = await crawler.crawl()

    if not all_news:
        print("未采集到任何新闻")
        return

    fc = config.get("filter", {})
    all_news = dedup_news(all_news)
    all_news = filter_news(
        all_news,
        keywords=fc.get("keywords") or None,
        exclude_keywords=fc.get("exclude_keywords") or None,
    )

    if pick < 1 or pick > len(all_news):
        print(f"编号 {pick} 超出范围（共 {len(all_news)} 条），请重新选择")
        return

    selected = all_news[pick - 1]
    print(f"  ✓ 已选择: {selected.title}")

    # 入库并获取 ID（无论新旧都拿到 ID）
    news_id = db.save_or_get_id(selected)
    print(f"  入库 ID: {news_id}")

    # 重置该条新闻的状态，确保重新改写和生成封面
    db.reset_for_rewrite(news_id)

    # 2b. AI 改写
    print("\n" + "=" * 50)
    print("✍️  AI 内容改写")
    print("=" * 50)

    ac = config.get("ai", {})
    rewriter = Rewriter(
        model=ac.get("model", "deepseek-chat"),
        temperature=ac.get("temperature", 0.7),
        max_tokens=ac.get("max_tokens", 1000),
    )

    news = db.get_by_id(news_id)
    result = await rewriter.rewrite(news["title"], news["summary"])
    db.update_rewritten(news_id, result["title"], result["content"])
    print(f"  改写完成: {result['title']}")

    # 2c. 生成封面图
    print("\n" + "=" * 50)
    print("🎨 AI 生成封面图")
    print("=" * 50)

    generator = CoverGenerator()
    cover_path = await generator.generate(
        title=result["title"],
        content=result.get("content", ""),
        news_id=news_id,
    )
    db.update_cover(news_id, cover_path)

    # 2d. 预览结果
    print("\n" + "=" * 50)
    print("📋 准备就绪，待发布内容预览：")
    print("=" * 50)
    news = db.get_by_id(news_id)
    print(f"  标题: {news['rewritten_title']}")
    print(f"  封面: {news.get('cover_path', '无')}")
    print(f"  正文: {news['rewritten_content'][:100]}...")
    print("\n确认无误后，用 --go 发布：python3 main.py --go")


# ============================================================
# 步骤3：发布到小红书
# ============================================================
async def step_publish(config: dict, db: Database):
    """发布待发布内容到小红书"""
    print("\n" + "=" * 50)
    print("📤 发布到小红书")
    print("=" * 50)

    unpublished = db.get_unpublished(limit=1)
    if not unpublished:
        print("没有待发布的内容，请先用 --pick N 准备内容")
        return

    news = unpublished[0]
    if not news.get("cover_path"):
        print(f"  封面图缺失，无法发布: {news['rewritten_title']}")
        return

    print(f"  即将发布: {news['rewritten_title']}")

    publisher = XiaohongshuPublisher()
    try:
        await publisher.start()
        success = await publisher.publish(
            title=news["rewritten_title"],
            content=news["rewritten_content"],
            cover_path=news["cover_path"],
            auto_publish=True,
        )
        if success:
            db.mark_published(news["id"])
            print("  ✅ 发布成功")
        else:
            print("  ❌ 发布失败")
    finally:
        await publisher.close()


# ============================================================
# 步骤3（替代）：填写内容但不发布，等用户手动确认
# ============================================================
async def step_preview(config: dict, db: Database):
    """在浏览器中填写内容但不点发布，让用户手动确认"""
    print("\n" + "=" * 50)
    print("👀 预览模式：填写内容到小红书，不自动发布")
    print("=" * 50)

    unpublished = db.get_unpublished(limit=1)
    if not unpublished:
        print("没有待发布的内容，请先用 --pick N 准备内容")
        return

    news = unpublished[0]
    if not news.get("cover_path"):
        print(f"  封面图缺失: {news['rewritten_title']}")
        return

    print(f"  即将预览: {news['rewritten_title']}")

    publisher = XiaohongshuPublisher()
    try:
        await publisher.start()
        # auto_publish=False: 填写完内容后不自动点发布
        success = await publisher.publish(
            title=news["rewritten_title"],
            content=news["rewritten_content"],
            cover_path=news["cover_path"],
            auto_publish=False,
        )
        if success:
            db.mark_published(news["id"])
            print("  ✅ 发布成功")
        else:
            print("  ℹ️  内容已填写到浏览器，请手动确认发布")
    finally:
        await publisher.close()


# ============================================================
# 多源采集引擎
# ============================================================
async def multi_source_crawl(config: dict) -> list:
    """多源并行采集新闻

    新闻源优先级：
    - 主力财经源：新浪财经、华尔街日报（专业财经内容）
    - A 股数据源：A 股快评、北向/南向资金、黄金行情（实时行情数据）
    - 科技垂直源：36Kr、IT之家、量子位（AI/科技前沿，OpenClaw 优先）
    - 热点源：腾讯新闻、微博热搜、抖音热榜（热度参考）
    - 权威源：人民日报、新闻联播（国家政策/经济导向）
    - 深度源：澎湃新闻（调查报道）
    - 平台源：小红书热搜（了解目标平台关注点）
    """
    crawlers_config = config.get("crawlers", {})
    all_news = []
    tasks = []

    # 定义所有采集器（15 个新闻源）
    crawler_defs = [
        # 主力财经源
        ("sina_finance", lambda c: SinaFinanceCrawler(max_items=c.get("max_items", 20))),
        # A 股数据源（实时行情 + 资金流向）
        ("a_stock", lambda c: AStockCrawler(max_items=c.get("max_items", 10))),
        ("north_south_fund", lambda c: NorthSouthFundCrawler(max_items=c.get("max_items", 5))),
        ("gold_price", lambda c: GoldPriceCrawler(max_items=c.get("max_items", 5))),
        # 科技垂直源（OpenClaw/AI 优先）
        ("tech_36kr", lambda c: Tech36KrCrawler(max_items=c.get("max_items", 15))),
        ("ithome", lambda c: ITHomeCrawler(max_items=c.get("max_items", 10))),
        ("quantumbit", lambda c: QuantumbitCrawler(max_items=c.get("max_items", 10))),
        # 热点源
        ("tencent", lambda c: TencentCrawler(max_items=c.get("max_items", 15))),
        ("peoples_daily", lambda c: PeoplesDailyCrawler(max_items=c.get("max_items", 10))),
        ("pengpai", lambda c: PengpaiCrawler(max_items=c.get("max_items", 15))),
        ("wsj", lambda c: WSJCrawler(max_items=c.get("max_items", 10))),
        ("weibo", lambda c: WeiboCrawler(max_items=c.get("max_items", 15))),
        ("douyin", lambda c: DouyinCrawler(max_items=c.get("max_items", 10))),
        ("xiaohongshu_hot", lambda c: XiaohongshuHotCrawler(max_items=c.get("max_items", 10))),
        ("cctv", lambda c: CCTVCrawler(max_items=c.get("max_items", 10))),
    ]

    async def crawl_source(name, factory, cfg):
        """单个源的采集（异常不影响其他源）"""
        try:
            crawler = factory(cfg)
            result = await crawler.crawl()
            return result
        except Exception as e:
            print(f"  ⚠️ [{name}] 采集异常: {e}")
            return []

    # 并行采集所有启用的源，同时记录名称用于统计
    task_names = []
    for name, factory in crawler_defs:
        cfg = crawlers_config.get(name, {})
        if cfg.get("enabled", True):  # 默认启用
            tasks.append(crawl_source(name, factory, cfg))
            task_names.append(name)

    sources_stats = {}   # 各源采集数量
    failed_sources = []  # 失败的源

    if tasks:
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=90,  # 所有爬虫总超时 90 秒
            )
        except asyncio.TimeoutError:
            print("  ⏰ 采集总超时（90s），使用已采集到的数据")
            results = []
        for i, result in enumerate(results):
            name = task_names[i] if i < len(task_names) else f"unknown_{i}"
            if isinstance(result, list):
                all_news.extend(result)
                sources_stats[name] = len(result)
            elif isinstance(result, Exception):
                print(f"  ⚠️ 采集异常: {result}")
                failed_sources.append(name)
                sources_stats[name] = 0

    return all_news, sources_stats, failed_sources


# ============================================================
# 每日新闻知识卡片（核心流程：分类生成）
# ============================================================
async def step_card(config: dict) -> bool:
    """多源采集 → 敏感过滤 → AI 智能筛选 → 分类生成财经/科技知识卡片

    流程：
    1. 多源并行采集（15 个新闻源，含 A 股/资金流向/黄金 + 科技垂直源）
    2. 基础过滤（去重 + 排除关键词）
    3. 敏感话题过滤（关键词 + 正则）
    4. AI 多维度评分筛选（聚焦科技/财经，OpenClaw 等加分，优中选优）
    5. 按科技/财经分类，每类最多6条
    6. 分别生成对应的双图卡片

    Returns:
        True 表示至少生成了1组卡片，False 表示失败（采集为空/新闻不足等）
    """
    print("\n" + "=" * 50)
    print("📰 生成每日财经科技知识卡片（分类版）")
    print("=" * 50)

    # ── 1. 多源并行采集 ──
    print("\n🔗 启动多源并行采集...")
    all_news, sources_stats, failed_sources = await multi_source_crawl(config)

    if not all_news:
        print("未采集到任何新闻")
        return False

    print(f"\n📡 共采集 {len(all_news)} 条原始新闻")

    # 记录采集元数据（供记忆系统使用）
    step_card._crawl_meta = {
        "total_crawled": len(all_news),
        "sources_stats": sources_stats,
        "failed_sources": failed_sources,
    }

    # ── 2. 基础过滤（去重 + 排除关键词） ──
    fc = config.get("filter", {})
    all_news = dedup_news(all_news)
    after_dedup_count = len(all_news)
    all_news = filter_news(
        all_news,
        keywords=fc.get("keywords") or None,
        exclude_keywords=fc.get("exclude_keywords") or None,
    )
    print(f"\n📋 基础过滤后剩余 {len(all_news)} 条")

    # ── 3. 敏感话题过滤 ──
    print("\n🛡️ 敏感话题过滤：")
    all_news = filter_sensitive_news(all_news)
    after_sensitive_count = len(all_news)
    print(f"📋 敏感过滤后剩余 {len(all_news)} 条")

    if len(all_news) < 5:
        print(f"新闻数量不足（仅 {len(all_news)} 条），至少需要 5 条")
        return False

    # ── 4. 提取「保底内容」——特定来源必须入选对应分类卡片 ──
    # A 股快评 / 资金流向 / 黄金行情 → 财经卡片保底
    # AI/OpenClaw 相关 → 科技卡片保底
    guaranteed_finance = []  # 财经保底
    guaranteed_tech = []     # 科技保底
    remaining_news = []      # 其余送 AI 筛选

    # AI/科技高优关键词
    ai_keywords = [
        "openclaw", "open claw", "openai", "claude", "gpt", "gemini",
        "deepseek", "chatgpt", "copilot", "sora", "midjourney",
        "大模型", "人工智能", "机器人", "芯片", "半导体", "算力",
        "具身智能", "AGI", "多模态", "智能体", "agent", "AIGC",
    ]
    # 财经数据关键词
    finance_data_keywords = [
        "A股", "上证", "深证", "创业板", "三大指数",
        "北向资金", "南向资金", "沪股通", "深股通", "港股通", "外资流",
        "资金流向", "主力资金", "板块资金",
        "黄金价格", "现货黄金", "COMEX黄金", "金价", "黄金",
        "大宗商品", "原油", "期货",
    ]

    for news in all_news:
        title = news.title.lower() if news.title else ""
        summary = (news.summary or "").lower()
        source = getattr(news, "source", "")
        text = title + " " + summary + " " + source.lower()

        # 财经数据类保底
        if any(kw.lower() in text for kw in finance_data_keywords):
            if len(guaranteed_finance) < 4:  # 保底最多 4 条
                guaranteed_finance.append(news)
                news.category = "财经"
                continue

        # AI/科技类保底
        if any(kw.lower() in text for kw in ai_keywords):
            if len(guaranteed_tech) < 4:  # 保底最多 4 条
                guaranteed_tech.append(news)
                news.category = "科技"
                continue

        remaining_news.append(news)

    if guaranteed_finance:
        print(f"\n💰 财经保底内容（{len(guaranteed_finance)} 条）：")
        for news in guaranteed_finance:
            print(f"  📌 [{getattr(news, 'source', '')}] {news.title}")
    if guaranteed_tech:
        print(f"\n🔬 科技保底内容（{len(guaranteed_tech)} 条）：")
        for news in guaranteed_tech:
            print(f"  📌 [{getattr(news, 'source', '')}] {news.title}")

    # ── 5. AI 智能筛选剩余内容 ──
    af = fc.get("ai_filter", {})
    if af.get("enabled", True) and remaining_news:
        print(f"\n🤖 AI 多维度筛选（{len(remaining_news)} 条待评分）：")
        min_score = af.get("min_score", 6.0)
        # 取前 50 条送去评分
        candidates = remaining_news[:50]
        remaining_news = await ai_filter_news(candidates, min_score=min_score, top_n=12)

    # 合并保底 + AI 筛选结果
    all_news = guaranteed_finance + guaranteed_tech + remaining_news

    # 记录筛选元数据（供记忆系统使用）
    step_card._filter_meta = {
        "after_dedup": after_dedup_count,
        "after_sensitive": after_sensitive_count,
        "after_ai_filter": len(all_news),
    }

    if len(all_news) < 3:
        print(f"筛选后新闻不足（仅 {len(all_news)} 条），请降低 min_score 或增加数据源")
        return False

    # ── 6. 按科技/财经分类 ──
    tech_news = []
    finance_news = []
    other_news = []

    for news in all_news:
        category = getattr(news, "category", "")
        if category == "科技":
            tech_news.append(news)
        elif category == "财经":
            finance_news.append(news)
        elif category == "科技财经":
            # 两边都放（让两张卡片都有料）
            if len(tech_news) <= len(finance_news):
                tech_news.append(news)
            else:
                finance_news.append(news)
        else:
            other_news.append(news)

    # 如果某个分类不足，用 other 补充
    max_per_card = config.get("card", {}).get("max_items_per_card", 6)
    if len(tech_news) < max_per_card and other_news:
        shortage = max_per_card - len(tech_news)
        tech_news.extend(other_news[:shortage])
        other_news = other_news[shortage:]
    if len(finance_news) < max_per_card and other_news:
        shortage = max_per_card - len(finance_news)
        finance_news.extend(other_news[:shortage])

    # 限制每类最多 max_per_card 条
    tech_news = tech_news[:max_per_card]
    finance_news = finance_news[:max_per_card]

    print(f"\n📊 分类结果: 科技 {len(tech_news)} 条 | 财经 {len(finance_news)} 条")

    # 记录分类元数据（供记忆系统使用）
    step_card._category_meta = {
        "tech_count": len(tech_news),
        "finance_count": len(finance_news),
    }

    # 打印选定的新闻
    if tech_news:
        print(f"\n🔬 科技类新闻：")
        for i, news in enumerate(tech_news):
            src = getattr(news, "source", "")
            print(f"  [{i + 1}] [{src}] {news.title}")
    if finance_news:
        print(f"\n💰 财经类新闻：")
        for i, news in enumerate(finance_news):
            src = getattr(news, "source", "")
            print(f"  [{i + 1}] [{src}] {news.title}")

    # ── 7. 解析命令行主题参数 ──
    args = sys.argv[1:]
    theme = "light"
    if "--theme" in args:
        try:
            idx = args.index("--theme")
            theme = args[idx + 1]
        except (IndexError, ValueError):
            pass

    generator = CardGenerator()
    all_results = []

    # ── 8. 分别生成卡片 ──
    # 科技卡片
    if len(tech_news) >= 3:
        print(f"\n{'=' * 40}")
        print("🔬 生成科技卡片...")
        tech_dicts = [
            {"title": n.title, "summary": n.summary, "url": n.url, "category": "科技"}
            for n in tech_news
        ]
        tech_result = await generator.generate(tech_dicts, theme=theme, category="科技", max_items=max_per_card)
        if tech_result and (tech_result.get("cover_path") or tech_result.get("detail_path")):
            all_results.append(tech_result)
            _print_card_result(tech_result, "科技")
    else:
        print(f"\n⚠️ 科技类新闻不足 3 条，跳过科技卡片")

    # 财经卡片
    if len(finance_news) >= 3:
        print(f"\n{'=' * 40}")
        print("💰 生成财经卡片...")
        finance_dicts = [
            {"title": n.title, "summary": n.summary, "url": n.url, "category": "财经"}
            for n in finance_news
        ]
        finance_result = await generator.generate(finance_dicts, theme=theme, category="财经", max_items=max_per_card)
        if finance_result and (finance_result.get("cover_path") or finance_result.get("detail_path")):
            all_results.append(finance_result)
            _print_card_result(finance_result, "财经")
    else:
        print(f"\n⚠️ 财经类新闻不足 3 条，跳过财经卡片")

    # 如果两个分类都不够，合并生成一张综合卡片
    if not all_results:
        print("\n📰 分类不足，生成综合卡片...")
        combined = tech_news + finance_news + other_news
        combined = combined[:max_per_card]
        combined_dicts = [
            {"title": n.title, "summary": n.summary, "url": n.url}
            for n in combined
        ]
        combined_result = await generator.generate(combined_dicts, theme=theme, max_items=max_per_card)
        if combined_result and (combined_result.get("cover_path") or combined_result.get("detail_path")):
            all_results.append(combined_result)
            _print_card_result(combined_result, "综合")

    # 保存钩子标题文件（供发布流程读取）
    for result in all_results:
        if result.get("hook_title") and result.get("detail_path"):
            detail_path = result["detail_path"]
            basename = os.path.basename(detail_path).replace("card_", "").replace(".png", "")
            hook_file = os.path.join("data/covers", f"hook_{basename}.txt")
            with open(hook_file, "w", encoding="utf-8") as f:
                f.write(result["hook_title"])

    if all_results:
        print(f"\n{'=' * 50}")
        print(f"✅ 共生成 {len(all_results)} 组卡片！")
        print(f"{'=' * 50}")

        # 记录卡片内容元数据（供记忆系统使用）
        step_card._card_results = all_results
        # 记录新闻条目（供记忆系统存储内容详情）
        step_card._news_data = {
            "tech_news": [{"title": n.title, "summary": n.summary, "source": getattr(n, "source", "")}
                          for n in tech_news],
            "finance_news": [{"title": n.title, "summary": n.summary, "source": getattr(n, "source", "")}
                             for n in finance_news],
        }
        return True
    else:
        print("\n❌ 卡片生成失败")
        return False


def _print_card_result(result: dict, label: str):
    """打印单组卡片生成结果"""
    cat_emoji = {"科技": "🔬", "财经": "💰"}.get(label, "📰")
    print(f"\n{cat_emoji} [{label}] 卡片生成完成：")
    if result.get("cover_path"):
        print(f"   🎯 钩子封面: {result['cover_path']}")
    if result.get("detail_path"):
        print(f"   📋 详情卡片: {result['detail_path']}")
    if result.get("hook_title"):
        print(f"   📌 发布标题: {result['hook_title']}")
    if result.get("copy_text"):
        print(f"\n📋 配套文案：")
        print(f"{'─' * 40}")
        print(result["copy_text"])
        print(f"{'─' * 40}")


# ============================================================
# 卡片发布到小红书（支持多组卡片）
# ============================================================
async def step_card_publish(auto_mode: bool = False) -> list:
    """将最新生成的科技+财经卡片分别发布到小红书（2 篇笔记）

    Args:
        auto_mode: 定时任务模式。True 时发布完自动关闭浏览器；False 时保留浏览器。

    Returns:
        发布结果列表 [{"label": "科技", "title": "...", "success": True}, ...]
    """
    import glob
    from datetime import datetime

    print("\n" + "=" * 50)
    print("📤 发布每日新闻卡片到小红书（科技 + 财经各一篇）")
    print("=" * 50)

    covers_dir = "data/covers"
    today_prefix = datetime.now().strftime("%Y%m%d")

    # 查找今天生成的所有卡片
    card_pngs = sorted(glob.glob(os.path.join(covers_dir, "card_*.png")))
    cover_pngs = sorted(glob.glob(os.path.join(covers_dir, "cover_*.png")))

    if not card_pngs:
        print("❌ 未找到卡片图片，请先用 --card 生成")
        return []

    # 按分类归组：找今天最新的科技卡片和财经卡片
    latest_tech_card = None
    latest_finance_card = None
    for card in reversed(card_pngs):
        bn = os.path.basename(card)
        if today_prefix not in bn:
            continue
        if "科技" in bn and not latest_tech_card:
            latest_tech_card = card
        elif "财经" in bn and not latest_finance_card:
            latest_finance_card = card
        if latest_tech_card and latest_finance_card:
            break

    # 兜底：如果没带分类后缀，取最新的
    if not latest_tech_card and not latest_finance_card:
        latest_card = card_pngs[-1]
        latest_finance_card = latest_card

    # 构建每篇笔记的发布数据
    publish_tasks = []

    for label, card_path in [("科技", latest_tech_card), ("财经", latest_finance_card)]:
        if not card_path:
            print(f"  ⚠️ 未找到{label}卡片，跳过")
            continue

        card_basename = os.path.basename(card_path).replace("card_", "").replace(".png", "")

        # 找配套封面
        cover_path = os.path.join(covers_dir, f"cover_{card_basename}.png")
        if not os.path.exists(cover_path):
            cover_path = card_path  # 没有封面就用卡片本身

        # 找配套文案
        txt_path = os.path.join(covers_dir, f"card_{card_basename}.txt")
        copy_text = ""
        if os.path.exists(txt_path):
            with open(txt_path, "r", encoding="utf-8") as f:
                copy_text = f.read()

        # 找 hook 标题
        hook_path = os.path.join(covers_dir, f"hook_{card_basename}.txt")
        if os.path.exists(hook_path):
            with open(hook_path, "r", encoding="utf-8") as f:
                title = f.read().strip()[:20]
        else:
            today_str = datetime.now().strftime("%m.%d")
            title = f"今日{label}热点 {today_str}"

        # 图片列表：封面 + 详情卡片（共 2 张）
        image_list = []
        if os.path.exists(cover_path) and cover_path != card_path:
            image_list.append(cover_path)
        image_list.append(card_path)

        publish_tasks.append({
            "label": label,
            "title": title,
            "content": copy_text[:1000],
            "images": image_list,
        })

    if not publish_tasks:
        print("❌ 没有可发布的卡片")
        return []

    # 打印发布预览
    for task in publish_tasks:
        print(f"\n  {'🔬' if task['label'] == '科技' else '💰'} {task['label']}笔记:")
        print(f"    📌 标题: {task['title']}")
        print(f"    📸 图片: {len(task['images'])} 张")
        for i, img in enumerate(task['images']):
            print(f"       图{i+1}: {os.path.basename(img)}")

    # 发布结果收集
    publish_results = []

    # 依次发布每篇笔记（自动发布 + 选择合集）
    publisher = XiaohongshuPublisher()
    try:
        await publisher.start()

        for i, task in enumerate(publish_tasks):
            is_last = (i == len(publish_tasks) - 1)
            print(f"\n{'=' * 40}")
            print(f"📤 正在发布第 {i+1}/{len(publish_tasks)} 篇：{task['label']}笔记")
            print(f"{'=' * 40}")

            first_image = task["images"][0]
            extra_images = task["images"][1:] if len(task["images"]) > 1 else None

            # auto_mode 下最后一篇也不保留浏览器；手动模式下最后一篇保留
            keep_open = (not auto_mode) and is_last

            success = await publisher.publish(
                title=task["title"],
                content=task["content"],
                cover_path=first_image,
                image_paths=extra_images,
                auto_publish=True,
                collection_name="每日热点快讯",
                keep_browser_open=keep_open,
            )

            publish_results.append({
                "label": task["label"],
                "title": task["title"],
                "content_preview": task["content"][:80],
                "success": success,
                "images": task["images"],
            })

            if success:
                print(f"  ✅ {task['label']}笔记发布成功！")
            else:
                print(f"  ⚠️ {task['label']}笔记发布可能有问题，请手动检查")

            # 如果还有下一篇，导航到新发布页
            if not is_last:
                print(f"\n  ⏳ 准备发布下一篇...")
                await asyncio.sleep(5)
                # 在同一浏览器中打开新的发布页面
                need_restart = False
                try:
                    # 检查 page 是否仍然可用
                    if publisher.page.is_closed():
                        need_restart = True
                    else:
                        await publisher.page.goto(
                            publisher.PUBLISH_URL,
                            wait_until="domcontentloaded",
                            timeout=30000,
                        )
                        await asyncio.sleep(5)
                except Exception as nav_err:
                    print(f"  ⚠️ 导航失败: {nav_err}")
                    need_restart = True

                if need_restart:
                    print(f"  🔄 重新启动浏览器...")
                    try:
                        await publisher.close()
                    except Exception:
                        pass
                    publisher = XiaohongshuPublisher()
                    await publisher.start()

        if not auto_mode:
            # 手动模式：最后一篇发布完毕，保留浏览器打开
            print("\n" + "=" * 50)
            print("🎉 所有笔记发布完毕！浏览器保持打开，可继续操作。")
            print("   关闭浏览器窗口即可退出程序。")
            print("=" * 50)
            try:
                await publisher.page.wait_for_event("close", timeout=0)
            except Exception:
                pass
            publisher._closed_by_user = True
        else:
            # 定时模式：自动关闭
            print("\n🎉 所有笔记发布完毕（定时任务模式，自动关闭浏览器）")

    finally:
        try:
            await publisher.close()
        except Exception:
            pass

    return publish_results


# ============================================================
# 定时任务：采集 + 生成卡片 + 发布 + 飞书通知（全自动）
# ============================================================
async def scheduled_task(config: dict, schedule_time: str = ""):
    """定时执行的完整任务流程（含记忆系统记录）

    Args:
        config: 配置
        schedule_time: 时段描述（如 "早8点"、"午间11:30"、"晚6点"）
    """
    from datetime import datetime

    print("\n" + "🔔" * 25)
    print(f"⏰ 定时任务触发：{schedule_time}")
    print(f"   当前时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("🔔" * 25)

    publish_results = []

    # 初始化记忆系统
    db_path = config.get("database", {}).get("path", "data/ainews.db")
    memory = MemoryStore(db_path)
    analyzer = MemoryAnalyzer(memory)
    session_id = memory.start_session(schedule_time)
    print(f"[记忆] 📝 会话 #{session_id} 已创建")

    # 网络检测（Mac 休眠唤醒后 Wi-Fi 可能需要时间重连）
    if not wait_for_network():
        print("\n❌ 无网络连接，定时任务取消")
        publish_results = [{"label": "全部", "title": "无网络连接，任务取消", "success": False}]
        memory.add_session_error(session_id, "无网络连接，任务取消")
        memory.finish_session(session_id, status="failed", errors=["无网络连接"])
    else:
        try:
            # 步骤1：采集 + 生成卡片
            print("\n📡 步骤1/3：采集新闻 + 生成卡片...")
            card_success = await step_card(config)

            # 记录采集数据到记忆系统
            crawl_meta = getattr(step_card, '_crawl_meta', {})
            if crawl_meta:
                memory.update_crawl_stats(
                    session_id,
                    crawl_meta.get("total_crawled", 0),
                    crawl_meta.get("sources_stats", {}),
                    crawl_meta.get("failed_sources", []),
                )

            # 记录筛选数据
            filter_meta = getattr(step_card, '_filter_meta', {})
            if filter_meta:
                memory.update_filter_stats(
                    session_id,
                    filter_meta.get("after_dedup", 0),
                    filter_meta.get("after_sensitive", 0),
                    filter_meta.get("after_ai_filter", 0),
                )

            # 记录分类数据
            category_meta = getattr(step_card, '_category_meta', {})
            if category_meta:
                memory.update_category_stats(
                    session_id,
                    category_meta.get("tech_count", 0),
                    category_meta.get("finance_count", 0),
                )

            # 记录内容详情
            news_data = getattr(step_card, '_news_data', {})
            card_results = getattr(step_card, '_card_results', [])
            for result in card_results:
                category = result.get("category", "综合")
                news_key = "tech_news" if category == "科技" else "finance_news"
                memory.add_content_record(
                    session_id=session_id,
                    category=category,
                    hook_title=result.get("hook_title", ""),
                    news_items=news_data.get(news_key, []),
                    copy_text=result.get("copy_text", ""),
                    cover_path=result.get("cover_path", ""),
                    card_path=result.get("detail_path", ""),
                    topic_tags=result.get("tags", []),
                )

            if card_success:
                # 步骤2：发布到小红书（定时模式，不保留浏览器）
                print("\n📤 步骤2/3：发布到小红书...")
                publish_results = await step_card_publish(auto_mode=True)

                # 记录发布结果
                success_count = sum(1 for r in publish_results if r.get("success"))
                failed_count = sum(1 for r in publish_results if not r.get("success"))
                memory.update_publish_result(session_id, success_count, failed_count, publish_results)
            else:
                print("\n⚠️ 卡片生成失败或无新闻，跳过发布（不会发布旧卡片）")
                publish_results = [{"label": "全部", "title": "采集/生成失败，跳过发布", "success": False}]
                memory.update_publish_result(session_id, 0, 1, publish_results)
                memory.add_session_error(session_id, "卡片生成失败或无新闻")

        except Exception as e:
            print(f"\n❌ 定时任务执行异常: {e}")
            import traceback
            traceback.print_exc()
            # 记录失败结果
            if not publish_results:
                publish_results = [{"label": "全部", "title": f"执行异常: {e}", "success": False}]
            memory.add_session_error(session_id, str(e))

    # 步骤3：飞书通知
    print("\n📨 步骤3/3：发送飞书通知...")
    webhook_ok = False
    bitable_ok = False
    try:
        notifier = FeishuNotifier()
        result = await notifier.notify(publish_results, schedule_time)
        webhook_ok = result.get("webhook", False)
        bitable_ok = result.get("bitable", False)
        print(f"  飞书通知结果: Webhook={'✅' if webhook_ok else '❌'}, "
              f"多维表格={'✅' if bitable_ok else '⏭️'}")
    except Exception as e:
        print(f"  ❌ 飞书通知失败: {e}")
        memory.add_session_error(session_id, f"飞书通知失败: {e}")

    # 记录飞书通知结果
    memory.update_feishu_result(session_id, webhook_ok, bitable_ok)

    # 完成会话
    has_errors = any(not r.get("success") for r in publish_results)
    all_failed = all(not r.get("success") for r in publish_results)
    status = "failed" if all_failed else ("partial" if has_errors else "success")
    memory.finish_session(session_id, status=status)

    # 自动采集偏好信号
    try:
        analyzer.collect_session_signals(session_id)
    except Exception as e:
        print(f"  [记忆] ⚠️ 偏好信号采集失败（不影响主流程）: {e}")

    # 异常检测
    try:
        anomalies = analyzer.check_anomalies(days=3)
        if anomalies:
            print(f"\n[记忆] ⚠️ 检测到 {len(anomalies)} 个异常预警：")
            for a in anomalies:
                level_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(a["level"], "⚪")
                print(f"  {level_icon} {a['message']}")
                print(f"     💡 {a['suggestion']}")
    except Exception as e:
        print(f"  [记忆] ⚠️ 异常检测失败: {e}")

    print(f"\n[记忆] ✅ 会话 #{session_id} 已完成（状态: {status}）")
    print(f"\n✅ 定时任务完成：{schedule_time}")


def run_scheduled_task(config: dict, schedule_time: str):
    """同步包装器（APScheduler 回调用）"""
    asyncio.run(scheduled_task(config, schedule_time))


# ============================================================
# 主入口
# ============================================================
async def run():
    config = load_config()
    db_path = config.get("database", {}).get("path", "data/ainews.db")
    db = Database(db_path)

    print("🚀 AI 新闻助手（多源 + 分类版）")
    print("=" * 50)

    # 解析命令行参数
    args = sys.argv[1:]

    if "--list" in args or (not args):
        # 步骤1：只展示新闻列表
        await step_crawl(config)

    elif "--pick" in args:
        # 步骤2：选择 + 改写 + 生成封面图
        try:
            idx = args.index("--pick")
            pick = int(args[idx + 1])
        except (IndexError, ValueError):
            print("用法: python3 main.py --pick N  (N 为新闻编号)")
            return
        await step_pick_and_prepare(config, db, pick)

    elif "--go" in args:
        # 步骤3：正式发布
        await step_publish(config, db)

    elif "--preview" in args:
        # 步骤3（替代）：预览模式，不自动发布
        await step_preview(config, db)

    elif "--card" in args and "--publish" in args:
        # 生成卡片 + 发布 + 飞书通知（先检测网络）
        if not wait_for_network():
            print("\n❌ 无网络连接，本次定时任务取消")
            return

        # 初始化记忆系统
        memory = MemoryStore(db_path)
        session_id = memory.start_session("card-publish")

        card_success = await step_card(config)

        # 记录采集和筛选数据
        crawl_meta = getattr(step_card, '_crawl_meta', {})
        if crawl_meta:
            memory.update_crawl_stats(session_id, crawl_meta.get("total_crawled", 0),
                                      crawl_meta.get("sources_stats", {}), crawl_meta.get("failed_sources", []))
        filter_meta = getattr(step_card, '_filter_meta', {})
        if filter_meta:
            memory.update_filter_stats(session_id, filter_meta.get("after_dedup", 0),
                                       filter_meta.get("after_sensitive", 0), filter_meta.get("after_ai_filter", 0))
        category_meta = getattr(step_card, '_category_meta', {})
        if category_meta:
            memory.update_category_stats(session_id, category_meta.get("tech_count", 0),
                                         category_meta.get("finance_count", 0))

        publish_results = []
        if card_success:
            # 定时任务模式：auto_mode=True，发布完自动关闭浏览器
            publish_results = await step_card_publish(auto_mode=True)
            success_count = sum(1 for r in publish_results if r.get("success"))
            failed_count = sum(1 for r in publish_results if not r.get("success"))
            memory.update_publish_result(session_id, success_count, failed_count, publish_results)
        else:
            print("\n⚠️ 卡片生成失败或无新闻，跳过发布（不会发布旧卡片）")
            publish_results = [{"label": "全部", "title": "采集/生成失败，跳过发布", "success": False}]
            memory.update_publish_result(session_id, 0, 1, publish_results)

        # 飞书通知（无论成功失败都发送）
        print("\n📨 发送飞书通知...")
        try:
            notifier = FeishuNotifier()
            notify_result = await notifier.notify(publish_results)
            webhook_ok = notify_result.get('webhook', False)
            bitable_ok = notify_result.get('bitable', False)
            memory.update_feishu_result(session_id, webhook_ok, bitable_ok)
            print(f"  飞书通知结果: Webhook={'✅' if webhook_ok else '❌'}, "
                  f"多维表格={'✅' if bitable_ok else '⏭️'}")
        except Exception as e:
            print(f"  ❌ 飞书通知失败: {e}")

        # 完成会话
        has_errors = any(not r.get("success") for r in publish_results)
        status = "failed" if all(not r.get("success") for r in publish_results) else ("partial" if has_errors else "success")
        memory.finish_session(session_id, status=status)

    elif "--card" in args:
        # 每日新闻知识卡片（分类版）
        await step_card(config)

    elif "--card-publish" in args:
        # 发布最新卡片到小红书
        await step_card_publish()

    elif "--schedule" in args:
        # 定时任务模式：每日 8:00 / 11:30 / 18:00 自动执行
        start_scheduler(config)
        return  # scheduler 会阻塞，不需要打印完成

    elif "--run-now" in args:
        # 立即执行一次完整定时任务（采集+生成+发布+飞书通知）
        if not wait_for_network():
            print("\n❌ 无网络连接，本次任务取消")
            return
        await scheduled_task(config, "手动触发")

    elif "--notify-test" in args:
        # 测试飞书通知
        print("\n🧪 测试飞书通知...")
        notifier = FeishuNotifier()
        test_results = [
            {"label": "科技", "title": "测试标题-AI新闻快讯", "success": True, "content_preview": "这是一条测试消息"},
            {"label": "财经", "title": "测试标题-财经热点", "success": True, "content_preview": "这是一条测试消息"},
        ]
        result = await notifier.notify(test_results, "飞书通知测试")
        print(f"  结果: {result}")

    elif "--init-bitable" in args:
        # 自动创建飞书多维表格
        print("\n📊 初始化飞书多维表格...")
        notifier = FeishuNotifier()
        result = await notifier.create_bitable("小红书发布记录")
        if result:
            print(f"\n{'=' * 50}")
            print("✅ 多维表格创建成功！请将以下信息添加到 .env 文件：")
            print(f"{'=' * 50}")
            print(f"  FEISHU_BITABLE_APP_TOKEN={result['app_token']}")
            print(f"  FEISHU_BITABLE_TABLE_ID={result['table_id']}")
            print(f"\n  📊 表格链接: {result['url']}")
            print(f"\n💡 提示: 正在自动写入 .env 文件...")
            # 自动回填 .env
            _update_env_value("FEISHU_BITABLE_APP_TOKEN", result["app_token"])
            _update_env_value("FEISHU_BITABLE_TABLE_ID", result["table_id"])
            print("  ✅ .env 文件已更新，后续发布将自动记录到多维表格")
        else:
            print("\n❌ 创建失败，请检查：")
            print("  1. App ID / App Secret 是否正确")
            print("  2. 应用是否已发布")
            print("  3. 是否开通了 bitable:app 和 drive:drive 权限")

    elif "--trend-radar" in args:
        # 热点雷达：采集今日新闻 → AI 分析 → 输出选题候选
        # 解析 --focus 参数
        focus_topic = ""
        if "--focus" in args:
            try:
                fidx = args.index("--focus")
                focus_topic = args[fidx + 1]
            except (IndexError, ValueError):
                print("用法: python3 main.py --trend-radar --focus 'OpenClaw/龙虾'")
                return

        if focus_topic:
            print(f"\n🔥 启动热点雷达（聚焦: {focus_topic}）...")
        else:
            print("\n🔥 启动热点雷达...")

        # 检查是否有缓存（避免重复采集和 AI 调用）
        # 注意：有 --focus 时不使用通用缓存，因为聚焦主题不同
        db_path = config.get("database", {}).get("path", "data/ainews.db")
        memory = MemoryStore(db_path)
        radar = TrendRadar(memory_store=memory, db_path=db_path)

        use_cache = "--refresh" not in args and not focus_topic
        cached = radar.load_cache() if use_cache else None

        if cached and not focus_topic:
            print(f"  📂 使用今日已缓存的选题（生成于 {cached.get('generated_at', '?')}）")
            print(f"     💡 添加 --refresh 强制重新采集分析")
            print_topic_candidates(cached)
        else:
            # 需要采集或重新分析
            # 如果有 focus 且已有缓存的原始素材，直接复用（不重复采集）
            cached_raw = None
            if focus_topic:
                existing_cache = radar.load_cache()
                if existing_cache and existing_cache.get("raw_news"):
                    cached_raw = existing_cache["raw_news"]
                    print(f"  📂 复用已缓存的 {len(cached_raw)} 条新闻素材")

            if cached_raw:
                news_dicts = cached_raw
            else:
                if not wait_for_network():
                    print("\n❌ 无网络连接，无法采集")
                    return

                print("\n📡 采集今日新闻...")
                all_news, sources_stats, failed_sources = await multi_source_crawl(config)

                if not all_news:
                    print("❌ 未采集到任何新闻")
                    return

                # 基础过滤
                fc = config.get("filter", {})
                all_news = dedup_news(all_news)
                all_news = filter_news(
                    all_news,
                    keywords=fc.get("keywords") or None,
                    exclude_keywords=fc.get("exclude_keywords") or None,
                )
                all_news = filter_sensitive_news(all_news)
                print(f"  📋 过滤后剩余 {len(all_news)} 条新闻素材")

                # 转为 dict 列表
                news_dicts = [
                    {
                        "title": n.title,
                        "summary": n.summary or "",
                        "source": getattr(n, "source", ""),
                        "url": getattr(n, "url", ""),
                    }
                    for n in all_news
                ]

            # 获取历史发布标题
            history_titles = radar.get_recent_published_titles(days=7)

            # AI 分析热点
            if focus_topic:
                print(f"\n🧠 AI 正在围绕「{focus_topic}」生成选题...")
            else:
                print("\n🧠 AI 正在分析热点话题...")
            result = await radar.discover_topics(
                today_news=news_dicts,
                history_titles=history_titles,
                focus_topic=focus_topic,
            )

            print_topic_candidates(result)

    elif "--trend-publish" in args:
        # 选择热点话题 → 生成专题卡片 → 发布
        db_path = config.get("database", {}).get("path", "data/ainews.db")
        memory = MemoryStore(db_path)
        radar = TrendRadar(memory_store=memory, db_path=db_path)

        # 解析选题编号
        try:
            idx = args.index("--trend-publish")
            topic_id = int(args[idx + 1])
        except (IndexError, ValueError):
            print("用法: python3 main.py --trend-publish N  (N 为选题编号)")
            print("      先运行 --trend-radar 查看选题候选")
            return

        # 加载缓存
        cached = radar.load_cache()
        if not cached or not cached.get("topics"):
            print("❌ 未找到今日选题缓存，请先运行 --trend-radar")
            return

        topics = cached["topics"]
        raw_news = cached.get("raw_news", [])

        # 找到选中的话题
        selected = None
        for t in topics:
            if t.get("id") == topic_id:
                selected = t
                break

        if not selected:
            print(f"❌ 未找到编号为 {topic_id} 的选题（可选范围: {[t.get('id') for t in topics]}）")
            return

        print(f"\n{'═' * 50}")
        print(f"📌 选中话题: {selected.get('title', '')}")
        print(f"   类别: {selected.get('category', '')} | 角度: {selected.get('angle', '')}")
        print(f"{'═' * 50}")

        # 找到相关新闻
        related_ids = selected.get("related_news_ids", [])
        related_news = []
        for rid in related_ids:
            if 1 <= rid <= len(raw_news):
                related_news.append(raw_news[rid - 1])
        # 如果关联新闻不足，从原始素材中找相关的
        if len(related_news) < 3:
            title_lower = selected.get("title", "").lower()
            for news in raw_news:
                if news not in related_news:
                    n_title = news.get("title", "").lower()
                    # 简单匹配：标题有交集词
                    if any(w in n_title for w in title_lower if len(w) > 1):
                        related_news.append(news)
                    if len(related_news) >= 6:
                        break

        print(f"\n📰 关联新闻素材 ({len(related_news)} 条):")
        for i, n in enumerate(related_news):
            print(f"  [{i + 1}] [{n.get('source', '')}] {n.get('title', '')}")

        # 生成专题卡片内容
        print("\n🧠 AI 生成专题卡片内容...")
        card_content = await radar.generate_topic_card(selected, related_news)

        if not card_content or not card_content.get("hook_title"):
            print("❌ 卡片内容生成失败")
            return

        print(f"\n✅ 卡片内容已生成:")
        print(f"   📌 标题: {card_content.get('hook_title', '')}")
        print(f"   📋 TOP3: {card_content.get('top3', [])}")
        print(f"   📝 卡片条目: {len(card_content.get('card_items', []))} 条")

        # 使用 CardGenerator 生成图片
        category = selected.get("category", "科技")
        theme = "light" if category == "科技" else "warm"

        # 解析命令行主题参数
        if "--theme" in args:
            try:
                tidx = args.index("--theme")
                theme = args[tidx + 1]
            except (IndexError, ValueError):
                pass

        generator = CardGenerator()

        # 构建新闻数据供卡片生成器使用
        card_items = card_content.get("card_items", [])
        news_for_card = []
        for item in card_items:
            news_for_card.append({
                "title": item.get("title", ""),
                "summary": item.get("brief", ""),
                "url": "",
                "category": category,
            })

        # 如果 card_items 为空，用 related_news 兜底
        if not news_for_card and related_news:
            news_for_card = [
                {"title": n.get("title", ""), "summary": n.get("summary", ""),
                 "url": n.get("url", ""), "category": category}
                for n in related_news[:6]
            ]

        print(f"\n🎨 生成专题卡片（主题: {theme}）...")
        card_result = await generator.generate(
            news_for_card, theme=theme, category=category,
            max_items=6,
            override_hook=card_content.get("hook_title"),
            override_top3=card_content.get("top3"),
            override_copy=card_content.get("copy_text"),
        )

        if not card_result or not card_result.get("cover_path"):
            # 降级：不传 override，让 CardGenerator 自己生成
            print("  ⚠️ 带 override 生成失败，尝试标准模式...")
            card_result = await generator.generate(
                news_for_card, theme=theme, category=category, max_items=6
            )

        if card_result and (card_result.get("cover_path") or card_result.get("detail_path")):
            print(f"\n✅ 专题卡片生成完成！")
            if card_result.get("cover_path"):
                print(f"   🎯 钩子封面: {card_result['cover_path']}")
            if card_result.get("detail_path"):
                print(f"   📋 详情卡片: {card_result['detail_path']}")
            if card_result.get("hook_title"):
                print(f"   📌 发布标题: {card_result['hook_title']}")

            # 保存钩子标题文件
            if card_result.get("hook_title") and card_result.get("detail_path"):
                detail_path = card_result["detail_path"]
                basename = os.path.basename(detail_path).replace("card_", "").replace(".png", "")
                hook_file = os.path.join("data/covers", f"hook_{basename}.txt")
                with open(hook_file, "w", encoding="utf-8") as f:
                    f.write(card_result["hook_title"])

            if card_result.get("copy_text"):
                print(f"\n📋 配套文案：")
                print(f"{'─' * 40}")
                print(card_result["copy_text"])
                print(f"{'─' * 40}")

            # 检查是否要发布
            if "--preview" not in args:
                print(f"\n📤 正在发布专题到小红书...")
                publish_results = await step_card_publish(auto_mode=False)

                if publish_results:
                    # 飞书通知
                    print("\n📨 发送飞书通知...")
                    try:
                        notifier = FeishuNotifier()
                        notify_result = await notifier.notify(publish_results)
                        webhook_ok = notify_result.get('webhook', False)
                        bitable_ok = notify_result.get('bitable', False)
                        print(f"  飞书通知: Webhook={'✅' if webhook_ok else '❌'}, "
                              f"多维表格={'✅' if bitable_ok else '⏭️'}")
                    except Exception as e:
                        print(f"  ❌ 飞书通知失败: {e}")
            else:
                print(f"\n👀 预览模式：卡片已生成，未发布。")
                print(f"   去掉 --preview 参数即可自动发布。")
        else:
            print("\n❌ 专题卡片生成失败")

    elif "--memory-report" in args:
        # 生成每日运行报告
        print("\n📋 生成每日运行报告...")
        db_path = config.get("database", {}).get("path", "data/ainews.db")
        memory = MemoryStore(db_path)
        analyzer = MemoryAnalyzer(memory)

        # 支持指定日期：--memory-report 2026-03-12
        target_date = None
        try:
            idx = args.index("--memory-report")
            if idx + 1 < len(args) and not args[idx + 1].startswith("--"):
                target_date = args[idx + 1]
        except (IndexError, ValueError):
            pass

        report = await analyzer.generate_daily_report(target_date)
        print(report)

        # 同时保存到文件
        from datetime import datetime
        date_str = target_date or datetime.now().strftime("%Y-%m-%d")
        report_path = f"logs/memory_report_{date_str}.md"
        os.makedirs("logs", exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\n📄 报告已保存: {report_path}")

    elif "--memory-analyze" in args:
        # 长期偏好分析
        print("\n📈 长期偏好分析...")
        db_path = config.get("database", {}).get("path", "data/ainews.db")
        memory = MemoryStore(db_path)
        analyzer = MemoryAnalyzer(memory)

        # 支持指定天数：--memory-analyze 14
        days = 14
        try:
            idx = args.index("--memory-analyze")
            if idx + 1 < len(args) and not args[idx + 1].startswith("--"):
                days = int(args[idx + 1])
        except (IndexError, ValueError):
            pass

        analysis = await analyzer.analyze_preferences(days)
        print(analysis)

        # 保存到文件
        from datetime import datetime
        report_path = f"logs/memory_analysis_{datetime.now().strftime('%Y%m%d')}.md"
        os.makedirs("logs", exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(analysis)
        print(f"\n📄 分析报告已保存: {report_path}")

    elif "--memory-status" in args:
        # 查看记忆系统状态
        db_path = config.get("database", {}).get("path", "data/ainews.db")
        memory = MemoryStore(db_path)
        analyzer = MemoryAnalyzer(memory)

        days = 7
        try:
            idx = args.index("--memory-status")
            if idx + 1 < len(args) and not args[idx + 1].startswith("--"):
                days = int(args[idx + 1])
        except (IndexError, ValueError):
            pass

        stats = memory.get_stats_summary(days)
        anomalies = analyzer.check_anomalies(days=3)

        print(f"\n{'=' * 50}")
        print(f"🧠 记忆系统状态（近 {days} 天）")
        print(f"{'=' * 50}")
        print(f"\n📊 运营数据：")
        print(f"  总运行次数: {stats['total_sessions']} (成功: {stats['success_sessions']}, 失败: {stats['failed_sessions']})")
        print(f"  总采集量: {stats['total_crawled']} 条")
        print(f"  总发布量: {stats['total_published']} 篇")
        print(f"  发布内容数: {stats['content_count']} 篇")
        print(f"  平均耗时: {stats['avg_duration_seconds']:.0f} 秒")
        print(f"  科技/财经比例: {stats['category_ratio']}")

        if stats['source_totals']:
            print(f"\n📡 新闻源产出 TOP10：")
            sorted_sources = sorted(stats['source_totals'].items(), key=lambda x: x[1], reverse=True)
            for src, cnt in sorted_sources[:10]:
                fail_cnt = stats['source_failures'].get(src, 0)
                bar = "█" * min(cnt // 5, 20)
                fail_note = f" ⚠️失败{fail_cnt}次" if fail_cnt else ""
                print(f"  {src:20s} {bar} {cnt}{fail_note}")

        if stats['top_tags']:
            print(f"\n🏷️ 高频话题：")
            for tag, cnt in stats['top_tags'][:10]:
                print(f"  #{tag} ({cnt})")

        if anomalies:
            print(f"\n⚠️ 异常预警（{len(anomalies)} 项）：")
            for a in anomalies:
                level_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(a["level"], "⚪")
                print(f"  {level_icon} {a['message']}")
                print(f"     💡 {a['suggestion']}")
        else:
            print(f"\n✅ 无异常预警")

        # 最近建议
        suggestions = memory.get_suggestions(days=7)
        if suggestions:
            print(f"\n💡 近期 AI 建议（{len(suggestions)} 条）：")
            for s in suggestions[:3]:
                print(f"  [{s['suggestion_type']}] {s['content'][:100]}...")
        print()

    else:
        print("用法:")
        print("  python3 main.py              # 查看热点新闻列表")
        print("  python3 main.py --pick 3     # 选择第3条，AI改写+生成封面图")
        print("  python3 main.py --preview    # 预览：填写到浏览器，不自动发布")
        print("  python3 main.py --go         # 正式发布到小红书")
        print("  python3 main.py --card       # 生成每日新闻知识卡片（科技+财经分类）")
        print("  python3 main.py --card --theme warm  # 指定卡片主题色(light/warm/mint)")
        print("  python3 main.py --card-publish       # 发布最新卡片到小红书")
        print("  python3 main.py --card --publish      # 生成卡片并发布")
        print()
        print("  ⏰ 定时任务:")
        print("  python3 main.py --schedule   # 启动定时任务（每日 8:00/11:30/18:00 自动发布）")
        print("  python3 main.py --run-now    # 立即执行一次完整任务（采集+发布+飞书通知）")
        print("  python3 main.py --notify-test # 测试飞书通知是否配置正确")
        print("  python3 main.py --init-bitable # 自动创建飞书多维表格（记录发布内容）")
        print()
        print("  🧠 记忆系统:")
        print("  python3 main.py --memory-status        # 查看记忆系统运营数据（近7天）")
        print("  python3 main.py --memory-status 30     # 查看近30天运营数据")
        print("  python3 main.py --memory-report        # 生成今日 AI 运行报告")
        print("  python3 main.py --memory-report 2026-03-12  # 指定日期生成报告")
        print("  python3 main.py --memory-analyze       # 长期偏好分析（近14天）")
        print("  python3 main.py --memory-analyze 30    # 近30天偏好分析")
        print()
        print("  🔥 热点雷达:")
        print("  python3 main.py --trend-radar           # 采集+AI分析，输出热点选题候选")
        print("  python3 main.py --trend-radar --refresh # 强制重新采集（不用缓存）")
        print("  python3 main.py --trend-radar --focus 'OpenClaw'  # 聚焦某主题生成选题")
        print("  python3 main.py --trend-publish 1       # 选第1个话题，生成专题卡片并发布")
        print("  python3 main.py --trend-publish 3 --preview  # 只生成不发布")

    print("\n" + "=" * 50)
    print("✅ 完成")


def start_scheduler(config: dict):
    """启动 APScheduler 定时任务"""
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BlockingScheduler()

    # 每日 8:00 — 早间推送
    scheduler.add_job(
        run_scheduled_task,
        CronTrigger(hour=8, minute=0),
        args=[config, "早8点"],
        id="morning_8",
        name="早间8点推送",
        misfire_grace_time=600,
    )

    # 每日 11:30 — 午间推送
    scheduler.add_job(
        run_scheduled_task,
        CronTrigger(hour=11, minute=30),
        args=[config, "午间11:30"],
        id="noon_1130",
        name="午间11:30推送",
        misfire_grace_time=600,
    )

    # 每日 18:00 — 晚间推送
    scheduler.add_job(
        run_scheduled_task,
        CronTrigger(hour=18, minute=0),
        args=[config, "晚6点"],
        id="evening_18",
        name="晚间18点推送",
        misfire_grace_time=600,
    )

    print("\n" + "=" * 50)
    print("⏰ 定时任务调度器已启动")
    print("=" * 50)
    print("  📋 任务列表:")
    print("    1️⃣  每日 08:00 — 早间推送（采集+生成卡片+发布+飞书通知）")
    print("    2️⃣  每日 11:30 — 午间推送（采集+生成卡片+发布+飞书通知）")
    print("    3️⃣  每日 18:00 — 晚间推送（采集+生成卡片+发布+飞书通知）")
    print()
    print("  💡 飞书通知配置（.env 文件）:")
    print("    FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxx")
    print("    FEISHU_APP_ID=cli_xxx（可选，用于文档记录）")
    print("    FEISHU_APP_SECRET=xxx（可选）")
    print("    FEISHU_DOC_TOKEN=xxx（可选，飞书文档 token）")
    print()
    print("  按 Ctrl+C 停止调度器")
    print("=" * 50 + "\n")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("\n⏹️  定时任务调度器已停止")
        scheduler.shutdown()


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
