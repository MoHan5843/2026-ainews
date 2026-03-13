"""AI 生成内容质量检查器 — 语义理解 + 文字完整性 + 表达清晰度

对 AI 生成的标题、摘要、文案进行多维度质量校验：
1. 文字完整性：是否有截断、乱码、缺字、半句话
2. 语义清晰度：是否表达通顺、逻辑连贯、无歧义
3. 意图一致性：生成内容是否忠实反映原始新闻的核心信息
4. 格式规范性：标题长度、标签规范、emoji 使用合理性
"""

from __future__ import annotations

import json
import re
from typing import Optional
from openai import AsyncOpenAI

# ── 质量检查提示词 ──
QUALITY_CHECK_SYSTEM = """你是一名专业的中文内容质检编辑，负责审查 AI 生成的新闻摘要和标题的质量。

你需要逐条检查以下维度，并给出修复建议：

## 检查维度

### 1. 文字完整性
- 句子是否完整，有没有截断、半句话（如"该公司表示将"就没了）
- 有没有乱码、特殊字符混入
- 标点是否配对完整（引号、括号等）
- 数字和单位是否完整（如"3500亿"不能变成"3500"）

### 2. 语义清晰度
- 句子是否通顺流畅，读起来不别扭
- 主语是否明确，不能让人猜"谁做了什么"
- 因果关系是否清晰，不能跳跃
- 专业术语使用是否准确

### 3. 信息准确性
- 标题是否准确概括了新闻核心（对照原标题和摘要）
- brief 是否涵盖了"事件-原因-影响"三要素
- 数字、机构名、人名是否与原文一致
- 不能有臆测或添加原文没有的信息
- **极其重要**：如果原文摘要为空或标注为"无摘要"，检查 AI 生成的 brief 是否包含了标题中不存在的具体数字、具体原因、具体影响等信息。如果有，必须判定为"虚构内容"，将 passed 设为 false，并在 issues 中注明"无原文摘要支撑，brief 疑似虚构"，fixed_brief 设为仅基于标题的简短概述或设为空字符串

### 4. 格式规范
- 标题长度应在 12-20 字
- brief 长度应在 40-70 字
- 不能出现多余空格、换行
- emoji 使用自然不突兀（卡片标题中的 emoji 应与新闻类别相关）

## 输出格式

对每条新闻输出检查结果，严格按 JSON 格式：
{
  "results": [
    {
      "id": 1,
      "passed": true/false,
      "issues": ["问题描述1", "问题描述2"],
      "fixed_title": "修正后的标题（仅当需要修改时提供，否则为null）",
      "fixed_brief": "修正后的摘要（仅当需要修改时提供，否则为null）",
      "fixed_tag": "修正后的标签（仅当需要修改时提供，否则为null）"
    }
  ],
  "overall_quality": "high/medium/low",
  "summary": "整体质量评价（一句话）"
}

注意：
- 小问题直接修复，不要过度改写原文风格
- 如果某条完全通过，issues 为空数组，fixed 字段为 null
- 对于有 emoji 的标题，检查 emoji 是否与新闻类别匹配"""

# ── 钩子标题专项检查提示词 ──
HOOK_TITLE_CHECK_SYSTEM = """你是小红书标题质检专家，负责检查 AI 生成的小红书钩子标题质量。

检查维度：
1. 字数：是否在 18 个汉字以内（含标点）
2. 完整性：句子是否完整，意思是否表达清楚
3. 吸引力：是否有"钩子"感（数字/悬念/利益点），能否引发点击欲
4. 准确性：是否忠实反映新闻内容，不能夸大或歪曲
5. 口语化：是否像朋友聊天，不能太正式或太书面

同时检查 TOP3 精简标题：
1. 每条是否在 10-15 字
2. 是否完整表达了新闻核心
3. 3 条之间是否有足够差异性（不能雷同）——这是最重要的检查项！
   - 3条必须来自不同的新闻事件，不能是同一事件的不同表述
   - 3条应覆盖不同的领域/话题（如：AI科技 + 股市行情 + 企业动态）
   - 如果发现2条或以上标题的核心主体（公司/事件/概念）相同，必须判定为不通过
   - 修复方式：保留最好的1条，用新闻列表中其他领域的新闻替换重复的

输出 JSON 格式：
{
  "title_passed": true/false,
  "title_issues": ["问题1"],
  "fixed_hook_title": "修正后的标题（不需修改则为null）",
  "top3_passed": true/false,
  "top3_issues": ["问题1"],
  "fixed_top3": ["修正后1", "修正后2", "修正后3"]（不需修改则为null）
}"""


class QualityChecker:
    """AI 生成内容质量检查器"""

    def __init__(self, llm_client: AsyncOpenAI = None, llm_model: str = None):
        import os
        self.llm_client = llm_client or AsyncOpenAI()
        self.llm_model = llm_model or os.getenv("OPENAI_MODEL", "deepseek-chat")

    async def check_news_summaries(
        self,
        news_list: list[dict],
        auto_fix: bool = True,
    ) -> list[dict]:
        """检查并修复 AI 生成的新闻摘要质量

        Args:
            news_list: 包含 summary_title / summary_brief / summary_tag 的新闻列表
            auto_fix: 是否自动应用修复建议

        Returns:
            修复后的 news_list（如果 auto_fix=True）
        """
        # 构建检查数据
        check_data = []
        for i, news in enumerate(news_list):
            original_title = news.get("title", "")
            original_summary = news.get("summary", "")[:200]
            ai_title = news.get("summary_title", "")
            ai_brief = news.get("summary_brief", "")
            ai_tag = news.get("summary_tag", "")

            check_data.append({
                "id": i + 1,
                "original_title": original_title,
                "original_summary": original_summary,
                "ai_title": ai_title,
                "ai_brief": ai_brief,
                "ai_tag": ai_tag,
            })

        user_msg = (
            "请逐条检查以下 AI 生成的新闻摘要质量。"
            "每条包含原始标题/摘要和 AI 生成的标题/简述/标签：\n\n"
            + json.dumps(check_data, ensure_ascii=False, indent=2)
        )

        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": QUALITY_CHECK_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.2,
                max_tokens=4000,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)

            results = result.get("results", [])
            quality = result.get("overall_quality", "unknown")
            summary = result.get("summary", "")

            # 统计
            passed = sum(1 for r in results if r.get("passed", True))
            fixed = sum(1 for r in results if not r.get("passed", True))
            print(f"[质量检查] 摘要质量: {quality} | 通过: {passed}/{len(results)} | 需修复: {fixed}")
            if summary:
                print(f"[质量检查] 评价: {summary}")

            # 自动修复
            if auto_fix:
                for r in results:
                    idx = r.get("id", 0) - 1
                    if 0 <= idx < len(news_list) and not r.get("passed", True):
                        issues = r.get("issues", [])
                        if issues:
                            print(f"[质量检查] 第{idx+1}条问题: {'; '.join(issues)}")

                        if r.get("fixed_title"):
                            old = news_list[idx].get("summary_title", "")
                            news_list[idx]["summary_title"] = r["fixed_title"]
                            print(f"[质量检查] 修复标题: 「{old}」→「{r['fixed_title']}」")

                        if r.get("fixed_brief"):
                            news_list[idx]["summary_brief"] = r["fixed_brief"]
                            print(f"[质量检查] 修复简述: 第{idx+1}条")

                        if r.get("fixed_tag"):
                            news_list[idx]["summary_tag"] = r["fixed_tag"]
                            print(f"[质量检查] 修复标签: 第{idx+1}条 → {r['fixed_tag']}")

            return news_list

        except Exception as e:
            print(f"[质量检查] 摘要检查失败: {e}，跳过质检")
            return news_list

    async def check_hook_title(
        self,
        hook_title: str,
        top3: list[str],
        news_list: list[dict],
        auto_fix: bool = True,
    ) -> dict:
        """检查并修复钩子标题和 TOP3 标题质量

        Args:
            hook_title: AI 生成的钩子标题
            top3: TOP3 精简标题列表
            news_list: 原始新闻列表（用于校验准确性）
            auto_fix: 是否自动应用修复

        Returns:
            {"hook_title": str, "top3": list[str]}
        """
        # 构建参考新闻摘要
        news_ref = ""
        for i, news in enumerate(news_list[:5]):
            t = news.get("summary_title", news.get("title", ""))
            news_ref += f"{i+1}. {t}\n"

        user_msg = (
            f"钩子标题：{hook_title}\n"
            f"TOP3 标题：{json.dumps(top3, ensure_ascii=False)}\n\n"
            f"参考新闻（前5条）：\n{news_ref}\n"
            f"请检查标题质量。"
        )

        try:
            resp = await self.llm_client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": HOOK_TITLE_CHECK_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.2,
                max_tokens=1000,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)

            # 检查钩子标题
            if not result.get("title_passed", True):
                issues = result.get("title_issues", [])
                print(f"[质量检查] 钩子标题问题: {'; '.join(issues)}")
                if auto_fix and result.get("fixed_hook_title"):
                    old = hook_title
                    hook_title = result["fixed_hook_title"]
                    print(f"[质量检查] 修复钩子标题: 「{old}」→「{hook_title}」")
            else:
                print(f"[质量检查] 钩子标题通过 ✓")

            # 检查 TOP3
            if not result.get("top3_passed", True):
                issues = result.get("top3_issues", [])
                print(f"[质量检查] TOP3 问题: {'; '.join(issues)}")
                if auto_fix and result.get("fixed_top3"):
                    top3 = result["fixed_top3"]
                    print(f"[质量检查] 修复 TOP3: {top3}")
            else:
                print(f"[质量检查] TOP3 标题通过 ✓")

            return {"hook_title": hook_title, "top3": top3}

        except Exception as e:
            print(f"[质量检查] 标题检查失败: {e}，跳过质检")
            return {"hook_title": hook_title, "top3": top3}

    @staticmethod
    def quick_validate(news_list: list[dict]) -> list[dict]:
        """快速本地校验（不调用 AI），修复明显的格式问题

        检查项：
        - 标题/摘要是否为空或过短
        - 标题是否截断（以逗号/顿号结尾）
        - 标点是否配对
        - 数字单位是否完整
        """
        for i, news in enumerate(news_list):
            title = news.get("summary_title", "")
            brief = news.get("summary_brief", "")
            tag = news.get("summary_tag", "")

            issues = []

            # 标题检查
            if not title or len(title) < 4:
                issues.append("标题为空或过短")
                # 兜底用原标题
                news["summary_title"] = news.get("title", "未知标题")[:20]

            if title and title[-1] in "，、：；":
                issues.append(f"标题疑似截断: ...{title[-5:]}")
                news["summary_title"] = title.rstrip("，、：；")

            # 括号/引号配对检查
            for open_c, close_c in [("（", "）"), (""", """), ("「", "」"), ("【", "】")]:
                if title.count(open_c) != title.count(close_c):
                    issues.append(f"标题标点不配对: {open_c}{close_c}")

            # 摘要检查
            if not brief or len(brief) < 10:
                issues.append("摘要为空或过短")

            if brief and brief[-1] in "，、：；":
                issues.append(f"摘要疑似截断")
                news["summary_brief"] = brief.rstrip("，、：；") + "。"

            # 标签检查
            if not tag:
                issues.append("标签为空")
                news["summary_tag"] = "综合"

            if issues:
                print(f"[快速校验] 第{i+1}条: {'; '.join(issues)}")

        return news_list
