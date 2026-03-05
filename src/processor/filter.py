"""内容筛选"""


def filter_news(items: list, keywords: list[str] = None, exclude_keywords: list[str] = None) -> list:
    """按关键词筛选新闻"""
    result = items

    # 排除关键词过滤
    if exclude_keywords:
        result = [
            item for item in result
            if not any(kw in item.title or kw in item.summary for kw in exclude_keywords)
        ]

    # 包含关键词过滤（为空则不过滤）
    if keywords:
        result = [
            item for item in result
            if any(kw in item.title or kw in item.summary for kw in keywords)
        ]

    return result
