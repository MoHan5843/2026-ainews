"""每日新闻知识卡片生成器 - HTML/CSS → 截图

采集多条新闻 → AI 总结精华 → 渲染现代商务资讯卡片 → Playwright 截图保存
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
SUMMARIZE_SYSTEM = """你是一个专业的财经科技新闻编辑，擅长将新闻提炼为结构化的知识卡片内容。

要求：
1. 每条新闻输出三个字段：
   - title: 12-20字的核心标题，直击要点
   - brief: 40-70字的深度简述，必须涵盖以下要素：
     · 事件经过：发生了什么（核心事实）
     · 原因：为什么发生（背景/驱动因素）
     · 影响：带来什么后果或意义（市场/行业/投资者影响）
   - tag: 1个分类标签，如"宏观经济""A股""科技""消费""能源""地缘政治"等
2. brief 要信息密度高，用逗号自然串联经过→原因→影响，不要分条罗列
3. 语言直白专业，像财经媒体快讯风格
4. 不要加emoji、不要加标点感叹号轰炸

严格按以下JSON格式输出（不要输出其他内容）：
[
  {"id": 1, "title": "核心标题", "brief": "深度简述", "tag": "分类标签"},
  {"id": 2, "title": "核心标题", "brief": "深度简述", "tag": "分类标签"}
]"""

# ── 卡片颜色主题（浅色渐变 + 弧形光晕风格） ──
CARD_THEMES = {
    "light": {
        "bg_base": "#e8ecf1",
        "bg_grad": "linear-gradient(160deg, #f0f4f8 0%, #e4e9f0 25%, #dde3ec 50%, #e8ecf1 75%, #f2f5f9 100%)",
        "accent": "#2b6cb0",
        "accent_light": "rgba(43,108,176,0.12)",
        "text_primary": "#1a202c",
        "text_secondary": "#2d3748",
        "text_dim": "#4a5568",
        "divider": "rgba(43,108,176,0.12)",
        "glow1": "rgba(43,108,176,0.06)",
        "glow2": "rgba(100,160,220,0.05)",
        "tag_bg": "rgba(43,108,176,0.10)",
        "tag_text": "#2b6cb0",
        "ring_color": "rgba(43,108,176,0.12)",
        "tri_color": "rgba(43,108,176,0.18)",
    },
    "warm": {
        "bg_base": "#f0ebe4",
        "bg_grad": "linear-gradient(160deg, #f7f3ee 0%, #efe9e0 25%, #e8e0d5 50%, #f0ebe4 75%, #f8f5f0 100%)",
        "accent": "#c05621",
        "accent_light": "rgba(192,86,33,0.12)",
        "text_primary": "#2d1f0e",
        "text_secondary": "#4a3728",
        "text_dim": "#6b5744",
        "divider": "rgba(192,86,33,0.12)",
        "glow1": "rgba(192,86,33,0.05)",
        "glow2": "rgba(220,140,80,0.04)",
        "tag_bg": "rgba(192,86,33,0.10)",
        "tag_text": "#c05621",
        "ring_color": "rgba(192,86,33,0.10)",
        "tri_color": "rgba(192,86,33,0.15)",
    },
    "mint": {
        "bg_base": "#e4f0ec",
        "bg_grad": "linear-gradient(160deg, #eef6f2 0%, #e2efe9 25%, #d8e8e0 50%, #e4f0ec 75%, #f0f8f4 100%)",
        "accent": "#276749",
        "accent_light": "rgba(39,103,73,0.12)",
        "text_primary": "#1a2e24",
        "text_secondary": "#2d4a3a",
        "text_dim": "#4a6b5a",
        "divider": "rgba(39,103,73,0.12)",
        "glow1": "rgba(39,103,73,0.05)",
        "glow2": "rgba(80,160,120,0.04)",
        "tag_bg": "rgba(39,103,73,0.10)",
        "tag_text": "#276749",
        "ring_color": "rgba(39,103,73,0.10)",
        "tri_color": "rgba(39,103,73,0.15)",
    },
}


def _build_card_html(
    news_items: list[dict],
    date_str: str,
    theme_name: str = "light",
) -> str:
    """生成新闻知识卡片的 HTML（浅色渐变 + 弧形光晕风格）

    Args:
        news_items: [{"title": "...", "summary": "..."}]
        date_str: 日期显示文字，如 "2026.03.03"
        theme_name: 颜色主题 light/warm/mint
    """
    theme = CARD_THEMES.get(theme_name, CARD_THEMES["light"])

    # 构建新闻列表 HTML
    news_html = ""
    for i, item in enumerate(news_items):
        title = item.get("title", "")
        brief = item.get("brief", "")
        tag = item.get("tag", "")
        num = f"{i + 1:02d}"
        # 前3条用强调样式
        cls = "news-item top" if i < 3 else "news-item"
        brief_html = f'<div class="news-brief">{brief}</div>' if brief else ""
        tag_html = f'<span class="news-tag">{tag}</span>' if tag else ""
        news_html += f"""
        <div class="{cls}">
          <div class="news-num">{num}</div>
          <div class="news-content">
            <div class="news-title-row">
              {tag_html}
              <span class="news-text">{title}</span>
            </div>
            {brief_html}
          </div>
        </div>"""

    weekday_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
    now = datetime.now()
    weekday = weekday_map.get(now.weekday(), "")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700;900&family=Inter:wght@300;400;500;600;700;800;900&display=swap');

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
    height: 1440px;
    background: {theme["bg_grad"]};
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}

  /* ── 弧形光晕纹理（模拟丝绸波纹） ── */
  .glow-1 {{
    position: absolute;
    top: -200px;
    right: -300px;
    width: 900px;
    height: 900px;
    border-radius: 50%;
    background: radial-gradient(ellipse, {theme["glow1"]} 0%, transparent 70%);
    pointer-events: none;
    z-index: 0;
  }}
  .glow-2 {{
    position: absolute;
    bottom: -150px;
    left: -200px;
    width: 700px;
    height: 700px;
    border-radius: 50%;
    background: radial-gradient(ellipse, {theme["glow2"]} 0%, transparent 70%);
    pointer-events: none;
    z-index: 0;
  }}
  /* 弧形丝绸线条 */
  .silk-line {{
    position: absolute;
    top: 60px;
    left: -100px;
    width: 1300px;
    height: 600px;
    border-radius: 50%;
    border: 1px solid {theme["divider"]};
    opacity: 0.5;
    pointer-events: none;
    z-index: 0;
    transform: rotate(-8deg);
  }}
  .silk-line-2 {{
    position: absolute;
    top: 120px;
    left: -50px;
    width: 1200px;
    height: 500px;
    border-radius: 50%;
    border: 1px solid {theme["divider"]};
    opacity: 0.3;
    pointer-events: none;
    z-index: 0;
    transform: rotate(-5deg);
  }}

  /* 装饰圆环 */
  .deco-ring {{
    position: absolute;
    top: 180px;
    right: 80px;
    width: 56px;
    height: 56px;
    border-radius: 50%;
    border: 2px solid {theme["ring_color"]};
    pointer-events: none;
    z-index: 1;
  }}

  /* 装饰三角形 */
  .deco-tri {{
    position: absolute;
    bottom: 160px;
    left: 80px;
    width: 0;
    height: 0;
    border-left: 18px solid transparent;
    border-right: 18px solid transparent;
    border-bottom: 30px solid {theme["tri_color"]};
    pointer-events: none;
    z-index: 1;
  }}

  .card > .content-wrap {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    height: 100%;
  }}

  /* ── 品牌区（左上角） ── */
  .brand {{
    padding: 36px 60px 0;
    display: flex;
    align-items: center;
    gap: 12px;
  }}

  .brand-icon {{
    width: 36px;
    height: 36px;
    border-radius: 9px;
    background: {theme["accent"]};
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    font-family: 'Inter', sans-serif;
    font-size: 16px;
    font-weight: 800;
  }}

  .brand-text {{
    display: flex;
    flex-direction: column;
    gap: 1px;
  }}

  .brand-name {{
    font-size: 22px;
    font-weight: 700;
    color: {theme["text_primary"]};
    letter-spacing: 0.5px;
  }}

  .brand-slogan {{
    font-size: 14px;
    font-weight: 400;
    color: {theme["accent"]};
    letter-spacing: 1px;
  }}

  /* ── 日期区 ── */
  .header {{
    padding: 16px 60px 0;
  }}

  .main-title {{
    font-size: 88px;
    font-weight: 900;
    color: {theme["text_primary"]};
    line-height: 1.12;
    letter-spacing: -2px;
  }}

  .main-title .highlight {{
    color: {theme["accent"]};
  }}

  .sub-info {{
    display: flex;
    align-items: center;
    gap: 16px;
    margin-top: 12px;
  }}

  .date-text {{
    font-family: 'Inter', sans-serif;
    font-size: 22px;
    font-weight: 500;
    color: {theme["text_secondary"]};
    letter-spacing: 0.5px;
  }}

  .weekday {{
    font-size: 20px;
    color: {theme["text_dim"]};
    font-weight: 400;
  }}

  .date-dot {{
    width: 4px;
    height: 4px;
    border-radius: 50%;
    background: {theme["text_dim"]};
  }}

  /* ── 分割线 ── */
  .divider {{
    height: 1px;
    background: linear-gradient(90deg, {theme["divider"]}, {theme["divider"]}, transparent);
    margin: 16px 60px 8px;
  }}

  /* ── 新闻列表 ── */
  .news-list {{
    flex: 1;
    padding: 0 60px;
    display: flex;
    flex-direction: column;
    gap: 0;
    overflow: hidden;
  }}

  .news-item {{
    display: flex;
    align-items: flex-start;
    padding: 11px 0;
    border-bottom: 1px solid {theme["divider"]};
  }}

  .news-item:last-child {{
    border-bottom: none;
  }}

  .news-item.top .news-num {{
    color: {theme["accent"]};
    font-weight: 800;
  }}

  .news-item.top .news-text {{
    font-weight: 700;
    color: {theme["text_primary"]};
  }}

  .news-num {{
    font-family: 'Inter', sans-serif;
    font-size: 20px;
    font-weight: 700;
    color: {theme["text_dim"]};
    min-width: 42px;
    padding-top: 2px;
  }}

  .news-content {{
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }}

  .news-title-row {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}

  .news-tag {{
    display: inline-block;
    padding: 2px 10px;
    border-radius: 4px;
    background: {theme["accent_light"]};
    color: {theme["accent"]};
    font-size: 15px;
    font-weight: 600;
    white-space: nowrap;
    flex-shrink: 0;
  }}

  .news-text {{
    font-size: 24px;
    font-weight: 500;
    color: {theme["text_secondary"]};
    line-height: 1.35;
    letter-spacing: 0.3px;
  }}

  .news-brief {{
    font-size: 18px;
    font-weight: 400;
    color: {theme["text_dim"]};
    line-height: 1.45;
    letter-spacing: 0.2px;
    padding-left: 1px;
  }}

  /* ── 底部标签区 ── */
  .footer {{
    padding: 14px 60px 32px;
    display: flex;
    align-items: center;
    gap: 12px;
  }}

  .tag {{
    display: inline-block;
    padding: 8px 20px;
    border-radius: 20px;
    background: {theme["tag_bg"]};
    color: {theme["tag_text"]};
    font-size: 18px;
    font-weight: 500;
    letter-spacing: 1px;
  }}

  .footer-right {{
    margin-left: auto;
    font-size: 16px;
    color: {theme["text_dim"]};
    font-family: 'Inter', sans-serif;
    letter-spacing: 0.5px;
  }}
</style>
</head>
<body>
<div class="card" id="card">
  <!-- 背景光晕与纹理 -->
  <div class="glow-1"></div>
  <div class="glow-2"></div>
  <div class="silk-line"></div>
  <div class="silk-line-2"></div>
  <div class="deco-ring"></div>
  <div class="deco-tri"></div>

  <div class="content-wrap">
    <!-- 品牌区 -->
    <div class="brand">
      <div class="brand-icon">M</div>
      <div class="brand-text">
        <span class="brand-name">Mohan</span>
        <span class="brand-slogan">每日热点精选</span>
      </div>
    </div>

    <!-- 日期区 -->
    <div class="header">
      <div class="sub-info">
        <span class="date-text">{date_str}</span>
        <span class="date-dot"></span>
        <span class="weekday">{weekday}</span>
      </div>
    </div>

    <div class="divider"></div>

    <!-- 新闻列表 -->
    <div class="news-list">
      {news_html}
    </div>

    <!-- 底部标签 -->
    <div class="footer">
      <span class="tag">热点速递</span>
      <span class="tag">每日精选</span>
      <span class="footer-right">Mohan · 新闻快讯</span>
    </div>
  </div>
</div>
</body>
</html>"""
    return html


class CardGenerator:
    """每日新闻知识卡片生成器"""

    def __init__(self, output_dir: str = "data/covers"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.llm_client = AsyncOpenAI()
        self.llm_model = os.getenv("OPENAI_MODEL", "deepseek-chat")

    async def _summarize_news(self, news_list: list[dict]) -> list[dict]:
        """用 AI 将多条新闻总结为标题+深度简述+标签"""
        user_msg = "请将以下新闻逐条提炼为核心标题、深度简述（含事件经过/原因/影响）和分类标签：\n\n"
        for i, news in enumerate(news_list):
            title = news.get("title", "")
            summary = news.get("summary", "")
            user_msg += f"{i + 1}. 标题：{title}\n"
            if summary:
                user_msg += f"   摘要：{summary[:300]}\n"
            user_msg += "\n"

        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": SUMMARIZE_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.3,
                max_tokens=3000,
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

            print(f"[新闻卡片] AI 总结完成，共 {len(results)} 条")
            return news_list

        except Exception as e:
            print(f"[新闻卡片] AI 总结失败: {e}，使用原标题")
            return news_list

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
        theme: str = "green",
    ) -> tuple[Optional[str], str]:
        """生成每日新闻知识卡片 + 配套文案（含链接）

        Args:
            news_list: [{"title": "...", "summary": "...", "url": "..."}]
            theme: 颜色主题 light/warm/mint

        Returns:
            (图片路径, 配套文案文本)，图片失败时返回 (None, "")
        """
        if not news_list:
            print("[新闻卡片] 无新闻数据")
            return None, ""

        print(f"[新闻卡片] 开始生成，共 {len(news_list)} 条新闻，主题: {theme}")

        # 1. AI 总结精华
        news_list = await self._summarize_news(news_list)

        # 2. 构建卡片数据
        card_items = []
        for news in news_list:
            card_items.append({
                "title": news.get("summary_title", news.get("title", "")),
                "brief": news.get("summary_brief", ""),
                "tag": news.get("summary_tag", ""),
            })

        # 3. 生成 HTML
        date_str = datetime.now().strftime("%Y.%m.%d")
        html = _build_card_html(card_items, date_str, theme)

        # 4. HTML → 截图
        filename = f"card_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = os.path.join(self.output_dir, filename)

        success = await self._html_to_image(html, filepath)

        # 5. 生成配套文案（含新闻链接）
        copy_text = self._build_copy_text(news_list, date_str)

        # 保存文案到文件
        txt_path = filepath.replace(".png", ".txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(copy_text)
        print(f"[新闻卡片] 配套文案已保存: {txt_path}")

        if success:
            return filepath, copy_text

        # 兜底：保存 HTML 文件供手动打开
        html_path = filepath.replace(".png", ".html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"[新闻卡片] 已保存 HTML: {html_path}（可用浏览器打开手动截图）")
        return html_path, copy_text

    @staticmethod
    def _build_copy_text(news_list: list[dict], date_str: str) -> str:
        """生成配套发布文案（保留标题+链接，严格控制1000字以内）"""
        header = f"📰 每日热点快讯 | {date_str}\n"
        footer = "\n—— Mohan · 每日热点精选\n#财经 #科技 #每日新闻 #投资 #热点"
        reserved = len(header) + len(footer)
        max_body = 1000 - reserved

        # 构建每条新闻：标题 + 链接（单换行，无空行）
        items = []
        for i, news in enumerate(news_list):
            title = news.get("summary_title", news.get("title", ""))
            tag = news.get("summary_tag", "")
            url = news.get("url", "")

            tag_str = f"[{tag}] " if tag else ""
            line = f"{i + 1}. {tag_str}{title}"
            if url:
                line += f"\n🔗 {url}"
            items.append(line)

        # 先尝试全部放入
        body = "\n".join(items)
        if len(body) <= max_body:
            return header + body + footer

        # 超限：从最长链接开始逐个去掉，直到满足字数
        # 按链接长度降序排列索引
        url_lengths = []
        for i, news in enumerate(news_list):
            url = news.get("url", "")
            if url:
                url_lengths.append((len(url), i))
        url_lengths.sort(reverse=True)

        skip_urls = set()
        for url_len, idx in url_lengths:
            skip_urls.add(idx)
            # 重新构建
            items = []
            for i, news in enumerate(news_list):
                title = news.get("summary_title", news.get("title", ""))
                tag = news.get("summary_tag", "")
                url = news.get("url", "")
                tag_str = f"[{tag}] " if tag else ""
                line = f"{i + 1}. {tag_str}{title}"
                if url and i not in skip_urls:
                    line += f"\n🔗 {url}"
                items.append(line)
            body = "\n".join(items)
            if len(body) <= max_body:
                break

        return header + body + footer
