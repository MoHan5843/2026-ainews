"""每日新闻知识卡片生成器 - HTML/CSS → 截图

采集多条新闻 → AI 总结精华 → 渲染现代商务资讯卡片 → Playwright 截图保存
双图策略：第1张钩子封面（大字标题吸引点击）+ 第2张详情卡片（完整新闻列表）
"""

from __future__ import annotations

import os
import json
import asyncio
from datetime import datetime
from typing import Optional
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

# ── AI 新闻总结提示词 ──
SUMMARIZE_SYSTEM = """你是一个专业的财经科技新闻编辑，擅长将新闻提炼为结构化的知识卡片内容。你的风格活泼但专业，善于用 emoji 让内容更有温度。

要求：
1. 每条新闻输出四个字段：
   - emoji: 1个最匹配该新闻主题的 emoji（如📈📉🚗💰🔬🌍⚡🏦🤖📱等），必须精准匹配内容
   - title: 12-20字的核心标题，直击要点，语气可以稍带温度（但不浮夸）
   - brief: 50-80字的深度简述，必须涵盖以下要素：
     · 事件经过：发生了什么（核心事实）
     · 原因：为什么发生（背景/驱动因素）
     · 影响：带来什么后果或意义（市场/行业/投资者影响）
   - tag: 1个分类标签，如"宏观经济""A股""科技""消费""能源""地缘政治"等
   - has_source: 布尔值，标记此条 brief 是否基于原文摘要生成（true=有原文摘要支撑，false=仅有标题无摘要）
2. brief 要信息密度高，用逗号自然串联经过→原因→影响，不要分条罗列
3. 语言直白专业但有温度，像一个懂行的朋友在跟你聊今天的大事
4. 确保每句话完整，不要出现截断的半句话
5. 标题必须是完整的句子或短语，不能以逗号、顿号结尾

## 极其重要的规则——禁止虚构内容！
- 如果某条新闻只有标题、没有提供摘要内容，你必须：
  a) 将 has_source 设为 false
  b) brief 只能基于标题中已有的事实信息进行简单概述，不得添加任何标题中没有提到的具体数字、具体原因、具体影响
  c) brief 中不得出现标题中未提及的机构名称、人名、数据、百分比等具体信息
  d) 如果标题信息量不足以写出 50 字的 brief，可以写得短一些（最少 20 字），绝不能编造凑字数
- 这条规则优先级最高，违反此规则等同于传播假新闻

严格按以下JSON格式输出（不要输出其他内容）：
[
  {"id": 1, "emoji": "📈", "title": "核心标题", "brief": "深度简述", "tag": "分类标签", "has_source": true},
  {"id": 2, "emoji": "🚗", "title": "核心标题", "brief": "深度简述", "tag": "分类标签", "has_source": false}
]"""

# ── AI 钩子标题生成提示词 ──
HOOK_TITLE_SYSTEM = """你是小红书爆款标题专家，擅长从财经科技新闻中提炼出高点击率的标题。

要求：
1. 从给定的新闻列表中，选出最有话题性/争议性/影响力的1-2条新闻作为标题素材
2. 生成1个小红书风格标题，必须满足：
   - 严格控制在18个汉字以内（含标点符号）
   - 包含数字、疑问/感叹、具体事件，制造信息差
   - 语气口语化，像朋友分享，不要太正式
   - 不要用"震惊""速看""炸了"等低质词汇
   - 不要用emoji
3. 同时输出3条最重要新闻的精简标题（每条10-15字）用于封面展示

## TOP3 选取规则（极其重要！）
- 3条必须来自**不同的新闻事件**，严禁选择同一事件的不同角度报道
- 3条必须覆盖**不同的领域/话题**，例如：一条AI科技 + 一条股市行情 + 一条企业动态
- 如果新闻列表中有多个相似主题，只选其中最有代表性的1条，其余用其他领域的新闻替代
- 判断标准：如果两条标题中的核心主体（公司/事件/概念）相同，就算"同一事件"
- 每条精简标题之间的文字内容不能有明显重复或雷同

好标题示例：
- "大摩突然点名比亚迪，什么信号？"
- "3500亿美元砸向美国，韩国在想什么"
- "A股连涨3天，这个板块最猛"
- "OpenAI估值翻倍，国内谁最受益"

严格按JSON格式输出：
{
  "hook_title": "小红书钩子标题（18字以内）",
  "top3": ["精简标题1", "精简标题2", "精简标题3"]
}"""

# ── 卡片颜色主题（小红书手帐风：暖色纸质感 + 色块标题） ──
CARD_THEMES = {
    "light": {
        # 科技主题：蓝色系 + 暖纸底
        "bg_base": "#f5f0e8",
        "bg_paper": "#f8f4ec",
        "accent": "#2563eb",
        "accent_bg": "#dbeafe",
        "highlight": "#fbbf24",
        "highlight_bg": "#fef3c7",
        "text_primary": "#1a1a1a",
        "text_secondary": "#333333",
        "text_dim": "#666666",
        "card_bg": "#ffffff",
        "card_border": "rgba(37,99,235,0.15)",
        "num_bg": "#2563eb",
        "num_text": "#ffffff",
        "tag_bg": "#dbeafe",
        "tag_text": "#1d4ed8",
        "divider": "rgba(0,0,0,0.06)",
    },
    "warm": {
        # 财经主题：红橙色系 + 暖纸底
        "bg_base": "#f5f0e8",
        "bg_paper": "#f8f4ec",
        "accent": "#dc2626",
        "accent_bg": "#fee2e2",
        "highlight": "#fbbf24",
        "highlight_bg": "#fef3c7",
        "text_primary": "#1a1a1a",
        "text_secondary": "#333333",
        "text_dim": "#666666",
        "card_bg": "#ffffff",
        "card_border": "rgba(220,38,38,0.15)",
        "num_bg": "#dc2626",
        "num_text": "#ffffff",
        "tag_bg": "#fee2e2",
        "tag_text": "#b91c1c",
        "divider": "rgba(0,0,0,0.06)",
    },
    "mint": {
        # 综合主题：绿色系 + 暖纸底
        "bg_base": "#f5f0e8",
        "bg_paper": "#f8f4ec",
        "accent": "#059669",
        "accent_bg": "#d1fae5",
        "highlight": "#fbbf24",
        "highlight_bg": "#fef3c7",
        "text_primary": "#1a1a1a",
        "text_secondary": "#333333",
        "text_dim": "#666666",
        "card_bg": "#ffffff",
        "card_border": "rgba(5,150,105,0.15)",
        "num_bg": "#059669",
        "num_text": "#ffffff",
        "tag_bg": "#d1fae5",
        "tag_text": "#047857",
        "divider": "rgba(0,0,0,0.06)",
    },
}


def _build_hook_cover_html(
    hook_title: str,
    top3: list[str],
    date_str: str,
    weekday: str,
    theme_name: str = "light",
    label: str = "今日必看",
    cta_text: str = "",
) -> str:
    """生成钩子封面 HTML（小红书手帐风：大字标题 + 黄色高亮 + 暖纸底）

    设计参考：小红书爆款知识卡片，米黄纸质感 + 色块标题 + 手绘装饰
    """
    theme = CARD_THEMES.get(theme_name, CARD_THEMES["light"])
    if not cta_text:
        cta_text = "滑动看完整精选 →"

    # 构建 TOP3 卡片列表
    top3_html = ""
    for i, t in enumerate(top3[:3]):
        top3_html += f'''<div class="top-card">
          <div class="top-num">{i + 1}</div>
          <div class="top-text">{t}</div>
        </div>\n'''

    # SVG 装饰元素
    deco_dots = '''<svg class="deco-dots" width="120" height="40" viewBox="0 0 120 40">
      <circle cx="10" cy="20" r="6" fill="''' + theme["accent"] + '''" opacity="0.15"/>
      <circle cx="35" cy="20" r="4" fill="''' + theme["highlight"] + '''" opacity="0.4"/>
      <circle cx="55" cy="20" r="8" fill="''' + theme["accent"] + '''" opacity="0.08"/>
      <circle cx="80" cy="20" r="5" fill="''' + theme["highlight"] + '''" opacity="0.25"/>
      <circle cx="105" cy="20" r="3" fill="''' + theme["accent"] + '''" opacity="0.12"/>
    </svg>'''

    deco_wave = '''<svg class="deco-wave" width="200" height="30" viewBox="0 0 200 30">
      <path d="M0,15 Q25,5 50,15 T100,15 T150,15 T200,15" stroke="''' + theme["accent"] + '''" stroke-width="2" fill="none" opacity="0.12" stroke-linecap="round"/>
    </svg>'''

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700;900&display=swap');

  * {{ margin: 0; padding: 0; box-sizing: border-box; }}

  body {{
    display: flex;
    justify-content: center;
    align-items: flex-start;
    min-height: 100vh;
    background: {theme["bg_base"]};
    font-family: 'Noto Sans SC', 'PingFang SC', -apple-system, sans-serif;
  }}

  .card {{
    width: 1080px;
    height: 1440px;
    background: {theme["bg_paper"]};
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}

  /* ── 纸质纹理 ── */
  .card::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; bottom: 0;
    background:
      radial-gradient(ellipse at 20% 50%, rgba(251,191,36,0.06) 0%, transparent 50%),
      radial-gradient(ellipse at 80% 20%, rgba(251,191,36,0.04) 0%, transparent 40%),
      radial-gradient(ellipse at 60% 80%, {theme["accent"]}08 0%, transparent 40%);
    pointer-events: none;
    z-index: 0;
  }}

  /* ── 顶部色带 ── */
  .top-stripe {{
    width: 100%;
    height: 12px;
    background: {theme["highlight"]};
    flex-shrink: 0;
  }}

  /* ── 主内容区 ── */
  .content {{
    position: relative;
    z-index: 2;
    flex: 1;
    padding: 56px 72px 48px;
    display: flex;
    flex-direction: column;
  }}

  /* 品牌 + 日期行 */
  .top-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 48px;
  }}
  .brand-row {{
    display: flex;
    align-items: center;
    gap: 14px;
  }}
  .brand-icon {{
    width: 48px;
    height: 48px;
    border-radius: 50%;
    background: {theme["accent"]};
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    font-size: 22px;
    font-weight: 900;
  }}
  .brand-name {{
    font-size: 28px;
    font-weight: 700;
    color: {theme["text_primary"]};
  }}
  .date-badge {{
    padding: 8px 20px;
    border-radius: 20px;
    border: 2px solid {theme["divider"]};
    font-size: 22px;
    font-weight: 500;
    color: {theme["text_dim"]};
  }}

  /* ── 标签 ── */
  .label-tag {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 12px 28px;
    border-radius: 8px;
    background: {theme["accent"]};
    color: #fff;
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 2px;
    margin-bottom: 36px;
    align-self: flex-start;
  }}
  .label-tag::before {{
    content: '▸';
    font-size: 20px;
  }}

  /* ── 钩子大标题（黄色高亮底） ── */
  .hook-title-wrap {{
    margin-bottom: 52px;
    line-height: 1.35;
  }}
  .hook-title {{
    font-size: 76px;
    font-weight: 900;
    color: {theme["text_primary"]};
    letter-spacing: -1px;
    display: inline;
    background: linear-gradient(to top, {theme["highlight"]}55 0%, {theme["highlight"]}55 40%, transparent 40%);
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
    padding: 0 6px;
  }}

  /* ── 装饰元素 ── */
  .deco-dots {{
    margin-bottom: 40px;
  }}
  .deco-wave {{
    position: absolute;
    bottom: 220px;
    right: 72px;
    opacity: 0.6;
  }}

  /* 装饰手绘箭头 */
  .deco-arrow {{
    position: absolute;
    top: 340px;
    right: 80px;
    font-size: 64px;
    opacity: 0.08;
    transform: rotate(-15deg);
    color: {theme["accent"]};
    pointer-events: none;
  }}

  /* ── TOP3 卡片列表 ── */
  .top-list {{
    display: flex;
    flex-direction: column;
    gap: 20px;
    margin-bottom: 0;
  }}
  .top-card {{
    display: flex;
    align-items: flex-start;
    gap: 20px;
    background: {theme["card_bg"]};
    border-radius: 16px;
    padding: 24px 28px;
    border: 1.5px solid {theme["divider"]};
    box-shadow: 0 2px 8px rgba(0,0,0,0.03);
  }}
  .top-num {{
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: {theme["highlight"]};
    color: {theme["text_primary"]};
    font-size: 24px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .top-text {{
    font-size: 32px;
    font-weight: 600;
    color: {theme["text_secondary"]};
    line-height: 1.45;
    padding-top: 4px;
  }}

  /* ── 底部引导（上移 + 放大字号） ── */
  .bottom-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 28px;
    padding-top: 36px;
    border-top: 2px dashed {theme["divider"]};
  }}
  .bottom-cta {{
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 18px 36px;
    background: {theme["highlight_bg"]};
    border-radius: 32px;
    border: 2.5px solid {theme["highlight"]};
  }}
  .cta-text {{
    font-size: 30px;
    font-weight: 700;
    color: {theme["text_primary"]};
    letter-spacing: 1px;
  }}
  .bottom-watermark {{
    font-size: 20px;
    color: {theme["text_dim"]};
    opacity: 0.5;
  }}
</style>
</head>
<body>
<div class="card" id="card">
  <div class="top-stripe"></div>
  <div class="deco-arrow">➜</div>

  <div class="content">
    <div class="top-bar">
      <div class="brand-row">
        <div class="brand-icon">M</div>
        <span class="brand-name">Mohan 每日热点</span>
      </div>
      <div class="date-badge">{date_str} {weekday}</div>
    </div>

    <div class="label-tag">{label}</div>

    <div class="hook-title-wrap">
      <span class="hook-title">{hook_title}</span>
    </div>

    {deco_dots}

    <div class="top-list">
      {top3_html}
    </div>

    <div class="bottom-bar">
      <div class="bottom-cta">
        <span class="cta-text">👉 {cta_text}</span>
      </div>
      <span class="bottom-watermark">@Mohan每日热点</span>
    </div>
  </div>
  {deco_wave}
</div>
</body>
</html>"""
    return html


def _build_card_html(
    news_items: list[dict],
    date_str: str,
    theme_name: str = "light",
    footer_tags: list[str] = None,
) -> str:
    """生成新闻知识卡片 HTML（小红书手帐风：卡片化区块 + 色块标题 + 暖纸底）

    Args:
        news_items: [{"title": "...", "brief": "...", "tag": "...", "emoji": "..."}]
        date_str: 日期显示文字，如 "2026.03.03"
        theme_name: 颜色主题 light/warm/mint
        footer_tags: 底部标签文字列表
    """
    theme = CARD_THEMES.get(theme_name, CARD_THEMES["light"])
    if not footer_tags:
        footer_tags = ["热点速递", "每日精选"]

    weekday_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
    now = datetime.now()
    weekday = weekday_map.get(now.weekday(), "")

    # 构建新闻卡片 HTML
    news_html = ""
    # 交替使用的柔和色彩（每条新闻的编号背景色）
    num_colors = [theme["accent"], theme["highlight"], "#8b5cf6", "#ec4899", "#06b6d4", "#f59e0b"]

    for i, item in enumerate(news_items):
        title = item.get("title", "")
        brief = item.get("brief", "")
        tag = item.get("tag", "")
        emoji = item.get("emoji", "📰")
        num = i + 1
        nc = num_colors[i % len(num_colors)]

        tag_html = f'<span class="item-tag">{tag}</span>' if tag else ""
        brief_html = f'<div class="item-brief">{brief}</div>' if brief else ""

        news_html += f"""
        <div class="news-card">
          <div class="card-header">
            <div class="card-num" style="background:{nc};">{num}</div>
            <span class="card-emoji">{emoji}</span>
            {tag_html}
            <div class="card-title">{title}</div>
          </div>
          {brief_html}
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700;900&display=swap');

  * {{
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }}

  body {{
    display: flex;
    justify-content: center;
    align-items: flex-start;
    min-height: 100vh;
    background: {theme["bg_base"]};
    font-family: 'Noto Sans SC', 'PingFang SC', -apple-system, sans-serif;
  }}

  .card {{
    width: 1080px;
    min-height: 1440px;
    height: auto;
    background: {theme["bg_paper"]};
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}

  /* ── 纸质纹理 ── */
  .card::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; bottom: 0;
    background:
      radial-gradient(ellipse at 30% 70%, rgba(251,191,36,0.05) 0%, transparent 50%),
      radial-gradient(ellipse at 70% 30%, {theme["accent"]}06 0%, transparent 40%);
    pointer-events: none;
    z-index: 0;
  }}

  /* ── 顶部色带 ── */
  .top-stripe {{
    width: 100%;
    height: 10px;
    background: {theme["highlight"]};
    flex-shrink: 0;
  }}

  .content-wrap {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    flex: 1;
    padding: 36px 32px 32px;
  }}

  /* ── 品牌头部区 ── */
  .header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 28px;
    padding-bottom: 24px;
    border-bottom: 2px solid {theme["divider"]};
  }}
  .brand-row {{
    display: flex;
    align-items: center;
    gap: 14px;
  }}
  .brand-icon {{
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: {theme["accent"]};
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    font-size: 20px;
    font-weight: 900;
    flex-shrink: 0;
  }}
  .brand-text {{
    display: flex;
    flex-direction: column;
    gap: 2px;
  }}
  .brand-name {{
    font-size: 24px;
    font-weight: 700;
    color: {theme["text_primary"]};
  }}
  .brand-slogan {{
    font-size: 16px;
    font-weight: 400;
    color: {theme["accent"]};
    letter-spacing: 1px;
  }}
  .date-info {{
    text-align: right;
  }}
  .date-text {{
    font-size: 22px;
    font-weight: 600;
    color: {theme["text_secondary"]};
  }}
  .weekday-text {{
    font-size: 18px;
    color: {theme["text_dim"]};
    margin-top: 2px;
  }}

  /* ── 新闻卡片列表 ── */
  .news-list {{
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}

  .news-card {{
    background: {theme["card_bg"]};
    border-radius: 18px;
    padding: 26px 28px;
    border: 1.5px solid {theme["card_border"]};
    box-shadow: 0 2px 12px rgba(0,0,0,0.03);
    transition: transform 0.2s;
  }}

  .card-header {{
    display: flex;
    align-items: flex-start;
    gap: 14px;
    flex-wrap: wrap;
  }}

  .card-num {{
    width: 38px;
    height: 38px;
    border-radius: 10px;
    color: #fff;
    font-size: 20px;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    margin-top: 2px;
  }}

  .card-emoji {{
    font-size: 30px;
    line-height: 1.3;
    flex-shrink: 0;
  }}

  .item-tag {{
    display: inline-flex;
    padding: 4px 14px;
    border-radius: 6px;
    background: {theme["tag_bg"]};
    color: {theme["tag_text"]};
    font-size: 18px;
    font-weight: 600;
    white-space: nowrap;
    flex-shrink: 0;
    margin-top: 5px;
  }}

  .card-title {{
    font-size: 28px;
    font-weight: 700;
    color: {theme["text_primary"]};
    line-height: 1.45;
    flex: 1;
    min-width: 60%;
    padding-top: 3px;
  }}

  .item-brief {{
    font-size: 22px;
    font-weight: 400;
    color: {theme["text_dim"]};
    line-height: 1.7;
    margin-top: 14px;
    padding-left: 0px;
    letter-spacing: 0.3px;
  }}

  /* ── 底部区 ── */
  .footer {{
    margin-top: 28px;
    padding-top: 24px;
    border-top: 2px dashed {theme["divider"]};
    display: flex;
    align-items: center;
    gap: 14px;
  }}

  .tag {{
    display: inline-block;
    padding: 8px 22px;
    border-radius: 20px;
    background: {theme["highlight_bg"]};
    color: {theme["text_secondary"]};
    font-size: 18px;
    font-weight: 600;
    border: 1.5px solid {theme["highlight"]};
  }}

  .footer-right {{
    margin-left: auto;
    font-size: 18px;
    color: {theme["text_dim"]};
    opacity: 0.5;
  }}
</style>
</head>
<body>
<div class="card" id="card">
  <div class="top-stripe"></div>
  <div class="content-wrap">
    <!-- 品牌头部 -->
    <div class="header">
      <div class="brand-row">
        <div class="brand-icon">M</div>
        <div class="brand-text">
          <span class="brand-name">Mohan</span>
          <span class="brand-slogan">每日热点精选</span>
        </div>
      </div>
      <div class="date-info">
        <div class="date-text">{date_str}</div>
        <div class="weekday-text">{weekday}</div>
      </div>
    </div>

    <!-- 新闻卡片列表 -->
    <div class="news-list">
      {news_html}
    </div>

    <!-- 底部标签 -->
    <div class="footer">
      <span class="tag">{footer_tags[0] if len(footer_tags) > 0 else "热点速递"}</span>
      <span class="tag">{footer_tags[1] if len(footer_tags) > 1 else "每日精选"}</span>
      <span class="footer-right">@Mohan每日热点</span>
    </div>
  </div>
</div>
</body>
</html>"""
    return html


class CardGenerator:
    """每日新闻知识卡片生成器（双图策略）"""

    def __init__(self, output_dir: str = "data/covers"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.llm_client = AsyncOpenAI()
        self.llm_model = os.getenv("OPENAI_MODEL", "deepseek-chat")

    async def _summarize_news(self, news_list: list[dict]) -> list[dict]:
        """用 AI 将多条新闻总结为标题+深度简述+标签+emoji"""
        user_msg = "请将以下新闻逐条提炼为 emoji、核心标题、深度简述（含事件经过/原因/影响）和分类标签：\n\n"
        no_summary_indices = set()
        for i, news in enumerate(news_list):
            title = news.get("title", "")
            summary = news.get("summary", "")
            user_msg += f"{i + 1}. 标题：{title}\n"
            if summary and summary.strip():
                user_msg += f"   摘要：{summary[:300]}\n"
            else:
                user_msg += f"   摘要：【无摘要，仅有标题，禁止虚构 brief，只能基于标题已有信息简述】\n"
                no_summary_indices.add(i)
            user_msg += "\n"

        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": SUMMARIZE_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.3,
                max_tokens=4000,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            results = json.loads(text)

            for r in results:
                idx = r.get("id", 0) - 1
                if 0 <= idx < len(news_list):
                    news_list[idx]["summary_title"] = r.get("title", "")
                    news_list[idx]["summary_brief"] = r.get("brief", "")
                    news_list[idx]["summary_tag"] = r.get("tag", "")
                    news_list[idx]["summary_emoji"] = r.get("emoji", "📰")
                    # 标记是否有原文摘要支撑
                    has_source = r.get("has_source", idx not in no_summary_indices)
                    news_list[idx]["_has_source"] = has_source

            # 对无摘要来源的新闻做二次检查：如果 AI 仍然生成了过长的 brief，说明可能虚构了
            for idx in no_summary_indices:
                if idx < len(news_list):
                    brief = news_list[idx].get("summary_brief", "")
                    title = news_list[idx].get("title", "")
                    if len(brief) > len(title) * 2 and len(brief) > 60:
                        # brief 远超标题信息量，很可能有虚构，截断并标记
                        print(f"[新闻卡片] ⚠️ 第{idx+1}条无原文摘要，AI 生成的 brief 疑似虚构，已清空")
                        news_list[idx]["summary_brief"] = ""
                        news_list[idx]["_no_brief"] = True

            print(f"[新闻卡片] AI 总结完成，共 {len(results)} 条（{len(no_summary_indices)} 条无原文摘要）")

            # ── 质量检查：快速本地校验 ──
            from src.processor.quality_checker import QualityChecker
            news_list = QualityChecker.quick_validate(news_list)

            # ── 质量检查：AI 深度语义校验 ──
            checker = QualityChecker(self.llm_client, self.llm_model)
            news_list = await checker.check_news_summaries(news_list, auto_fix=True)

            return news_list

        except Exception as e:
            print(f"[新闻卡片] AI 总结失败: {e}，使用原标题")
            return news_list

    async def _generate_hook_title(self, news_list: list[dict]) -> dict:
        """用 AI 生成小红书钩子标题 + TOP3 精简标题"""
        titles_text = ""
        for i, news in enumerate(news_list):
            title = news.get("summary_title", news.get("title", ""))
            brief = news.get("summary_brief", "")
            titles_text += f"{i + 1}. {title}"
            if brief:
                titles_text += f"（{brief[:60]}）"
            titles_text += "\n"

        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": HOOK_TITLE_SYSTEM},
                    {"role": "user", "content": f"以下是今天的 {len(news_list)} 条财经科技新闻，请生成钩子标题：\n\n{titles_text}"},
                ],
                temperature=0.7,
                max_tokens=500,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)
            hook_title = result.get("hook_title", "")
            top3 = result.get("top3", [])

            # 标题长度校验（18字以内）
            if len(hook_title) > 20:
                hook_title = hook_title[:18]

            print(f"[新闻卡片] AI 钩子标题: {hook_title}")
            print(f"[新闻卡片] TOP3: {top3}")

            # ── 质量检查：AI 检查钩子标题 ──
            from src.processor.quality_checker import QualityChecker
            checker = QualityChecker(self.llm_client, self.llm_model)
            checked = await checker.check_hook_title(hook_title, top3, news_list, auto_fix=True)
            hook_title = checked["hook_title"]
            top3 = checked["top3"]

            return {"hook_title": hook_title, "top3": top3}

        except Exception as e:
            print(f"[新闻卡片] AI 钩子标题生成失败: {e}，使用兜底标题")
            # 兜底：用前3条新闻标题
            top3 = []
            for news in news_list[:3]:
                t = news.get("summary_title", news.get("title", ""))
                top3.append(t[:15])
            return {
                "hook_title": f"今天这{len(news_list)}条消息不能错过",
                "top3": top3,
            }

    async def _html_to_image(self, html: str, output_path: str) -> bool:
        """用 Playwright 将 HTML 截图为 PNG"""
        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page(
                    viewport={"width": 1080, "height": 2000},
                    device_scale_factor=1,
                )
                await page.set_content(html, wait_until="networkidle")
                # 等待字体加载
                await page.wait_for_timeout(2000)

                card = page.locator("#card")
                await card.screenshot(path=output_path, type="png")
                await browser.close()

            print(f"[新闻卡片] 截图保存: {output_path}")
            return True

        except Exception as e:
            print(f"[新闻卡片] 截图失败: {e}")
            return False

    async def generate(
        self,
        news_list: list[dict],
        theme: str = "light",
        category: str = "",
        max_items: int = 6,
        override_hook: str = "",
        override_top3: list = None,
        override_copy: str = "",
    ) -> dict:
        """生成每日新闻双图卡片 + 钩子标题 + 精简文案

        Args:
            news_list: [{"title": "...", "summary": "...", "url": "...", "category": "..."}]
            theme: 颜色主题 light/warm/mint
            category: 卡片分类标签（"科技"/"财经"），用于标题和标签展示
            max_items: 每张卡片最多条数，默认6条（小红书图文规范）
            override_hook: 外部传入的钩子标题（如热点雷达生成的），跳过 AI 生成
            override_top3: 外部传入的 TOP3 标题列表
            override_copy: 外部传入的配套文案

        Returns:
            dict: {
                "cover_path": 钩子封面图路径,
                "detail_path": 详情卡片图路径,
                "hook_title": 小红书发布标题,
                "copy_text": 配套文案,
                "category": 分类标签,
            }
            失败时返回空 dict
        """
        if not news_list:
            print("[新闻卡片] 无新闻数据")
            return {}

        # 限制每张卡片最多 max_items 条
        news_list = news_list[:max_items]
        cat_label = f"[{category}]" if category else ""
        print(f"[新闻卡片] {cat_label} 开始生成，共 {len(news_list)} 条新闻，主题: {theme}")

        # 1. AI 总结精华
        news_list = await self._summarize_news(news_list)

        # 2. 敏感内容检查（生成后二次检查）
        from src.processor.sensitive_filter import sanitize_for_publish
        card_items_pre = []
        for news in news_list:
            card_items_pre.append({
                "title": news.get("summary_title", news.get("title", "")),
                "brief": news.get("summary_brief", ""),
            })
        sanitized = sanitize_for_publish("", "", card_items_pre)
        if sanitized["removed"]:
            print(f"[敏感检查] 生成内容中发现 {len(sanitized['removed'])} 条敏感内容，已剔除")
            for r in sanitized["removed"]:
                print(f"  🚫 {r}")
            # 过滤掉被标记的新闻
            safe_titles = {item["title"] for item in sanitized["news_items"]}
            news_list = [n for n in news_list
                         if n.get("summary_title", n.get("title", "")) in safe_titles]

        # 3. AI 生成钩子标题（或使用外部传入的 override）
        if override_hook:
            hook_title = override_hook[:20]
            top3 = override_top3 or []
            print(f"[新闻卡片] 使用外部钩子标题: {hook_title}")
            print(f"[新闻卡片] 使用外部 TOP3: {top3}")
        else:
            hook_data = await self._generate_hook_title(news_list)
            hook_title = hook_data["hook_title"]
            top3 = hook_data["top3"]

        # 4. 构建详情卡片数据（含 emoji）
        # 过滤掉无原文摘要且 brief 被清空的新闻（防止虚构内容上卡片）
        valid_news = []
        for news in news_list:
            if news.get("_no_brief"):
                title = news.get("summary_title", news.get("title", ""))
                print(f"[新闻卡片] 🚫 剔除无摘要虚构条目: {title}")
                continue
            valid_news.append(news)
        news_list = valid_news

        card_items = []
        for news in news_list:
            card_items.append({
                "title": news.get("summary_title", news.get("title", "")),
                "brief": news.get("summary_brief", ""),
                "tag": news.get("summary_tag", ""),
                "emoji": news.get("summary_emoji", "📰"),
            })

        # 5. 生成日期和星期
        now = datetime.now()
        date_str = now.strftime("%Y.%m.%d")
        weekday_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
        weekday = weekday_map.get(now.weekday(), "")

        # 6. 生成时间戳用于文件名（带分类后缀）
        ts = now.strftime('%Y%m%d%H%M%S')
        cat_suffix = f"_{category}" if category else ""

        # 7. 生成钩子封面图（第1张）
        print(f"[新闻卡片] {cat_label} 生成钩子封面图...")
        # 封面上显示分类标签
        cover_label = f"今日{category}必看" if category else "今日必看"
        cta_text = f"滑动看完整 {len(card_items)} 条{category}精选 →" if category else f"滑动看完整 {len(card_items)} 条精选 →"
        hook_html = _build_hook_cover_html(hook_title, top3, date_str, weekday, theme,
                                            label=cover_label, cta_text=cta_text)
        cover_filename = f"cover_{ts}{cat_suffix}.png"
        cover_path = os.path.join(self.output_dir, cover_filename)
        cover_ok = await self._html_to_image(hook_html, cover_path)

        # 8. 生成详情卡片图（第2张）
        print(f"[新闻卡片] {cat_label} 生成详情卡片图...")
        # 详情卡片底部标签使用分类
        footer_tags = [f"{category}热点", "每日精选"] if category else ["热点速递", "每日精选"]
        detail_html = _build_card_html(card_items, date_str, theme, footer_tags=footer_tags)
        detail_filename = f"card_{ts}{cat_suffix}.png"
        detail_path = os.path.join(self.output_dir, detail_filename)
        detail_ok = await self._html_to_image(detail_html, detail_path)

        # 9. 生成精简文案（或使用外部传入的 override）
        if override_copy:
            copy_text = override_copy
            print(f"[新闻卡片] 使用外部配套文案（{len(copy_text)}字）")
        else:
            copy_text = self._build_copy_text(news_list, date_str, hook_title, top3, category=category)

        # 10. 保存文案到文件
        txt_path = os.path.join(self.output_dir, f"card_{ts}{cat_suffix}.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(copy_text)
        print(f"[新闻卡片] {cat_label} 配套文案已保存: {txt_path}")

        result = {
            "cover_path": cover_path if cover_ok else None,
            "detail_path": detail_path if detail_ok else None,
            "hook_title": hook_title,
            "copy_text": copy_text,
            "category": category,
        }

        # 兜底：如果截图失败，保存 HTML
        if not cover_ok:
            html_path = cover_path.replace(".png", ".html")
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(hook_html)
            print(f"[新闻卡片] 封面 HTML 已保存: {html_path}")
        if not detail_ok:
            html_path = detail_path.replace(".png", ".html")
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(detail_html)
            print(f"[新闻卡片] 详情 HTML 已保存: {html_path}")

        return result

    @staticmethod
    def _build_copy_text(
        news_list: list[dict],
        date_str: str,
        hook_title: str = "",
        top3: list[str] = None,
        category: str = "",
    ) -> str:
        """生成小红书精简文案（300字以内，无外链，投票式互动）"""
        if top3 is None:
            top3 = []

        cat_label = f"{category}" if category else "财经科技"
        cat_emoji = {"科技": "🔬", "财经": "💰"}.get(category, "🔥")

        # ── 开头：3条核心新闻（30秒看完） ──
        header = f"{cat_emoji} 今天最重要的3件{cat_label}事（30秒看完）\n\n"
        nums = ["①", "②", "③"]
        for i, t in enumerate(top3[:3]):
            header += f"{nums[i]} {t}\n"
        # 不够3条时用新闻列表补充
        if len(top3) < 3:
            for i in range(len(top3), 3):
                if i < len(news_list):
                    t = news_list[i].get("summary_title", news_list[i].get("title", ""))
                    header += f"{nums[i]} {t}\n"

        # ── 中间：引导看图2 ──
        item_count = len(news_list)
        mid = f"\n👉 完整{item_count}条看图2\n"

        # ── 投票式互动 ──
        vote_options = []
        seen = set()
        for news in news_list[:5]:  # 扩大候选范围避免重复
            title = news.get("summary_title", news.get("title", ""))
            tag = news.get("summary_tag", "")
            # 提取关键词：优先用标题前6字，去重
            keyword = title[:6].rstrip("，。：")
            if keyword in seen or tag in seen:
                keyword = title[:8].rstrip("，。：")
            if keyword not in seen:
                vote_options.append(keyword)
                seen.add(keyword)
                seen.add(tag)
            if len(vote_options) >= 3:
                break

        vote = "\n💬 今天哪条影响最大？\n"
        labels = ["A", "B", "C"]
        for i, opt in enumerate(vote_options[:3]):
            vote += f"{labels[i]}. {opt}\n"
        vote += "评论区选一个👇\n"

        # ── 关注引导 ──
        cta = "\n📌 收藏 = 订阅，每天早上更新\n"

        # ── 精准 hashtag（4-5个，按分类） ──
        if category == "科技":
            hashtags = "\n#科技新闻 #AI #机器人 #芯片 #科技热点"
        elif category == "财经":
            hashtags = "\n#财经早报 #A股 #投资理财 #黄金 #期货"
        else:
            hashtags = "\n#财经早报 #每日热点 #A股 #投资理财 #科技新闻"

        full_text = header + mid + vote + cta + hashtags

        # 确保300字以内
        if len(full_text) > 350:
            # 精简：去掉投票部分
            full_text = header + mid + cta + hashtags

        return full_text
