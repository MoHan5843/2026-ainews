"""热点雷达 - 从采集数据中发现热点话题，AI 生成吸引人的选题候选

核心功能：
1. 从当日采集的新闻中提取热门实体、关键词、事件
2. 与历史数据交叉比对，识别"正在升温"的话题
3. AI 生成 5-8 个具有吸引力的选题方案（含标题、角度、互动策略）
4. 用户选择后，生成专题卡片并发布

使用方式：
  python3 main.py --trend-radar              # 采集+分析，输出选题候选
  python3 main.py --trend-publish 1          # 选择第1个选题，生成专题卡片并发布
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional

from openai import AsyncOpenAI
import httpx
from dotenv import load_dotenv

load_dotenv()


# ============================================================
# AI Prompt：热点话题发现 + 选题生成
# ============================================================
TREND_DISCOVER_SYSTEM = """你是一位顶级小红书内容策划师，同时精通科技和财经领域。

你的任务是从今天采集的新闻素材中，发现最有"爆款潜力"的话题，并为博主生成可直接选用的选题方案。

## 你的分析思路

### 第一步：扫描所有新闻，识别以下模式
1. **多源共振** — 同一个事件/话题在 3 个以上不同来源出现（说明热度在扩散）
2. **争议冲突** — 正反观点同时出现的话题（容易引发评论区互动）
3. **数据异常** — 出现"暴涨/暴跌/创新高/破纪录"等极端数据
4. **新概念/新产品** — 首次出现的技术名词、产品名、政策名
5. **与普通人相关** — 虽然是科技/财经话题，但和普通人的钱包/生活直接相关
6. **连续热点** — 如果提供了"近期已发布内容"，识别可以做跟进报道的话题

### 第二步：为每个话题设计小红书爆款选题
- 标题必须是**疑问句/反转句/数字冲击**风格，18字以内
- 角度必须**与普通人切身利益挂钩**（能赚钱？会亏钱？影响工作？影响生活？）
- 想好**评论区互动问题**（让粉丝有话可说）

## 输出格式（严格 JSON）

```json
{
  "analysis_summary": "一段话总结今日新闻热点全景（50字内）",
  "topics": [
    {
      "id": 1,
      "title": "小红书选题标题（18字内，吸引眼球）",
      "category": "科技" 或 "财经",
      "topic_type": "多源共振/争议话题/数据冲击/新事物/生活相关/跟进报道",
      "heat_score": 9,
      "angle": "报道角度（用什么切入点让普通人感兴趣，30字内）",
      "key_facts": ["核心事实1", "核心事实2", "核心事实3"],
      "interaction_question": "一个能引爆评论区的互动问题",
      "content_strategy": "建议的内容形式和策略（时间线/对比/数据/实用指南，30字内）",
      "related_news_ids": [1, 3, 7],
      "why_hot": "为什么这个话题现在值得做（20字内）"
    }
  ]
}
```

## 规则
- 生成 5-8 个选题，按爆款潜力（heat_score）从高到低排列
- heat_score 1-10 分，8 分以上才算"强烈推荐"
- 必须覆盖科技和财经两个领域（至少各 2 个）
- 标题绝不能是干巴巴的新闻标题，要有小红书"钩子感"
- 每个选题的 angle 必须有差异化，不能雷同
- related_news_ids 引用新闻编号，方便后续定位原始素材"""


TOPIC_CARD_SYSTEM = """你是小红书顶级内容创作者，擅长将新闻话题转化为高互动的知识卡片内容。

现在请根据给定的选题和相关新闻素材，生成一份完整的小红书图文卡片内容。

## 输出格式（严格 JSON）

```json
{
  "hook_title": "封面钩子标题（18字内，疑问/反转/数字冲击风格）",
  "top3": ["精简标题1（10字内）", "精简标题2", "精简标题3"],
  "card_items": [
    {
      "emoji": "🔥",
      "title": "卡片内新闻标题（15字内）",
      "brief": "一句话简述（30字内，通俗易懂）",
      "tag": "#标签"
    }
  ],
  "copy_text": "配套文案（200字内，含互动引导和 hashtag）",
  "interaction_hooks": ["评论区互动问题1", "评论区互动问题2"]
}
```

## 规则
- card_items 生成 4-6 条，每条必须基于真实新闻素材，禁止虚构
- hook_title 要有"钩子感"，让人忍不住点开
- copy_text 要有个人观点表达（"我觉得..."/"说实话..."），不要像新闻稿
- interaction_hooks 要让粉丝有话可说，避免是非题
- 整体风格：专业但不端着，有态度但不偏激"""


class TrendRadar:
    """热点雷达 - 发现热门话题 + 生成选题方案"""

    def __init__(self, memory_store=None, db_path: str = "data/ainews.db"):
        self.memory = memory_store
        self.db_path = db_path
        self.client = AsyncOpenAI(timeout=httpx.Timeout(60.0, connect=10.0))
        self.model = os.getenv("OPENAI_MODEL", "deepseek-chat")
        # 选题缓存（供 --trend-publish 读取）
        self.cache_dir = "data/trend_cache"
        os.makedirs(self.cache_dir, exist_ok=True)

    # ============================================================
    # 第一步：采集今日新闻 + 提取热点
    # ============================================================
    async def discover_topics(
        self,
        today_news: list,
        history_titles: list = None,
        max_topics: int = 8,
        focus_topic: str = "",
    ) -> dict:
        """从今日采集的新闻中发现热点话题，生成选题候选

        Args:
            today_news: 今日采集的新闻列表 [{"title", "summary", "source"}, ...]
            history_titles: 近期已发布的标题列表（用于跟进报道识别）
            max_topics: 最多生成几个选题
            focus_topic: 聚焦主题（如"OpenClaw/龙虾"），AI 将围绕此主题生成选题

        Returns:
            {"analysis_summary": "...", "topics": [...], "raw_news": [...]}
        """
        if not today_news:
            return {"analysis_summary": "今日无新闻数据", "topics": [], "raw_news": []}

        # 构建新闻素材文本
        news_text = "## 今日采集的新闻素材\n\n"
        for i, news in enumerate(today_news):
            title = news.get("title", "") if isinstance(news, dict) else getattr(news, "title", "")
            summary = news.get("summary", "") if isinstance(news, dict) else getattr(news, "summary", "")
            source = news.get("source", "") if isinstance(news, dict) else getattr(news, "source", "")
            news_text += f"{i + 1}. [{source}] {title}"
            if summary:
                news_text += f"\n   摘要: {summary[:120]}"
            news_text += "\n"

        # 如果有历史发布记录，追加
        if history_titles:
            news_text += "\n\n## 近期已发布的内容标题（可考虑做跟进报道）\n"
            for t in history_titles[-10:]:
                news_text += f"- {t}\n"

        # 聚焦主题指令
        if focus_topic:
            news_text += f"\n\n## ⚡ 聚焦主题要求\n"
            news_text += f"**请围绕「{focus_topic}」这个主题生成所有选题。**\n"
            news_text += f"- 从上述新闻中找出所有与「{focus_topic}」直接或间接相关的内容\n"
            news_text += f"- 每个选题都必须和「{focus_topic}」有关联（可以是技术解读、行业影响、用户体验、投资视角、生活应用等不同角度）\n"
            news_text += f"- 如果直接相关的新闻不多，可以结合其他新闻从「{focus_topic}」的角度切入解读\n"
            news_text += f"- 标题要突出「{focus_topic}」相关的钩子感\n"

        news_text += f"\n\n请生成 {max_topics} 个最有爆款潜力的选题方案。"

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": TREND_DISCOVER_SYSTEM},
                    {"role": "user", "content": news_text},
                ],
                temperature=0.7,
                max_tokens=4000,
            )
            text = resp.choices[0].message.content.strip()

            # 解析 JSON
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)

            # 附加原始新闻数据
            result["raw_news"] = today_news

            # 缓存选题结果（供 --trend-publish 读取）
            self._save_cache(result)

            return result

        except Exception as e:
            print(f"[热点雷达] ❌ AI 分析失败: {e}")
            return {"analysis_summary": f"分析失败: {e}", "topics": [], "raw_news": today_news}

    # ============================================================
    # 第二步：根据选中的话题生成专题卡片内容
    # ============================================================
    async def generate_topic_card(self, topic: dict, related_news: list) -> dict:
        """根据选中的话题和相关新闻，生成专题卡片内容

        Args:
            topic: 选中的话题 {"title", "angle", "key_facts", ...}
            related_news: 相关新闻列表

        Returns:
            {"hook_title", "top3", "card_items", "copy_text", "interaction_hooks"}
        """
        user_msg = f"""## 选题信息
- 标题: {topic.get('title', '')}
- 类别: {topic.get('category', '')}
- 角度: {topic.get('angle', '')}
- 核心事实: {json.dumps(topic.get('key_facts', []), ensure_ascii=False)}
- 互动问题: {topic.get('interaction_question', '')}
- 内容策略: {topic.get('content_strategy', '')}

## 相关新闻素材
"""
        for i, news in enumerate(related_news):
            title = news.get("title", "") if isinstance(news, dict) else getattr(news, "title", "")
            summary = news.get("summary", "") if isinstance(news, dict) else getattr(news, "summary", "")
            source = news.get("source", "") if isinstance(news, dict) else getattr(news, "source", "")
            user_msg += f"{i + 1}. [{source}] {title}\n"
            if summary:
                user_msg += f"   {summary[:150]}\n"

        user_msg += "\n请根据以上选题和素材，生成小红书图文卡片内容。"

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": TOPIC_CARD_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.7,
                max_tokens=3000,
            )
            text = resp.choices[0].message.content.strip()

            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            return json.loads(text)

        except Exception as e:
            print(f"[热点雷达] ❌ 卡片内容生成失败: {e}")
            return {}

    # ============================================================
    # 缓存管理
    # ============================================================
    def _save_cache(self, result: dict):
        """保存选题结果到缓存文件"""
        today = datetime.now().strftime("%Y%m%d")
        cache_path = os.path.join(self.cache_dir, f"topics_{today}.json")

        # 序列化 raw_news（可能是对象）
        serializable = {
            "analysis_summary": result.get("analysis_summary", ""),
            "topics": result.get("topics", []),
            "raw_news": self._serialize_news(result.get("raw_news", [])),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False, indent=2)
        print(f"[热点雷达] 💾 选题已缓存: {cache_path}")

    def load_cache(self) -> Optional[dict]:
        """加载今日选题缓存"""
        today = datetime.now().strftime("%Y%m%d")
        cache_path = os.path.join(self.cache_dir, f"topics_{today}.json")
        if os.path.exists(cache_path):
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def _serialize_news(self, news_list: list) -> list:
        """将新闻列表序列化为可 JSON 存储的格式"""
        result = []
        for news in news_list:
            if isinstance(news, dict):
                result.append(news)
            else:
                result.append({
                    "title": getattr(news, "title", ""),
                    "summary": getattr(news, "summary", ""),
                    "source": getattr(news, "source", ""),
                    "url": getattr(news, "url", ""),
                })
        return result

    # ============================================================
    # 获取历史发布标题（用于跟进报道识别）
    # ============================================================
    def get_recent_published_titles(self, days: int = 7) -> list:
        """从记忆系统获取近期发布的标题"""
        if not self.memory:
            return []
        try:
            records = self.memory.get_content_records(days=days)
            titles = []
            for r in records:
                if r.get("hook_title"):
                    titles.append(r["hook_title"])
            return titles
        except Exception:
            return []


# ============================================================
# 辅助函数：漂亮打印选题列表
# ============================================================
def print_topic_candidates(result: dict):
    """在终端中漂亮展示选题候选列表"""
    print(f"\n{'═' * 60}")
    print(f"🔥 热点雷达 - 今日选题候选")
    print(f"{'═' * 60}")

    summary = result.get("analysis_summary", "")
    if summary:
        print(f"\n📊 全景概览：{summary}")

    topics = result.get("topics", [])
    if not topics:
        print("\n❌ 未发现可选题的热点话题")
        return

    for topic in topics:
        tid = topic.get("id", "?")
        title = topic.get("title", "")
        category = topic.get("category", "")
        topic_type = topic.get("topic_type", "")
        heat = topic.get("heat_score", 0)
        angle = topic.get("angle", "")
        question = topic.get("interaction_question", "")
        strategy = topic.get("content_strategy", "")
        why_hot = topic.get("why_hot", "")
        facts = topic.get("key_facts", [])

        # 热度指示
        heat_bar = "🔥" * min(heat, 10)
        heat_label = "强烈推荐" if heat >= 8 else ("推荐" if heat >= 6 else "可选")
        cat_emoji = "🔬" if category == "科技" else "💰"

        print(f"\n{'─' * 55}")
        print(f"  [{tid}] {cat_emoji} {title}")
        print(f"      热度: {heat_bar} {heat}/10  [{heat_label}]")
        print(f"      类型: {topic_type}")
        print(f"      角度: {angle}")
        if facts:
            print(f"      事实: {' | '.join(facts[:3])}")
        print(f"      策略: {strategy}")
        print(f"      互动: 💬 {question}")
        if why_hot:
            print(f"      原因: {why_hot}")

    print(f"\n{'─' * 55}")
    print(f"\n💡 使用方式：")
    print(f"   python3 main.py --trend-publish 1    # 选择第 1 个话题生成并发布")
    print(f"   python3 main.py --trend-publish 3    # 选择第 3 个话题")
    print(f"   python3 main.py --trend-publish 1 --preview  # 只生成不发布")
    print(f"{'═' * 60}\n")
