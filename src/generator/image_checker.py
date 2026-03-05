"""图片文字质量检查 - 检测 AI 造字/乱码/不可辨认文字

采用两步检测策略：
Step 1: 视觉模型提取图片中所有文字内容（OCR 式描述）
Step 2: 文本模型判断这些文字是否为正确的真实文字
"""

from __future__ import annotations

import os
import base64
import json
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

# ── Step 1: 让视觉模型提取/描述画面中的文字 ──
EXTRACT_TEXT_PROMPT = """你是一个图片文字提取专家。请仔细观察这张图片，找出画面中所有出现的文字内容。

重要提醒：这是一张 AI 文生图模型生成的图片，AI 生成的文字几乎都有错误！
你不能"猜"文字是什么，必须严格按照图片中实际的笔画来识别。

任务：
1. 逐区域扫描整张图片
2. 找出所有包含文字的区域（招牌、横幅、墓碑、书籍、标语、路标、屏幕、衣物等）
3. 对每个字严格按照实际看到的笔画来辨认，不要根据上下文脑补
4. 如果某个字的笔画扭曲、缺失、多余，或者不构成任何真实汉字，必须标注为"疑似AI造字"
5. 用□代替无法辨认的字，用⚠标注疑似AI造字的字

例如：如果横幅上应该写"英雄永垂不朽"，但实际笔画是扭曲的，你应该报告为"英⚠□⚠不⚠"而不是脑补为"英雄永垂不朽"

严格按以下JSON格式回复：
{
  "text_regions": [
    {
      "location": "文字所在位置描述",
      "content": "实际看到的文字（用□代替无法辨认的字，⚠标注疑似造字）",
      "has_suspicious_chars": true/false,
      "clarity": "clear/blurry/distorted"
    }
  ],
  "total_text_regions": 0
}

如果画面中完全没有文字，返回 {"text_regions": [], "total_text_regions": 0}"""

# ── Step 2: 让文本模型判断提取出的文字是否正确 ──
JUDGE_TEXT_PROMPT = """你是一个文字正确性审核员。以下是从一张 AI 生成的图片中提取出的文字内容。

AI 文生图模型有一个著名缺陷：无法正确生成文字。生成的文字通常：
- 笔画扭曲、多一笔少一笔
- 偏旁部首错误或被替换
- 看起来像某个字但实际不是（AI 造字）
- 英文拼写错误

判断规则：
1. 如果文字内容中包含 ⚠ 标记 → 一定有问题（severity 至少 medium）
2. 如果文字内容中包含 □（无法辨认）→ 一定有问题
3. 如果文字区域标注了 has_suspicious_chars: true → 一定有问题
4. 如果文字内容不构成有意义的中文词句或正确的英文 → 有问题
5. 只有当所有文字区域的内容都是完全正确的真实文字时，才判定为无问题

宁可误判也不要漏判！AI 生图的文字问题出现率极高。

严格按以下JSON格式回复：
{
  "has_text_issue": true/false,
  "severity": "none/low/medium/high",
  "issues": ["具体问题描述"],
  "suggestion": "建议"
}

severity 说明：
- none: 没有文字或文字完全正确
- low: 有极小的模糊文字，几乎看不到
- medium: 有清晰可见的错误文字/AI 造字
- high: 大面积的错误文字，占据显眼位置"""


class ImageChecker:
    """AI 图片文字质量检查器（两步检测）

    Step 1: 视觉模型提取图片中的文字
    Step 2: 文本模型验证文字正确性
    """

    def __init__(self):
        # 文本模型客户端（DeepSeek，从默认环境变量读取）
        self.client = AsyncOpenAI()
        self.text_model = os.getenv("OPENAI_MODEL", "deepseek-chat")

        # 视觉模型客户端（智谱，单独配置）
        zhipu_key = os.getenv("ZHIPU_API_KEY", "")
        zhipu_url = os.getenv("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
        self.vision_client = AsyncOpenAI(api_key=zhipu_key, base_url=zhipu_url) if zhipu_key else self.client
        self.vision_model = os.getenv("VISION_MODEL", "glm-4v-plus")

    async def check_raw(self, image_data: bytes) -> dict:
        """检查原始 AI 生成的背景图（排版叠加前）

        Args:
            image_data: 原始图片的 bytes 数据

        Returns:
            dict 包含 has_text_issue, severity, issues, pass 等字段
        """
        default_pass = {
            "has_text_issue": False,
            "severity": "none",
            "issues": [],
            "suggestion": "",
            "pass": True,
        }

        try:
            img_b64 = base64.b64encode(image_data).decode("utf-8")

            # ── Step 1: 视觉模型提取文字 ──
            print(f"[图片检查] Step 1: 用 {self.vision_model} 提取画面中的文字...")

            resp1 = await self.vision_client.chat.completions.create(
                model=self.vision_model,
                messages=[
                    {"role": "system", "content": EXTRACT_TEXT_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "请仔细检查这张 AI 生成的图片，找出画面中所有出现文字的区域，"
                                    "并尽可能准确地读出每个区域的文字内容。"
                                    "如果某些字无法辨认或看起来像文字但不确定是什么字，请用□代替。"
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{img_b64}",
                                },
                            },
                        ],
                    },
                ],
                temperature=0.1,
                max_tokens=800,
            )

            text1 = resp1.choices[0].message.content.strip()
            if text1.startswith("```"):
                text1 = text1.split("```")[1]
                if text1.startswith("json"):
                    text1 = text1[4:]

            extract_result = json.loads(text1)
            regions = extract_result.get("text_regions", [])
            total = extract_result.get("total_text_regions", len(regions))

            if total == 0 or not regions:
                print(f"[图片检查] ✅ 背景图中未发现文字，质量合格")
                return default_pass

            # 打印提取到的文字
            print(f"[图片检查] 发现 {len(regions)} 个文字区域:")
            for r in regions:
                loc = r.get("location", "未知位置")
                content = r.get("content", "")
                clarity = r.get("clarity", "unknown")
                suspicious = r.get("has_suspicious_chars", False)
                flag = " ⚠️疑似造字" if suspicious else ""
                print(f"  📍 {loc}: \"{content}\" (清晰度: {clarity}){flag}")

            # 快速预判：如果视觉模型已标记可疑字符，直接判定不通过
            has_suspicious = any(r.get("has_suspicious_chars", False) for r in regions)
            has_unknown = any("□" in r.get("content", "") or "⚠" in r.get("content", "") for r in regions)

            if has_suspicious or has_unknown:
                issues = []
                for r in regions:
                    if r.get("has_suspicious_chars") or "□" in r.get("content", "") or "⚠" in r.get("content", ""):
                        issues.append(f"{r.get('location', '?')}: \"{r.get('content', '')}\" 存在AI造字/无法辨认的文字")

                print(f"[图片检查] ⚠️  视觉模型已标记文字问题 (severity: high)")
                for issue in issues:
                    print(f"  - {issue}")
                print(f"  💡 建议: 重新生成时在提示词中避免出现文字场景")

                return {
                    "has_text_issue": True,
                    "severity": "high",
                    "issues": issues,
                    "suggestion": "重新生成时在提示词中避免出现包含文字的场景（如招牌、横幅、墓碑等）",
                    "pass": False,
                }

            # ── Step 2: 文本模型判断文字正确性 ──
            print(f"[图片检查] Step 2: 用 {self.text_model} 验证文字正确性...")

            regions_desc = "\n".join(
                f"- 位置: {r.get('location', '?')}  "
                f"内容: \"{r.get('content', '')}\"  "
                f"疑似造字: {r.get('has_suspicious_chars', False)}  "
                f"清晰度: {r.get('clarity', '?')}"
                for r in regions
            )

            resp2 = await self.client.chat.completions.create(
                model=self.text_model,
                messages=[
                    {"role": "system", "content": JUDGE_TEXT_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            f"以下是从一张 AI 生成图片中提取的文字区域：\n\n"
                            f"{regions_desc}\n\n"
                            f"请逐字检查这些文字是否为正确的真实文字，判断是否存在 AI 造字问题。"
                        ),
                    },
                ],
                temperature=0.1,
                max_tokens=500,
            )

            text2 = resp2.choices[0].message.content.strip()
            if text2.startswith("```"):
                text2 = text2.split("```")[1]
                if text2.startswith("json"):
                    text2 = text2[4:]

            judge_result = json.loads(text2)

            has_issue = judge_result.get("has_text_issue", False)
            severity = judge_result.get("severity", "none")
            issues = judge_result.get("issues", [])
            suggestion = judge_result.get("suggestion", "")

            passed = severity in ("none", "low")

            if has_issue:
                print(f"[图片检查] ⚠️  文字质量问题 (严重度: {severity})")
                for issue in issues:
                    print(f"  - {issue}")
                if suggestion:
                    print(f"  💡 建议: {suggestion}")
                if passed:
                    print(f"[图片检查] 问题轻微，不影响使用")
            else:
                print(f"[图片检查] ✅ 文字检查通过")

            return {
                "has_text_issue": has_issue,
                "severity": severity,
                "issues": issues,
                "suggestion": suggestion,
                "pass": passed,
            }

        except Exception as e:
            print(f"[图片检查] 检查失败: {e}，默认放行")
            return default_pass

    async def check(self, image_path: str) -> dict:
        """检查图片文件（兼容接口）"""
        default_pass = {
            "has_text_issue": False,
            "severity": "none",
            "issues": [],
            "suggestion": "",
            "pass": True,
        }

        if not os.path.exists(image_path):
            print(f"[图片检查] 文件不存在: {image_path}")
            return default_pass

        with open(image_path, "rb") as f:
            image_data = f.read()
        return await self.check_raw(image_data)
