"""AI 智能筛选 - 用大模型对新闻做财经/科技相关性评分"""

from __future__ import annotations

import os
import json
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

FILTER_SYSTEM = """你是一个专业的财经科技新闻编辑，负责筛选适合"小红书财经科技博主"发布的新闻。

评分标准（1-10分）：
- 8-10分：直接相关。股市、基金、投资理财、科技公司、AI/芯片/新能源、创业融资、经济政策、央行货币政策、重大商业事件
- 5-7分：间接相关。宏观经济数据、国际贸易、政策法规影响经济、科技产品发布
- 3-4分：弱相关。社会热点但有经济影响、科普类内容
- 1-2分：无关。娱乐八卦、体育赛事、生活养生、社会奇闻、情感鸡汤

严格按JSON格式输出（不要输出其他内容）：
[
  {"id": 1, "score": 8, "reason": "一句话理由"},
  {"id": 2, "score": 3, "reason": "一句话理由"}
]"""


async def ai_filter_news(
    news_list: list,
    min_score: int = 5,
    model: str | None = None,
) -> list:
    """用 AI 对新闻列表做财经科技相关性评分，返回达标的新闻

    Args:
        news_list: NewsItem 列表（需要有 .title 和 .summary 属性）
        min_score: 最低通过分数，默认5分
        model: LLM 模型名

    Returns:
        过滤后的 NewsItem 列表（保持原顺序）
    """
    if not news_list:
        return []

    client = AsyncOpenAI()
    model = model or os.getenv("OPENAI_MODEL", "deepseek-chat")

    # 构建待评分文本
    user_msg = "请对以下新闻逐条评分（财经科技相关性 1-10 分）：\n\n"
    for i, news in enumerate(news_list):
        title = getattr(news, "title", str(news))
        summary = getattr(news, "summary", "")
        user_msg += f"{i + 1}. {title}"
        if summary:
            user_msg += f" | {summary[:80]}"
        user_msg += "\n"

    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": FILTER_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.1,
            max_tokens=2000,
        )
        text = resp.choices[0].message.content.strip()

        # 解析JSON
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        scores = json.loads(text)

        # 按分数筛选
        passed_ids = set()
        for item in scores:
            idx = item.get("id", 0) - 1
            score = item.get("score", 0)
            reason = item.get("reason", "")
            if 0 <= idx < len(news_list):
                title = getattr(news_list[idx], "title", "")
                mark = "✓" if score >= min_score else "✗"
                print(f"  {mark} [{score:2d}分] {title[:30]}  ({reason})")
                if score >= min_score:
                    passed_ids.add(idx)

        filtered = [news_list[i] for i in range(len(news_list)) if i in passed_ids]
        print(f"[AI筛选] {len(news_list)} 条 → {len(filtered)} 条通过（≥{min_score}分）")
        return filtered

    except Exception as e:
        print(f"[AI筛选] 评分失败: {e}，返回原列表")
        return news_list
