"""封面图生成 - 火山引擎文生图 + 小红书爆款排版"""

from __future__ import annotations

import os
import io
import re
import base64
import json
import textwrap
from datetime import datetime
from typing import Optional
from openai import AsyncOpenAI
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageFilter

load_dotenv()

# ── 系统字体路径（macOS 中文） ──
FONT_PATHS = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
]

# ── 图片提示词生成 prompt ──
PROMPT_GENERATOR_SYSTEM = """你是一个专业的新闻封面配图提示词生成专家。
根据新闻标题和内容，生成：
1. 一段高质量的中文图片生成提示词（用于 AI 文生图模型）
2. 一个2-4字的情绪标签（如：突发、热点、震惊、重磅、科技、暖心、警告、争议）
3. 情绪色调类型（negative / positive / tech / neutral）

关于图片提示词的要求：
1. 提示词必须是中文，200字以内
2. 画面必须紧扣新闻核心事件，有明确的视觉主体：
   - 涉及具体行业/品牌：画面体现该行业的标志性元素（如服装店铺、军装、建筑等）
   - 涉及人物事件：画面体现人物所在场景（如发布会、法庭等）
   - 涉及政策/处罚：画面体现禁止、警告等视觉符号（如警戒线、封条等）
   - 涉及科技/产品：画面体现具体的科技产品或应用场景
3. 图片风格：写实摄影风格，画面清晰、主体突出、背景适当虚化
4. 构图要求：主体居中偏上方，画面下方1/3区域保持相对简洁（用于叠加文字）
5. 竖屏3:4比例

【极其重要 - 禁止文字规则】
AI 文生图模型无法正确生成文字，会产生乱码和造字。因此你的提示词必须：
- 绝对不要描述任何包含文字的物体：禁止提及横幅、标语、招牌、墓碑刻字、书籍封面、
  屏幕内容、路标文字、条幅、挽联、对联、名牌、胸牌、证书、奖状等
- 如果新闻涉及葬礼/追悼：描述花圈、蜡烛、默哀人群等，不要描述墓碑刻字或挽联文字
- 如果新闻涉及店铺/品牌：描述店铺外观、商品陈列等，不要描述招牌上的字
- 如果新闻涉及会议/发布会：描述讲台、话筒、人群等，不要描述背景板上的字
- 用氛围、光影、色调、人物表情来传达信息，而不是用文字
- 在提示词末尾必须加上："画面中不包含任何文字、字母、数字、logo、招牌、标语"

严格按以下JSON格式输出（不要输出其他内容）：
{
  "prompt": "中文图片提示词",
  "tag": "情绪标签",
  "mood": "negative/positive/tech/neutral"
}"""

# ── 情绪色调配置 ──
MOOD_COLORS = {
    "negative": {"tag_bg": "#E53935", "tag_text": "#FFFFFF", "gradient": (30, 30, 30)},
    "positive": {"tag_bg": "#FF6F00", "tag_text": "#FFFFFF", "gradient": (20, 20, 40)},
    "tech":     {"tag_bg": "#1565C0", "tag_text": "#FFFFFF", "gradient": (10, 10, 30)},
    "neutral":  {"tag_bg": "#FF6F00", "tag_text": "#FFFFFF", "gradient": (25, 25, 35)},
}


def _strip_emoji(text: str) -> str:
    """去除 emoji 字符（系统中文字体无法渲染，会显示方框）"""
    return re.sub(
        r'[\U0001F600-\U0001F64F'   # Emoticons
        r'\U0001F300-\U0001F5FF'     # Misc Symbols and Pictographs
        r'\U0001F680-\U0001F6FF'     # Transport and Map
        r'\U0001F1E0-\U0001F1FF'     # Flags
        r'\U0001F900-\U0001F9FF'     # Supplemental Symbols
        r'\U0001FA00-\U0001FA6F'     # Chess Symbols
        r'\U0001FA70-\U0001FAFF'     # Symbols Extended-A
        r'\U00002702-\U000027BF'     # Dingbats
        r'\U00002600-\U000026FF'     # Misc Symbols
        r'\U0000FE00-\U0000FE0F'     # Variation Selectors
        r'\U0000200D'                # Zero Width Joiner
        r'\U000024C2-\U000024FF'     # Enclosed Alphanumerics (small range only)
        r'\U0001F000-\U0001F02F'     # Mahjong Tiles
        r'\U0001F0A0-\U0001F0FF'     # Playing Cards
        r'\U0001F200-\U0001F251'     # Enclosed Ideographic Supplement
        r'\U00002934-\U00002935'     # Arrows
        r'\U000025AA-\U000025FE'     # Geometric Shapes
        r'\U00002B05-\U00002B55'     # Misc Symbols and Arrows
        r'\U0000203C\U00002049'      # Exclamation marks
        r'\U0000231A-\U0000231B'     # Watch, Hourglass
        r'\U000023E9-\U000023F3'     # Media controls
        r'\U000023F8-\U000023FA]+',  # Media controls cont.
        '', text
    ).strip()


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    """加载中文字体"""
    for path in FONT_PATHS:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


class CoverGenerator:
    """AI 封面图生成（火山引擎文生图 + 小红书爆款排版叠加）"""

    def __init__(self, output_dir: str = "data/covers"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.llm_client = AsyncOpenAI()
        self.llm_model = os.getenv("OPENAI_MODEL", "deepseek-chat")

    # ────────────────────────────────────────
    # 1. LLM 生成提示词 + 情绪标签
    # ────────────────────────────────────────
    async def _generate_image_prompt(self, title: str, content: str) -> dict:
        """用 LLM 生成图片提示词、情绪标签、色调"""
        user_msg = f"新闻标题：{title}\n新闻内容摘要：{content[:300]}"
        default = {
            "prompt": (
                "新闻纪实摄影风格，画面主体突出，写实场景，"
                "冷色调搭配警示红色，竖屏构图，主体居中偏上，"
                "画面清晰、氛围紧张，不包含任何文字字母数字"
            ),
            "tag": "热点",
            "mood": "neutral",
        }
        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": PROMPT_GENERATOR_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.8,
                max_tokens=500,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)
            prompt = result.get("prompt", default["prompt"])
            tag = result.get("tag", default["tag"])
            mood = result.get("mood", default["mood"])
            if mood not in MOOD_COLORS:
                mood = "neutral"
            print(f"[封面图] 提示词: {prompt[:80]}...")
            print(f"[封面图] 标签: [{tag}]  色调: {mood}")
            return {"prompt": prompt, "tag": tag, "mood": mood}
        except Exception as e:
            print(f"[封面图] 提示词生成失败: {e}，使用默认")
            return default

    # ────────────────────────────────────────
    # 2. 火山引擎文生图
    # ────────────────────────────────────────
    def _generate_image_volcengine(self, prompt: str) -> bytes | None:
        """调用火山引擎豆包高美感模型生成图片"""
        try:
            from volcengine.visual.VisualService import VisualService

            ak = os.getenv("VOLC_ACCESS_KEY", "")
            sk = os.getenv("VOLC_SECRET_KEY", "")
            if not ak or not sk:
                print("[封面图] 未配置 VOLC_ACCESS_KEY / VOLC_SECRET_KEY")
                return None

            visual_service = VisualService()
            visual_service.set_ak(ak)
            visual_service.set_sk(sk)

            form = {
                "req_key": "high_aes_general_v20_L",
                "prompt": prompt,
                "model_version": "general_v2.0_L",
                "req_schedule_conf": "general_v20_9B_rephraser",
                "seed": -1,
                "scale": 3.5,
                "ddim_steps": 25,
                "width": 512,
                "height": 680,
                "use_sr": True,
                "return_url": False,
                "logo_info": {
                    "add_logo": False,
                    "position": 0,
                    "language": 0,
                    "opacity": 0.3,
                },
            }

            print("[封面图] 调用火山引擎 高美感 v2.0_L 文生图...")
            resp = visual_service.high_aes_smart_drawing(form)

            if resp and "data" in resp and "binary_data_base64" in resp["data"]:
                img_b64 = resp["data"]["binary_data_base64"][0]
                print("[封面图] 火山引擎生图成功")
                return base64.b64decode(img_b64)

            print(f"[封面图] v2.0_L 返回异常: {resp.get('message', resp)}")
            print("[封面图] 降级尝试 v1.3...")
            form_v13 = {
                "req_key": "high_aes",
                "prompt": prompt,
                "model_version": "general_v1.3",
                "return_url": False,
                "logo_info": {
                    "add_logo": False,
                    "position": 0,
                    "language": 0,
                    "opacity": 0.3,
                },
            }
            resp2 = visual_service.high_aes_smart_drawing(form_v13)
            if resp2 and "data" in resp2 and "binary_data_base64" in resp2["data"]:
                img_b64 = resp2["data"]["binary_data_base64"][0]
                print("[封面图] 火山引擎 v1.3 生图成功")
                return base64.b64decode(img_b64)

            print(f"[封面图] v1.3 也失败: {resp2.get('message', resp2)}")
            return None

        except Exception as e:
            print(f"[封面图] 火山引擎生图失败: {e}")
            return None

    # ────────────────────────────────────────
    # 3. 小红书爆款排版叠加
    # ────────────────────────────────────────
    def _compose_cover(
        self, bg_data: bytes, title: str, tag: str, mood: str
    ) -> Image.Image:
        """在 AI 背景图上叠加小红书风格的标题排版

        设计参考小红书高点击封面：
        - 底部渐变蒙版 + 大字标题（双行居中法）
        - 左上角情绪标签（红/橙/蓝色圆角色块）
        - 文字加描边增强可读性
        """
        canvas_w, canvas_h = 1080, 1440  # 3:4竖屏
        colors = MOOD_COLORS.get(mood, MOOD_COLORS["neutral"])

        # --- 背景图 ---
        bg = Image.open(io.BytesIO(bg_data)).convert("RGBA")
        bg = bg.resize((canvas_w, canvas_h), Image.LANCZOS)

        # 轻微高斯模糊底部区域，让文字更清晰
        bg_blurred = bg.filter(ImageFilter.GaussianBlur(radius=3))
        # 只对底部40%做模糊融合
        mask_blur = Image.new("L", (canvas_w, canvas_h), 0)
        draw_mask = ImageDraw.Draw(mask_blur)
        blur_top = int(canvas_h * 0.6)
        for y in range(blur_top, canvas_h):
            alpha = int(255 * (y - blur_top) / (canvas_h - blur_top))
            draw_mask.line([(0, y), (canvas_w, y)], fill=alpha)
        bg = Image.composite(bg_blurred, bg, mask_blur)

        # --- 底部渐变蒙版（从透明到深色） ---
        overlay = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        draw_ov = ImageDraw.Draw(overlay)
        gr, gg, gb = colors["gradient"]
        gradient_top = int(canvas_h * 0.45)
        for y in range(gradient_top, canvas_h):
            progress = (y - gradient_top) / (canvas_h - gradient_top)
            # 非线性渐变，底部更浓
            alpha = int(220 * (progress ** 1.5))
            draw_ov.line([(0, y), (canvas_w, y)], fill=(gr, gg, gb, alpha))
        bg = Image.alpha_composite(bg, overlay)

        canvas = bg.convert("RGB")
        draw = ImageDraw.Draw(canvas)

        # --- 标题文字（双行居中，大字加粗） ---
        title_clean = title.replace("\n", "").strip()
        # 去掉 emoji（系统中文字体无法渲染，会显示方框）
        title_clean = _strip_emoji(title_clean)
        font_title = _load_font(72)
        font_title_small = _load_font(56)

        # 自动换行：每行最多10个字
        lines = []
        for i in range(0, len(title_clean), 10):
            lines.append(title_clean[i:i+10])
        # 最多3行
        lines = lines[:3]

        # 如果单行太长，用小字体
        use_font = font_title
        max_text_w = canvas_w - 120  # 左右留60px边距
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=use_font)
            if (bbox[2] - bbox[0]) > max_text_w:
                use_font = font_title_small
                break

        line_height = use_font.size + 20
        total_text_h = len(lines) * line_height
        # 文字放在底部区域
        text_start_y = canvas_h - total_text_h - 100

        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=use_font)
            text_w = bbox[2] - bbox[0]
            x = (canvas_w - text_w) // 2
            y = text_start_y + i * line_height

            # 文字描边（黑色描边增强可读性）
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    if dx * dx + dy * dy <= 9:
                        draw.text((x + dx, y + dy), line, fill="#000000", font=use_font)
            # 白色主文字
            draw.text((x, y), line, fill="#FFFFFF", font=use_font)

        # --- 左上角情绪标签 ---
        if tag:
            font_tag = _load_font(36)
            tag_text = f" {tag} "
            tag_bbox = draw.textbbox((0, 0), tag_text, font=font_tag)
            tag_w = tag_bbox[2] - tag_bbox[0] + 30
            tag_h = tag_bbox[3] - tag_bbox[1] + 20
            tag_x, tag_y = 40, 50

            # 圆角矩形标签背景
            tag_bg = colors["tag_bg"]
            r = 12  # 圆角半径
            draw.rounded_rectangle(
                [tag_x, tag_y, tag_x + tag_w, tag_y + tag_h],
                radius=r,
                fill=tag_bg,
            )
            # 标签文字
            draw.text(
                (tag_x + 15, tag_y + 6),
                tag_text.strip(),
                fill=colors["tag_text"],
                font=font_tag,
            )

        # --- 底部细线装饰 ---
        line_y = canvas_h - 60
        line_w = 120
        line_x = (canvas_w - line_w) // 2
        draw.line(
            [(line_x, line_y), (line_x + line_w, line_y)],
            fill="#FFFFFF",
            width=3,
        )

        return canvas

    def _fallback_cover(self, title: str, tag: str, mood: str, news_id: int) -> str:
        """兜底方案：纯色背景 + 文字排版"""
        colors = MOOD_COLORS.get(mood, MOOD_COLORS["neutral"])
        canvas_w, canvas_h = 1080, 1440
        bg_color = colors["tag_bg"]

        img = Image.new("RGB", (canvas_w, canvas_h), bg_color)
        draw = ImageDraw.Draw(img)

        font = _load_font(72)
        title_clean = title.replace("\n", "").strip()
        title_clean = _strip_emoji(title_clean)
        lines = []
        for i in range(0, len(title_clean), 10):
            lines.append(title_clean[i:i+10])
        lines = lines[:3]

        line_height = font.size + 20
        total_h = len(lines) * line_height
        start_y = (canvas_h - total_h) // 2

        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font)
            text_w = bbox[2] - bbox[0]
            x = (canvas_w - text_w) // 2
            y = start_y + i * line_height
            draw.text((x, y), line, fill="#FFFFFF", font=font)

        # 标签
        if tag:
            font_tag = _load_font(36)
            draw.rounded_rectangle([40, 50, 200, 100], radius=12, fill="#00000066")
            draw.text((55, 56), tag, fill="#FFFFFF", font=font_tag)

        filename = f"cover_{news_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        filepath = os.path.join(self.output_dir, filename)
        img.save(filepath, "PNG", quality=95)
        print(f"[封面图] 兜底封面已生成: {filepath}")
        return filepath

    # ────────────────────────────────────────
    # 4. 主流程
    # ────────────────────────────────────────
    async def generate(self, title: str, content: str, news_id: int) -> str:
        """生成封面图，返回图片路径

        流程: LLM生成提示词+标签 → 火山引擎生图 → 原始图文字检查 → Pillow排版叠加 → 保存
        若检查发现 AI 造字/乱码（medium/high），自动强化提示词并重试（最多2次）
        """
        from src.generator.image_checker import ImageChecker
        checker = ImageChecker()

        # 1. 生成提示词 + 情绪标签
        meta = await self._generate_image_prompt(title, content)
        prompt = meta["prompt"]
        tag = meta["tag"]
        mood = meta["mood"]

        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            # 2. 火山引擎生图
            current_prompt = prompt
            if attempt > 1:
                # 重试时强化"无文字"要求
                current_prompt = (
                    f"{prompt}。"
                    f"【重要】画面中绝对不能出现任何文字、字母、数字、符号、"
                    f"标牌、招牌、墓碑刻字、书籍封面、屏幕内容，保持画面纯净无文字。"
                )
                print(f"[封面图] 第 {attempt} 次生成（已强化无文字提示）...")

            image_data = self._generate_image_volcengine(current_prompt)

            if not image_data:
                break  # 生图失败直接走兜底

            # 3. 在排版叠加前，先检查原始 AI 背景图的文字质量
            check_result = await checker.check_raw(image_data)

            if not check_result["pass"]:
                severity = check_result["severity"]
                print(f"[封面图] ❌ 背景图文字检查未通过 (严重度: {severity})")
                if attempt < max_attempts:
                    print(f"[封面图] 将重新生成背景图...")
                    continue
                else:
                    print(f"[封面图] 已达最大重试次数，使用当前背景图继续")
            elif attempt > 1:
                print(f"[封面图] 第 {attempt} 次生成通过检查 ✅")

            # 4. 叠加小红书排版
            print("[封面图] 叠加标题排版...")
            composed = self._compose_cover(image_data, title, tag, mood)
            filename = f"cover_{news_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
            filepath = os.path.join(self.output_dir, filename)
            composed.save(filepath, "PNG", quality=95)
            print(f"[封面图] 封面已生成: {filepath}")
            return filepath

        # 5. 兜底
        print("[封面图] AI 生图失败，使用文字封面兜底")
        return self._fallback_cover(title, tag, mood, news_id)
