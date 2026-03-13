"""飞书通知 - Webhook 消息推送 + 多维表格记录

功能：
1. 发布成功/失败后通过飞书 Webhook 推送通知
2. 自动创建飞书多维表格（Bitable）并配置字段
3. 每次发布自动将记录写入多维表格（序号、日期、分类、标题、文案、图片、状态）
4. 附带暖心祝福语 🌟
"""

import os
import json
import random
import httpx
from datetime import datetime

BLESSINGS = [
    "祝你工作顺利、生活开心！😊",
    "今天也是充满能量的一天，加油！💪",
    "愿你的每一天都如新闻一样精彩！🌟",
    "工作顺利，万事如意！生活开心每一天～🎉",
    "又是高效产出的一天，棒棒的！✨",
    "祝你今天心情好好，一切顺利！🌈",
    "新的一天，新的精彩，工作顺利哦～☀️",
    "发布完成啦！记得休息一下，生活开心最重要！🍃",
    "今日份的勤奋已打卡 ✅ 祝一切顺遂！",
    "内容已经飞向小红书了～祝你工作顺利、生活美好！🚀",
]

# 多维表格字段类型
FIELD_TEXT = 1
FIELD_NUMBER = 2
FIELD_SINGLE_SELECT = 3
FIELD_DATE = 5
FIELD_ATTACHMENT = 17
FIELD_AUTO_NUMBER = 1005

# 多维表格字段定义
BITABLE_FIELDS = [
    {"field_name": "序号", "type": FIELD_AUTO_NUMBER},
    {"field_name": "发布日期", "type": FIELD_DATE, "property": {"date_formatter": "yyyy-MM-dd HH:mm"}},
    {"field_name": "分类", "type": FIELD_SINGLE_SELECT, "property": {
        "options": [
            {"name": "科技", "color": 0},
            {"name": "财经", "color": 1},
            {"name": "综合", "color": 2},
        ]
    }},
    {"field_name": "标题", "type": FIELD_TEXT},
    {"field_name": "文案", "type": FIELD_TEXT},
    {"field_name": "封面图", "type": FIELD_ATTACHMENT},
    {"field_name": "详情卡片", "type": FIELD_ATTACHMENT},
    {"field_name": "状态", "type": FIELD_SINGLE_SELECT, "property": {
        "options": [
            {"name": "成功", "color": 0},
            {"name": "失败", "color": 7},
        ]
    }},
]


class FeishuNotifier:
    """飞书通知（Webhook + 多维表格记录）"""

    def __init__(self, webhook_url=None, app_id=None, app_secret=None,
                 bitable_app_token=None, bitable_table_id=None):
        self.webhook_url = webhook_url or os.getenv("FEISHU_WEBHOOK_URL", "")
        self.app_id = app_id or os.getenv("FEISHU_APP_ID", "")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET", "")
        self.bitable_app_token = bitable_app_token or os.getenv("FEISHU_BITABLE_APP_TOKEN", "")
        self.bitable_table_id = bitable_table_id or os.getenv("FEISHU_BITABLE_TABLE_ID", "")
        self._tenant_token = None

    async def _get_tenant_token(self) -> str:
        """获取飞书 tenant_access_token"""
        if self._tenant_token:
            return self._tenant_token
        if not self.app_id or not self.app_secret:
            return ""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                    json={"app_id": self.app_id, "app_secret": self.app_secret}
                )
                data = resp.json()
                if data.get("code") == 0:
                    self._tenant_token = data.get("tenant_access_token", "")
                    return self._tenant_token
                else:
                    print(f"[飞书] 获取 token 失败: {data}")
        except Exception as e:
            print(f"[飞书] 获取 token 异常: {e}")
        return ""

    def _auth_headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # ============================================================
    # Webhook 通知
    # ============================================================
    async def send_publish_notification(self, publish_results: list, schedule_time: str = "") -> bool:
        if not self.webhook_url:
            print("[飞书] ⚠️ 未配置 Webhook URL，跳过通知")
            return False

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d %H:%M")
        blessing = random.choice(BLESSINGS)
        all_success = all(r.get("success") for r in publish_results)
        status_emoji = "✅" if all_success else "⚠️"
        status_text = "全部发布成功" if all_success else "部分发布异常"

        detail_lines = []
        for r in publish_results:
            emoji = "✅" if r.get("success") else "❌"
            detail_lines.append(f"{emoji} {r.get('label', '')}笔记：{r.get('title', '未知')}")
        details = "\n".join(detail_lines)
        time_info = f"（{schedule_time}定时任务）" if schedule_time else ""

        # 多维表格链接
        bitable_info = ""
        if self.bitable_app_token:
            bitable_url = f"https://bytedance.larkoffice.com/base/{self.bitable_app_token}"
            bitable_info = f"\n\n📊 [查看发布记录表格]({bitable_url})"

        card_message = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": f"{status_emoji} 小红书发布通知{time_info}"},
                    "template": "green" if all_success else "orange"
                },
                "elements": [
                    {"tag": "div", "text": {"tag": "lark_md",
                        "content": f"**📅 时间**：{date_str}\n**📊 状态**：{status_text}\n\n**📝 发布详情**：\n{details}{bitable_info}"}},
                    {"tag": "hr"},
                    {"tag": "div", "text": {"tag": "lark_md", "content": f"💌 {blessing}"}},
                ]
            }
        }

        if self.bitable_app_token:
            bitable_url = f"https://bytedance.larkoffice.com/base/{self.bitable_app_token}"
            card_message["card"]["elements"].append({
                "tag": "action",
                "actions": [{"tag": "button", "text": {"tag": "plain_text", "content": "📊 查看发布记录表格"},
                             "url": bitable_url, "type": "primary"}]
            })

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self.webhook_url, json=card_message)
                data = resp.json()
                if data.get("code") == 0 or data.get("StatusCode") == 0:
                    print("[飞书] ✅ 通知发送成功")
                    return True
                else:
                    print(f"[飞书] ⚠️ 通知发送异常: {data}")
                    return False
        except Exception as e:
            print(f"[飞书] ❌ 通知发送失败: {e}")
            return False

    # ============================================================
    # 多维表格：自动创建
    # ============================================================
    async def create_bitable(self, title: str = "小红书发布记录") -> dict:
        """自动创建飞书多维表格并配置字段

        Returns:
            {"app_token": "...", "table_id": "...", "url": "..."} 或 空 dict
        """
        token = await self._get_tenant_token()
        if not token:
            print("[飞书] ❌ 无法获取 access_token，请检查 App ID / App Secret")
            return {}

        headers = self._auth_headers(token)

        async with httpx.AsyncClient(timeout=30) as client:
            # 第1步：创建多维表格
            print(f"[飞书] 📊 创建多维表格「{title}」...")
            create_resp = await client.post(
                "https://open.feishu.cn/open-apis/bitable/v1/apps",
                headers=headers,
                json={"name": title}
            )
            create_data = create_resp.json()

            if create_data.get("code") != 0:
                print(f"[飞书] ❌ 创建多维表格失败: {create_data}")
                return {}

            app_info = create_data.get("data", {}).get("app", {})
            app_token = app_info.get("app_token", "")
            # 新创建的多维表格自带一个默认表
            default_table_id = app_info.get("default_table_id", "")
            bitable_url = app_info.get("url", f"https://bytedance.larkoffice.com/base/{app_token}")

            print(f"[飞书] ✅ 多维表格创建成功")
            print(f"       app_token: {app_token}")
            print(f"       table_id:  {default_table_id}")
            print(f"       URL: {bitable_url}")

            # 第2步：在默认表中添加自定义字段
            print(f"\n[飞书] 🔧 配置数据表字段...")
            table_id = default_table_id

            for field_def in BITABLE_FIELDS:
                field_body = {
                    "field_name": field_def["field_name"],
                    "type": field_def["type"],
                }
                if "property" in field_def:
                    field_body["property"] = field_def["property"]

                field_resp = await client.post(
                    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/fields",
                    headers=headers,
                    json=field_body,
                )
                field_data = field_resp.json()
                if field_data.get("code") == 0:
                    print(f"       ✅ 字段「{field_def['field_name']}」创建成功")
                else:
                    print(f"       ⚠️ 字段「{field_def['field_name']}」: {field_data.get('msg', field_data)}")

            # 保存到实例
            self.bitable_app_token = app_token
            self.bitable_table_id = table_id

            return {
                "app_token": app_token,
                "table_id": table_id,
                "url": bitable_url,
            }

    # ============================================================
    # 多维表格：上传图片附件
    # ============================================================
    async def _upload_image(self, token: str, image_path: str) -> str:
        """上传图片到多维表格，返回 file_token"""
        if not os.path.exists(image_path):
            return ""
        try:
            file_name = os.path.basename(image_path)
            file_size = os.path.getsize(image_path)

            async with httpx.AsyncClient(timeout=30) as client:
                with open(image_path, "rb") as f:
                    resp = await client.post(
                        f"https://open.feishu.cn/open-apis/drive/v1/medias/upload_all",
                        headers={"Authorization": f"Bearer {token}"},
                        data={
                            "file_name": file_name,
                            "parent_type": "bitable_image",
                            "parent_node": self.bitable_app_token,
                            "size": str(file_size),
                        },
                        files={"file": (file_name, f, "image/png")},
                    )
                data = resp.json()
                if data.get("code") == 0:
                    file_token = data.get("data", {}).get("file_token", "")
                    return file_token
                else:
                    print(f"[飞书] ⚠️ 图片上传失败: {data.get('msg', data)}")
        except Exception as e:
            print(f"[飞书] ⚠️ 图片上传异常: {e}")
        return ""

    # ============================================================
    # 多维表格：自动补建缺失字段
    # ============================================================
    async def _ensure_detail_card_field(self, token: str, headers: dict):
        """检查多维表格是否有「详情卡片」字段，没有则自动创建"""
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                # 获取现有字段列表
                resp = await client.get(
                    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.bitable_app_token}"
                    f"/tables/{self.bitable_table_id}/fields",
                    headers=headers,
                )
                data = resp.json()
                if data.get("code") != 0:
                    return

                existing_fields = {
                    f["field_name"] for f in data.get("data", {}).get("items", [])
                }

                if "详情卡片" not in existing_fields:
                    print("[飞书] 🔧 补建「详情卡片」附件字段...")
                    create_resp = await client.post(
                        f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.bitable_app_token}"
                        f"/tables/{self.bitable_table_id}/fields",
                        headers=headers,
                        json={"field_name": "详情卡片", "type": FIELD_ATTACHMENT},
                    )
                    create_data = create_resp.json()
                    if create_data.get("code") == 0:
                        print("[飞书] ✅「详情卡片」字段创建成功")
                    else:
                        print(f"[飞书] ⚠️ 创建字段失败: {create_data.get('msg', create_data)}")
        except Exception as e:
            print(f"[飞书] ⚠️ 检查字段异常（不影响写入）: {e}")

    # ============================================================
    # 多维表格：写入发布记录
    # ============================================================
    async def add_bitable_records(self, publish_results: list) -> bool:
        """将发布结果写入多维表格

        Args:
            publish_results: [{"label", "title", "content_preview", "success", "images"}]
        """
        if not self.bitable_app_token or not self.bitable_table_id:
            print("[飞书] ⚠️ 未配置多维表格，跳过记录")
            return False

        token = await self._get_tenant_token()
        if not token:
            return False

        headers = self._auth_headers(token)

        # 自动补建「详情卡片」字段（兼容已有表格）
        await self._ensure_detail_card_field(token, headers)

        now = datetime.now()
        # 飞书日期字段使用毫秒级时间戳
        timestamp_ms = int(now.timestamp() * 1000)

        records = []
        for r in publish_results:
            fields = {
                "发布日期": timestamp_ms,
                "分类": r.get("label", "综合"),
                "标题": r.get("title", ""),
                "文案": r.get("content_preview", "")[:2000],
                "状态": "成功" if r.get("success") else "失败",
            }

            # 上传图片（封面图 + 详情卡片）
            images = r.get("images", [])
            if images and isinstance(images, list):
                # 第1张 → 封面图字段
                if len(images) >= 1 and images[0] and os.path.exists(str(images[0])):
                    file_token = await self._upload_image(token, str(images[0]))
                    if file_token:
                        fields["封面图"] = [{"file_token": file_token}]
                # 第2张 → 详情卡片字段
                if len(images) >= 2 and images[1] and os.path.exists(str(images[1])):
                    file_token2 = await self._upload_image(token, str(images[1]))
                    if file_token2:
                        fields["详情卡片"] = [{"file_token": file_token2}]

            records.append({"fields": fields})

        if not records:
            return False

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.bitable_app_token}"
                    f"/tables/{self.bitable_table_id}/records/batch_create",
                    headers=headers,
                    json={"records": records},
                )
                data = resp.json()
                if data.get("code") == 0:
                    count = len(data.get("data", {}).get("records", []))
                    print(f"[飞书] ✅ 已写入 {count} 条发布记录到多维表格")
                    return True
                else:
                    print(f"[飞书] ⚠️ 写入多维表格失败: {data.get('msg', data)}")
                    return False
        except Exception as e:
            print(f"[飞书] ❌ 写入多维表格异常: {e}")
            return False

    # ============================================================
    # 一站式通知（Webhook + 多维表格）
    # ============================================================
    async def notify(self, publish_results: list, schedule_time: str = "") -> dict:
        """一站式通知：发送 Webhook + 写入多维表格

        Returns:
            {"webhook": bool, "bitable": bool}
        """
        results = {}
        results["webhook"] = await self.send_publish_notification(publish_results, schedule_time)
        results["bitable"] = await self.add_bitable_records(publish_results)
        return results
