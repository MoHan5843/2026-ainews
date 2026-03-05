"""AI 内容改写 - 小红书风格"""

import json
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

SYSTEM_PROMPT = """你是一个爱看新闻的大哥哥，把新闻用自己的话讲给朋友听，发在小红书上。

严格遵守以下规则：
1. 严格基于原文事实，不编造、不臆测、不夸大任何信息
2. 标题20字以内，带1-2个emoji，自然不做作
3. 正文分2-4段，说人话，简洁直白，不啰嗦
4. 绝对禁止使用以下词汇和句式：
   - "值得注意的是" "总的来说" "让我们拭目以待" "众所周知"
   - "不禁让人" "引发了广泛关注" "据悉" "事实上"
   - "小伙伴们" "家人们" "姐妹们" "宝子们"
   - 任何总结性、升华性的结尾
5. 语气像跟朋友聊天：直白、亲切、不端着
6. 结尾可以一句话引导评论，要自然，别刻意
7. 附带3-5个话题标签，用 # 号开头
8. 绝对不要提及新闻来源、出处、媒体名称（如"据XX报道"、"来源：XX"等），直接讲事情本身

请严格按以下 JSON 格式输出（不要输出其他内容）：
{
  "title": "改写后的标题",
  "content": "改写后的正文（包含话题标签）"
}"""


class Rewriter:
    """AI 内容改写"""

    def __init__(self, model: str = "deepseek-chat", temperature: float = 0.7, max_tokens: int = 1000):
        self.client = AsyncOpenAI()
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def rewrite(self, title: str, summary: str) -> dict:
        """将新闻改写为小红书风格

        Args:
            title: 原始新闻标题
            summary: 原始新闻摘要

        Returns:
            {"title": "改写标题", "content": "改写正文"}
        """
        user_msg = f"新闻标题：{title}"
        if summary:
            user_msg += f"\n新闻摘要：{summary}"

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            text = resp.choices[0].message.content.strip()
            # 尝试提取 JSON
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)
            print(f"[AI改写] {title} -> {result.get('title', '')}")
            return result
        except json.JSONDecodeError:
            print(f"[AI改写] JSON 解析失败，原文返回: {text[:100]}")
            return {"title": title, "content": text}
        except Exception as e:
            print(f"[AI改写] 失败: {e}")
            return {"title": title, "content": summary}
