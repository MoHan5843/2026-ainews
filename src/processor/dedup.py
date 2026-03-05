"""内容去重"""

from difflib import SequenceMatcher


def is_similar(title_a: str, title_b: str, threshold: float = 0.75) -> bool:
    """判断两个标题是否相似"""
    return SequenceMatcher(None, title_a, title_b).ratio() >= threshold


def dedup_news(items: list, threshold: float = 0.75) -> list:
    """对新闻列表去重，保留热度最高的"""
    # 按热度降序排列
    sorted_items = sorted(items, key=lambda x: x.hot_score, reverse=True)
    result = []

    for item in sorted_items:
        is_dup = False
        for kept in result:
            if is_similar(item.title, kept.title, threshold):
                is_dup = True
                break
        if not is_dup:
            result.append(item)

    return result
