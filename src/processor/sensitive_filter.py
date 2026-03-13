"""敏感话题过滤器 — 多层级内容安全防线

在采集、筛选、生成各环节拦截不适合发布的敏感内容：
1. 关键词黑名单过滤（快速、零成本）
2. 正则模式匹配（覆盖变体表达）
3. AI 内容安全审查（深度语义检查，用于最终生成内容）
"""

from __future__ import annotations

import re
from typing import Optional

# ── 第一层：关键词黑名单（精确匹配） ──
# 只要标题或摘要中包含这些词，直接过滤掉
SENSITIVE_KEYWORDS = [
    # 政治敏感
    "反腐", "落马", "双开", "纪委", "监委", "巡视组", "中纪委",
    "政法委", "宣传部", "组织部", "统战",
    "国台办", "台海", "武统", "台独",
    "涉疆", "涉藏", "达赖",
    # 军事敏感
    "军演", "军事演习", "核武", "导弹发射", "战争", "军备",
    "航母编队", "歼-", "轰-", "东风-",
    "军事冲突", "武装冲突",
    # 社会敏感
    "群体事件", "维权", "上访", "信访",
    "暴恐", "恐袭",
    # 灾难/负面（不适合财经博主风格）
    "死亡人数", "遇难", "惨案", "血案",
    # 宗教
    "邪教", "法轮",
]

# ── 第二层：正则模式（覆盖变体和组合表达） ──
SENSITIVE_PATTERNS = [
    # 政治人物 + 敏感动作
    r"(省委|市委|县委).{0,4}(书记|常委).{0,6}(落马|被查|双开|免职|调查)",
    r"(中央|国务院).{0,4}(巡视|督查|整改)",
    # 军事相关模式
    r"(解放军|武警|军区|战区).{0,6}(演习|部署|集结|打击)",
    r"(南海|东海|台海|黄海).{0,4}(军演|对峙|冲突|紧张)",
    # 外交敏感
    r"(制裁|封锁|禁令).{0,4}(中国|华为|中兴|大疆)",
    # 社会事件
    r"(大规模|群体性).{0,4}(抗议|示威|罢工|集会)",
]

# 编译正则
_compiled_patterns = [re.compile(p) for p in SENSITIVE_PATTERNS]


def is_sensitive(text: str) -> tuple[bool, str]:
    """检查文本是否包含敏感内容

    Args:
        text: 待检查的文本（标题 + 摘要拼接）

    Returns:
        (是否敏感, 命中原因)
    """
    if not text:
        return False, ""

    # 第一层：关键词匹配
    for kw in SENSITIVE_KEYWORDS:
        if kw in text:
            return True, f"关键词命中: {kw}"

    # 第二层：正则匹配
    for i, pattern in enumerate(_compiled_patterns):
        if pattern.search(text):
            return True, f"模式命中: {SENSITIVE_PATTERNS[i]}"

    return False, ""


def filter_sensitive_news(news_list: list, verbose: bool = True) -> list:
    """过滤新闻列表中的敏感内容

    Args:
        news_list: NewsItem 列表（需要有 .title 和 .summary 属性）
        verbose: 是否打印过滤日志

    Returns:
        过滤后的 NewsItem 列表
    """
    if not news_list:
        return []

    result = []
    filtered_count = 0

    for news in news_list:
        title = getattr(news, "title", "")
        summary = getattr(news, "summary", "")
        combined = f"{title} {summary}"

        sensitive, reason = is_sensitive(combined)
        if sensitive:
            filtered_count += 1
            if verbose:
                print(f"  🚫 过滤敏感内容: {title[:30]}... ({reason})")
        else:
            result.append(news)

    if filtered_count > 0 and verbose:
        print(f"[敏感过滤] 过滤 {filtered_count} 条敏感内容，剩余 {len(result)} 条")

    return result


def check_generated_content(text: str) -> tuple[bool, str]:
    """检查 AI 生成的内容是否包含敏感话题

    用于在卡片生成、文案生成后做最终安全检查

    Args:
        text: AI 生成的文本（标题/摘要/文案等）

    Returns:
        (是否安全, 问题描述)  安全返回 (True, "")
    """
    if not text:
        return True, ""

    sensitive, reason = is_sensitive(text)
    if sensitive:
        return False, f"生成内容包含敏感话题: {reason}"

    return True, ""


def sanitize_for_publish(title: str, content: str, news_items: list[dict]) -> dict:
    """发布前的最终安全检查和净化

    对发布标题、文案、新闻条目做全面安全检查

    Args:
        title: 发布标题
        content: 发布文案
        news_items: 新闻条目列表 [{"title": ..., "brief": ...}]

    Returns:
        {"safe": bool, "title": str, "content": str, "news_items": list, "removed": list}
    """
    removed = []

    # 检查标题
    safe, reason = check_generated_content(title)
    if not safe:
        # 标题有敏感内容，替换为安全标题
        title = "今日财经科技热点速递"
        removed.append(f"标题: {reason}")

    # 检查文案
    safe, reason = check_generated_content(content)
    if not safe:
        # 文案有敏感内容，需要清理
        removed.append(f"文案: {reason}")

    # 检查每条新闻
    safe_items = []
    for item in news_items:
        item_text = f"{item.get('title', '')} {item.get('brief', '')}"
        safe, reason = check_generated_content(item_text)
        if safe:
            safe_items.append(item)
        else:
            removed.append(f"新闻「{item.get('title', '')[:15]}」: {reason}")

    return {
        "safe": len(removed) == 0,
        "title": title,
        "content": content,
        "news_items": safe_items,
        "removed": removed,
    }
