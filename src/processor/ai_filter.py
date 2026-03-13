"""AI 智能筛选 - 多维度综合评分，聚焦科技/财经，优中选优

评分维度：
1. 科技/财经相关性（权重最高）
2. 新闻影响面（受众广度）
3. 热点度（时效性 + 话题热度）
4. 内容质量（信息量 + 可读性）
"""

from __future__ import annotations

import os
import json
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

FILTER_SYSTEM = """你是一位顶级财经科技新闻主编，为"小红书财经科技博主"严格筛选今日最值得发布的新闻。

你的目标是**优中选优**——宁缺毋滥，只选最有价值的内容。

## 特别关注（必须高分）
以下内容出现时必须给 9-10 分的科技/财经相关性：
- **OpenClaw**、OpenAI、Claude、GPT、Gemini、DeepSeek 等 AI/大模型相关
- **A 股大盘行情**、资金流向（主力/北向/南向资金动态）
- **黄金价格**（现货黄金/COMEX 黄金/上海金）
- **大宗商品期货**（原油/铜/铁矿石等）
- 机器人、芯片半导体、自动驾驶、具身智能、AGI

## 评分维度（每维度 1-10 分）

### 1. 科技/财经相关性（最重要，权重 40%）
- 9-10分：核心财经科技 —— OpenClaw/AI/大模型、机器人、芯片半导体、新能源、A股/港股/美股行情快评、资金流向（北向/南向/主力）、黄金价格、大宗商品期货、央行政策、独角兽融资、科技公司重大动作
- 7-8分：高相关 —— 经济数据（GDP/CPI/PMI）、行业报告、创投动态、科技产品发布、数字经济政策
- 5-6分：中相关 —— 宏观政策影响经济、国际贸易、消费趋势
- 3-4分：弱相关 —— 社会新闻有经济影响面
- 1-2分：无关 —— 娱乐八卦、体育、养生、情感

### 2. 新闻影响面（权重 25%）
- 9-10分：影响全国或全球市场（央行降息、重大政策、国际事件）
- 7-8分：影响特定行业或大量投资者
- 5-6分：影响局部领域
- 3-4分：仅影响少数人
- 1-2分：个人事件/小范围

### 3. 热点度/时效性（权重 20%）
- 9-10分：正在发生的大事件、全民讨论
- 7-8分：今日热门话题
- 5-6分：近期持续话题
- 3-4分：非时效性内容
- 1-2分：旧闻或冷门

### 4. 内容质量（权重 15%）
- 9-10分：有独家信息、深度数据
- 7-8分：事实清晰、有价值增量
- 5-6分：普通新闻报道
- 3-4分：标题党、信息量少
- 1-2分：水文、广告

## 输出要求

**严格按 JSON 格式输出**（不要输出其他内容）：
[
  {
    "id": 1,
    "relevance": 9,
    "impact": 8,
    "hotness": 7,
    "quality": 8,
    "total": 8.3,
    "category": "科技" 或 "财经" 或 "科技财经" 或 "其他",
    "reason": "一句话理由"
  }
]

注意：
- total = relevance * 0.4 + impact * 0.25 + hotness * 0.2 + quality * 0.15
- category 必须是以上四种之一
- 严格评分，不要手软，大部分社会新闻应该是 3-5 分"""


def _extract_json_array(text: str) -> list:
    """从 AI 返回文本中提取 JSON 数组，支持 markdown 代码块和截断修复"""
    import re

    # 1. 去除 markdown 代码块标记
    cleaned = text.strip()
    # 匹配 ```json ... ``` 或 ``` ... ```
    md_match = re.search(r"```(?:json)?\s*\n?(.*?)```", cleaned, re.DOTALL)
    if md_match:
        cleaned = md_match.group(1).strip()
    elif cleaned.startswith("```"):
        # 只有开头没有结尾的情况
        cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned)
        cleaned = re.sub(r"```\s*$", "", cleaned)

    # 2. 找到 JSON 数组的起始位置
    arr_start = cleaned.find("[")
    if arr_start == -1:
        raise json.JSONDecodeError("No JSON array found", cleaned, 0)
    cleaned = cleaned[arr_start:]

    # 3. 尝试直接解析
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # 4. 截断修复：找到最后一个完整的 JSON 对象 `}`，补上 `]`
    last_brace = cleaned.rfind("}")
    if last_brace > 0:
        truncated = cleaned[: last_brace + 1] + "]"
        try:
            result = json.loads(truncated)
            print(f"[AI筛选] ⚠️ JSON 被截断，已修复（恢复了 {len(result)} 条评分）")
            return result
        except json.JSONDecodeError:
            pass

    # 5. 逐对象提取：用正则匹配所有完整的 JSON 对象
    objects = []
    for m in re.finditer(r"\{[^{}]*\}", cleaned):
        try:
            obj = json.loads(m.group())
            objects.append(obj)
        except json.JSONDecodeError:
            continue
    if objects:
        print(f"[AI筛选] ⚠️ JSON 严重损坏，逐对象提取恢复了 {len(objects)} 条评分")
        return objects

    raise json.JSONDecodeError("Cannot parse JSON array", cleaned, 0)


BATCH_SIZE = 20  # 每批最多评分 20 条新闻


async def _score_batch(
    client: AsyncOpenAI,
    model: str,
    news_batch: list,
    start_idx: int,
) -> list:
    """对一批新闻调用 AI 评分，返回评分结果列表"""
    user_msg = "请对以下新闻逐条做多维度评分（科技/财经相关性、影响面、热点度、内容质量）：\n\n"
    for i, news in enumerate(news_batch):
        global_id = start_idx + i + 1
        title = getattr(news, "title", str(news))
        summary = getattr(news, "summary", "")
        source = getattr(news, "source", "")
        user_msg += f"{global_id}. [{source}] {title}"
        if summary:
            user_msg += f" | {summary[:100]}"
        user_msg += "\n"

    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": FILTER_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,
        max_tokens=8000,
    )
    text = resp.choices[0].message.content.strip()
    return _extract_json_array(text)


async def ai_filter_news(
    news_list: list,
    min_score: float = 6.0,
    top_n: int = 12,
    model: str | None = None,
) -> list:
    """用 AI 对新闻列表做多维度综合评分，聚焦科技/财经

    支持分批评分（每批 20 条），防止大量新闻导致 JSON 截断。

    Args:
        news_list: NewsItem 列表（需要有 .title 和 .summary 属性）
        min_score: 最低综合分，默认 6.0（提高门槛）
        top_n: 最多保留条数（优中选优）
        model: LLM 模型名

    Returns:
        过滤后的 NewsItem 列表（按综合分降序）
    """
    if not news_list:
        return []

    client = AsyncOpenAI()
    model = model or os.getenv("OPENAI_MODEL", "deepseek-chat")

    # 分批评分
    all_scores = []
    total_count = len(news_list)
    batch_count = (total_count + BATCH_SIZE - 1) // BATCH_SIZE

    if batch_count > 1:
        print(f"[AI筛选] 共 {total_count} 条，分 {batch_count} 批评分（每批 {BATCH_SIZE} 条）")

    try:
        for batch_idx in range(batch_count):
            start = batch_idx * BATCH_SIZE
            end = min(start + BATCH_SIZE, total_count)
            batch = news_list[start:end]

            if batch_count > 1:
                print(f"[AI筛选] 第 {batch_idx + 1}/{batch_count} 批（{start + 1}-{end}）...")

            try:
                batch_scores = await _score_batch(client, model, batch, start)
                all_scores.extend(batch_scores)
            except Exception as e:
                print(f"[AI筛选] 第 {batch_idx + 1} 批评分失败: {e}，跳过")
                continue

        if not all_scores:
            print(f"[AI筛选] 所有批次评分均失败，返回原列表前{top_n}条")
            return news_list[:top_n]

        # 构建评分映射
        score_map = {}
        for item in all_scores:
            idx = item.get("id", 0) - 1
            total = item.get("total", 0)
            relevance = item.get("relevance", 0)
            category = item.get("category", "其他")
            reason = item.get("reason", "")

            if 0 <= idx < len(news_list):
                title = getattr(news_list[idx], "title", "")
                mark = "✓" if total >= min_score else "✗"
                cat_emoji = {"科技": "🔬", "财经": "💰", "科技财经": "🚀", "其他": "📰"}.get(category, "📰")
                print(f"  {mark} [{total:.1f}] {cat_emoji}{category} | {title[:30]}  ({reason})")

                if total >= min_score:
                    score_map[idx] = {
                        "total": total,
                        "category": category,
                        "relevance": relevance,
                    }
                    # 将分类信息附加到 NewsItem
                    news_list[idx].category = category

        # 按综合分降序排列，取 top_n
        sorted_indices = sorted(score_map.keys(), key=lambda i: score_map[i]["total"], reverse=True)
        top_indices = sorted_indices[:top_n]

        filtered = [news_list[i] for i in top_indices]

        # 统计
        cat_count = {}
        for i in top_indices:
            cat = score_map[i]["category"]
            cat_count[cat] = cat_count.get(cat, 0) + 1
        cat_str = " | ".join(f"{k}:{v}" for k, v in cat_count.items())

        print(f"[AI筛选] {total_count} 条 → {len(filtered)} 条通过（≥{min_score}分，TOP{top_n}）")
        print(f"[AI筛选] 分类分布: {cat_str}")
        return filtered

    except Exception as e:
        print(f"[AI筛选] 评分失败: {e}，返回原列表前{top_n}条")
        return news_list[:top_n]
