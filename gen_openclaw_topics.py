"""围绕「龙虾（OpenClaw）能干什么」生成小红书选题"""
import asyncio
import os
import json
import re
from datetime import datetime

from openai import AsyncOpenAI
import httpx
from dotenv import load_dotenv

load_dotenv()

PROMPT = """你是一位小红书科技博主，粉丝主要是对AI感兴趣的年轻人和职场人。

现在请你围绕「龙虾（OpenClaw）能干什么」这个主题，生成8个小红书选题。

要求：
1. 每个选题都是"分享你的观点"的风格——就像你在和朋友安利一个好用的工具
2. 聚焦龙虾的实际能力和使用场景，不需要蹭任何新闻热点
3. 选题方向要覆盖以下至少5个：
   - 龙虾能帮普通人做哪些事（写文案、做PPT、整理资料、翻译、编程、分析数据等）
   - 龙虾的隐藏玩法和冷门技巧
   - 博主亲测龙虾最好用/最拉垮的功能（真实体验感）
   - 龙虾 vs 人类，哪些事它做得比你好
   - 如何用龙虾搞副业/赚钱
   - 龙虾使用中的坑和避雷
   - 给不同职业的人推荐龙虾用法（教师/设计师/运营/学生/宝妈等）
   - 龙虾能帮你学什么新技能
4. 标题要有小红书钩子感，18字以内，疑问句/反转句/数字冲击
5. 语气要像朋友聊天，有个人观点和态度，不要像新闻稿

严格按以下JSON格式输出，不要输出任何其他内容：

```json
{
  "analysis_summary": "一句话总结（30字内）",
  "topics": [
    {
      "id": 1,
      "title": "选题标题（18字内）",
      "category": "科技",
      "topic_type": "实用分享",
      "heat_score": 9,
      "angle": "切入角度（30字内）",
      "key_facts": ["要点1", "要点2", "要点3"],
      "interaction_question": "评论区互动问题",
      "content_strategy": "内容策略（30字内）",
      "related_news_ids": [],
      "why_hot": "为什么值得做（20字内）"
    }
  ]
}
```"""


async def main():
    client = AsyncOpenAI(timeout=httpx.Timeout(90.0, connect=10.0))
    model = os.getenv("OPENAI_MODEL", "deepseek-chat")

    print("🧠 正在生成「龙虾能干什么」选题...")

    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "你是小红书科技领域的顶级内容策划师。请严格按要求的JSON格式输出，不要加任何多余的文字说明。",
            },
            {"role": "user", "content": PROMPT},
        ],
        temperature=0.8,
    )

    raw = resp.choices[0].message.content
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        print("❌ JSON 解析失败，AI原始输出：")
        print(raw)
        return

    data = json.loads(match.group())

    # 保存到缓存（覆盖选题但保留原始素材）
    cache_path = "data/trend_cache/topics_20260312.json"
    raw_news = []
    if os.path.exists(cache_path):
        try:
            raw_news = json.load(open(cache_path)).get("raw_news", [])
        except Exception:
            pass

    cache = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "analysis_summary": data.get("analysis_summary", ""),
        "topics": data.get("topics", []),
        "raw_news": raw_news,
    }
    os.makedirs("data/trend_cache", exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

    # 输出结果
    print()
    print("=" * 60)
    print("🦞 龙虾能干什么 - 选题候选")
    print("=" * 60)
    print()
    print(f"📊 {data.get('analysis_summary', '')}")
    print()
    for t in data["topics"]:
        score = t.get("heat_score", 0)
        fire = "🔥" * score
        rec = " [强烈推荐]" if score >= 8 else " [推荐]"
        print("─" * 55)
        icon = "🔬" if t.get("category") == "科技" else "💰"
        print(f"  [{t['id']}] {icon} {t['title']}")
        print(f"      热度: {fire} {score}/10{rec}")
        print(f"      类型: {t.get('topic_type', '')}")
        print(f"      角度: {t.get('angle', '')}")
        facts = t.get("key_facts", [])
        print(f"      要点: {' | '.join(facts)}")
        print(f"      策略: {t.get('content_strategy', '')}")
        print(f"      互动: 💬 {t.get('interaction_question', '')}")
        print(f"      原因: {t.get('why_hot', '')}")
        print()
    print("─" * 55)
    print()
    print("💡 使用方式：")
    print("   python3 main.py --trend-publish 1    # 选择第 1 个话题生成并发布")
    print("   python3 main.py --trend-publish 1 --preview  # 只生成不发布")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
