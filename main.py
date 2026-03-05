"""主流程入口 - 支持分步执行"""

import os
import sys
import asyncio
import yaml
from dotenv import load_dotenv

from src.crawlers.tencent import TencentCrawler
from src.crawlers.sina_finance import SinaFinanceCrawler
from src.processor.dedup import dedup_news
from src.processor.filter import filter_news
from src.processor.ai_filter import ai_filter_news
from src.storage.database import Database
from src.generator.rewriter import Rewriter
from src.generator.cover import CoverGenerator
from src.generator.card import CardGenerator
from src.publisher.xiaohongshu import XiaohongshuPublisher

load_dotenv()


def load_config() -> dict:
    with open("config/config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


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
# 每日新闻知识卡片
# ============================================================
async def step_card(config: dict):
    """多源采集 → AI 智能筛选 → 生成财经科技知识卡片"""
    print("\n" + "=" * 50)
    print("📰 生成每日财经科技知识卡片")
    print("=" * 50)

    # ── 1. 多源采集 ──
    all_news = []

    # 新浪财经（主力源）
    sc = config.get("crawlers", {}).get("sina_finance", {})
    if sc.get("enabled", True):
        sina_crawler = SinaFinanceCrawler(max_items=sc.get("max_items", 20))
        sina_news = await sina_crawler.crawl()
        all_news.extend(sina_news)

    # 腾讯新闻（补充源）
    cc = config.get("crawlers", {}).get("tencent", {})
    if cc.get("enabled", True):
        tencent_crawler = TencentCrawler(max_items=cc.get("max_items", 15))
        tencent_news = await tencent_crawler.crawl()
        all_news.extend(tencent_news)

    if not all_news:
        print("未采集到任何新闻")
        return

    # ── 2. 基础过滤（去重 + 关键词） ──
    fc = config.get("filter", {})
    all_news = dedup_news(all_news)
    all_news = filter_news(
        all_news,
        keywords=fc.get("keywords") or None,
        exclude_keywords=fc.get("exclude_keywords") or None,
    )
    print(f"\n📋 基础过滤后剩余 {len(all_news)} 条")

    if len(all_news) < 5:
        print(f"新闻数量不足（仅 {len(all_news)} 条），至少需要 5 条")
        return

    # ── 3. AI 智能筛选（财经科技相关性评分） ──
    af = fc.get("ai_filter", {})
    if af.get("enabled", True):
        print("\n🤖 AI 智能筛选（财经科技相关性评分）：")
        min_score = af.get("min_score", 5)
        # 取前30条送去评分（节省token）
        candidates = all_news[:30]
        all_news = await ai_filter_news(candidates, min_score=min_score)

    if len(all_news) < 5:
        print(f"AI筛选后新闻不足（仅 {len(all_news)} 条），请降低 min_score 或增加数据源")
        return

    # ── 4. 取 TOP 10 条 ──
    card_news = all_news[:10]

    print(f"\n📋 最终选取 {len(card_news)} 条财经科技新闻：")
    for i, news in enumerate(card_news):
        src = getattr(news, "source", "")
        hot = f"🔥{news.hot_score}" if news.hot_score else ""
        print(f"  [{i + 1:2d}] [{src}] {news.title}  {hot}")

    # 转为 dict 列表
    news_dicts = [
        {"title": n.title, "summary": n.summary, "url": n.url}
        for n in card_news
    ]

    # ── 5. 生成卡片 ──
    args = sys.argv[1:]
    theme = "light"
    if "--theme" in args:
        try:
            idx = args.index("--theme")
            theme = args[idx + 1]
        except (IndexError, ValueError):
            pass

    generator = CardGenerator()
    card_path, copy_text = await generator.generate(news_dicts, theme=theme)

    if card_path:
        print(f"\n{'=' * 50}")
        print(f"✅ 每日财经科技卡片已生成: {card_path}")
        print(f"{'=' * 50}")
        if copy_text:
            print(f"\n📋 配套文案（含新闻链接）：")
            print(f"{'─' * 50}")
            print(copy_text)
            print(f"{'─' * 50}")
    else:
        print("❌ 卡片生成失败")


# ============================================================
# 卡片发布到小红书
# ============================================================
async def step_card_publish():
    """将最新生成的卡片图片 + 配套文案发布到小红书"""
    import glob

    print("\n" + "=" * 50)
    print("📤 发布每日新闻卡片到小红书")
    print("=" * 50)

    # 查找最新的卡片图片和文案
    covers_dir = "data/covers"
    card_pngs = sorted(glob.glob(os.path.join(covers_dir, "card_*.png")))
    if not card_pngs:
        print("❌ 未找到卡片图片，请先用 --card 生成")
        return

    latest_png = card_pngs[-1]
    latest_txt = latest_png.replace(".png", ".txt")

    print(f"  卡片图片: {latest_png}")

    # 读取配套文案
    copy_text = ""
    if os.path.exists(latest_txt):
        with open(latest_txt, "r", encoding="utf-8") as f:
            copy_text = f.read()
        print(f"  配套文案: {latest_txt}")
    else:
        print("  ⚠️  未找到配套文案，将使用默认标题")

    # 构建发布标题和正文
    from datetime import datetime
    today = datetime.now().strftime("%m.%d")
    title = f"每日热点快讯 {today}"

    publisher = XiaohongshuPublisher()
    try:
        await publisher.start()
        success = await publisher.publish(
            title=title,
            content=copy_text,
            cover_path=latest_png,
            auto_publish=True,  # 自动发布，无需人工确认
        )
        if success:
            print("  ✅ 发布成功")
        else:
            print("  ℹ️  内容已填写到浏览器，请手动确认")
    finally:
        await publisher.close()


# ============================================================
# 主入口
# ============================================================
async def run():
    config = load_config()
    db_path = config.get("database", {}).get("path", "data/ainews.db")
    db = Database(db_path)

    print("🚀 AI 新闻助手")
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
        # 生成卡片 + 发布
        await step_card(config)
        await step_card_publish()

    elif "--card" in args:
        # 每日新闻知识卡片
        await step_card(config)

    elif "--card-publish" in args:
        # 发布最新卡片到小红书
        await step_card_publish()

    else:
        print("用法:")
        print("  python3 main.py              # 查看热点新闻列表")
        print("  python3 main.py --pick 3     # 选择第3条，AI改写+生成封面图")
        print("  python3 main.py --preview    # 预览：填写到浏览器，不自动发布")
        print("  python3 main.py --go         # 正式发布到小红书")
        print("  python3 main.py --card       # 生成每日新闻知识卡片")
        print("  python3 main.py --card --theme warm  # 指定卡片主题色(light/warm/mint)")
        print("  python3 main.py --card-publish       # 发布最新卡片到小红书")
        print("  python3 main.py --card --publish      # 生成卡片并发布")

    print("\n" + "=" * 50)
    print("✅ 完成")


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
