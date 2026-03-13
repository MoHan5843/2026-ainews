"""内容去重 — 多维度去重（标题相似度 + 关键词重叠）

确保从多个新闻源采集的内容不会有重复报道
"""

from difflib import SequenceMatcher
import re


def extract_keywords(title: str) -> set[str]:
    """从标题中提取关键词（用于辅助去重判断）"""
    # 去掉标点和空格
    clean = re.sub(r'[^\w]', '', title)
    # 提取所有连续中文片段（2字以上）
    words = set()
    for match in re.finditer(r'[\u4e00-\u9fff]{2,}', clean):
        word = match.group()
        words.add(word)
        # 拆分为更小的片段（提升召回）
        if len(word) >= 4:
            for i in range(len(word) - 1):
                words.add(word[i:i + 2])
    # 提取英文单词和数字
    for match in re.finditer(r'[a-zA-Z]+|\d+', title):
        words.add(match.group().lower())
    return words


def keyword_overlap(title_a: str, title_b: str, threshold: float = 0.5) -> bool:
    """通过关键词重叠度判断是否为同一新闻"""
    kw_a = extract_keywords(title_a)
    kw_b = extract_keywords(title_b)
    if not kw_a or not kw_b:
        return False
    overlap = len(kw_a & kw_b)
    min_len = min(len(kw_a), len(kw_b))
    return (overlap / min_len) >= threshold if min_len > 0 else False


def is_similar(title_a: str, title_b: str, threshold: float = 0.65) -> bool:
    """判断两个标题是否相似（结合字符串相似度 + 关键词重叠）

    降低阈值从 0.75 → 0.65，更积极去重
    """
    # 字符串相似度
    ratio = SequenceMatcher(None, title_a, title_b).ratio()
    if ratio >= threshold:
        return True

    # 关键词重叠度补充判断
    if ratio >= 0.45 and keyword_overlap(title_a, title_b, 0.5):
        return True

    return False


def dedup_news(items: list, threshold: float = 0.65) -> list:
    """对新闻列表去重，保留热度最高的

    策略：
    1. 按热度降序排列
    2. 对每条新闻，与已保留的所有新闻做相似度比较
    3. 相似则跳过（保留先出现的高热度版本）
    """
    if not items:
        return []

    # 按热度降序排列
    sorted_items = sorted(items, key=lambda x: getattr(x, 'hot_score', 0), reverse=True)
    result = []
    removed = 0

    for item in sorted_items:
        is_dup = False
        for kept in result:
            if is_similar(item.title, kept.title, threshold):
                is_dup = True
                removed += 1
                break
        if not is_dup:
            result.append(item)

    if removed > 0:
        print(f"[去重] 去除 {removed} 条重复新闻，剩余 {len(result)} 条")

    return result
