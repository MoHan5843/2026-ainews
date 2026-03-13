"""记忆系统 - AI 分析器

功能：
1. 每日运行报告（当日各时段执行摘要 + 异常诊断）
2. 周度趋势分析（话题分布变化、新闻源质量趋势、分类比例变化）
3. 长期偏好建议（基于累积数据给出内容策略、筛选阈值、新闻源调整建议）
4. 异常预警（连续失败、采集量异常下降、某源持续故障）
"""

import os
import json
from datetime import datetime, timedelta
from openai import AsyncOpenAI
from dotenv import load_dotenv
from src.memory.memory_store import MemoryStore

load_dotenv()

# 每日报告 Prompt
DAILY_REPORT_SYSTEM = """你是一位运营分析专家，负责分析"小红书财经科技博主"的每日自动发布系统运行情况。

请根据提供的运行数据，生成一份简洁、有洞察力的每日报告，包括：

## 📊 今日运行概况
- 执行次数、成功/失败率
- 总采集量、最终发布量、转化漏斗
- 平均耗时

## 📡 新闻源表现
- 哪些源产出最多？哪些失败了？
- 是否有源需要检查或禁用？

## 🎯 内容质量评估
- 今天发布了什么主题？
- AI 筛选通过率如何？
- 科技/财经比例是否均衡？

## ⚠️ 异常与风险
- 是否有任务失败？原因是什么？
- 是否有趋势性问题需要关注？

## 💡 明日建议
- 基于今天的数据，明天需要关注什么？

格式要求：使用 Markdown，简洁清晰，重点突出，避免冗余。"""

# 偏好分析 Prompt
PREFERENCE_ANALYSIS_SYSTEM = """你是一位内容策略顾问，负责分析"小红书财经科技博主"的长期内容偏好趋势。

基于最近一段时间的发布数据，分析：

## 📈 内容趋势
- 最近高频出现的话题/关键词是什么？
- 科技 vs 财经的内容比例变化
- 是否存在同质化（同类话题反复出现）？

## 🎯 用户偏好画像
- 系统选中的内容呈现什么偏好？
- AI 筛选倾向于给哪类内容高分？
- 是否需要调整评分权重？

## 🔧 优化建议
请给出 3-5 条具体、可执行的优化建议，例如：
- 调整某个新闻源的优先级
- 增加或减少某类话题的权重
- 调整 AI 筛选的评分维度
- 优化发布时段或频率
- 新增/删减新闻源

每条建议都要有数据依据，不要泛泛而谈。

格式要求：使用 Markdown，结构清晰。"""


class MemoryAnalyzer:
    """记忆系统 AI 分析器"""

    def __init__(self, memory: MemoryStore = None):
        self.memory = memory or MemoryStore()
        self.client = AsyncOpenAI()
        self.model = os.getenv("OPENAI_MODEL", "deepseek-chat")

    # ============================================================
    # 每日报告
    # ============================================================
    async def generate_daily_report(self, date: str = None) -> str:
        """生成每日运行报告

        Args:
            date: 日期字符串 YYYY-MM-DD，默认今天

        Returns:
            Markdown 格式的报告文本
        """
        date = date or datetime.now().strftime("%Y-%m-%d")
        summary = self.memory.get_daily_summary(date)

        if not summary["sessions"]:
            return f"# 📋 {date} 运行报告\n\n今日暂无运行记录。"

        # 构建数据上下文
        data_text = self._format_daily_data(summary)

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": DAILY_REPORT_SYSTEM},
                    {"role": "user", "content": f"以下是 {date} 的运行数据：\n\n{data_text}"},
                ],
                temperature=0.3,
                max_tokens=2000,
            )
            report = resp.choices[0].message.content.strip()
            # 保存报告作为建议
            self.memory.save_suggestion(
                "daily",
                report,
                {"date": date, "sessions": len(summary["sessions"])},
            )
            return report
        except Exception as e:
            return f"# 📋 {date} 运行报告\n\n⚠️ AI 分析失败: {e}\n\n## 原始数据\n\n{data_text}"

    def _format_daily_data(self, summary: dict) -> str:
        """将每日摘要格式化为 AI 可读的文本"""
        lines = []
        lines.append(f"日期: {summary['date']}")
        lines.append(f"总会话数: {summary['total_sessions']}")
        lines.append(f"成功会话: {summary['successful_sessions']}")
        lines.append("")

        for i, s in enumerate(summary["sessions"], 1):
            lines.append(f"--- 会话 {i} ---")
            lines.append(f"时段: {s['schedule_time']}")
            lines.append(f"时间: {s['started_at']} → {s.get('finished_at', '进行中')}")
            lines.append(f"状态: {s['status']}")
            lines.append(f"耗时: {s['duration_seconds']:.0f} 秒")
            lines.append(f"采集: {s['total_crawled']} 条")

            if s["sources_stats"]:
                try:
                    stats = json.loads(s["sources_stats"])
                    lines.append(f"各源采集: {stats}")
                except (json.JSONDecodeError, TypeError):
                    pass

            if s["failed_sources"]:
                try:
                    fails = json.loads(s["failed_sources"])
                    if fails:
                        lines.append(f"失败源: {fails}")
                except (json.JSONDecodeError, TypeError):
                    pass

            lines.append(f"去重后: {s['after_dedup']} → 敏感过滤后: {s['after_sensitive']} → AI筛选后: {s['after_ai_filter']}")
            lines.append(f"科技: {s['tech_count']} 条, 财经: {s['finance_count']} 条")
            lines.append(f"发布: 成功 {s['publish_success']}, 失败 {s['publish_failed']}")
            lines.append(f"飞书: Webhook {'✅' if s['feishu_webhook_ok'] else '❌'}, 表格 {'✅' if s['feishu_bitable_ok'] else '❌'}")

            if s["errors"]:
                try:
                    errors = json.loads(s["errors"])
                    if errors:
                        lines.append(f"错误: {errors}")
                except (json.JSONDecodeError, TypeError):
                    pass
            lines.append("")

        if summary["contents"]:
            lines.append("--- 发布内容 ---")
            for c in summary["contents"]:
                lines.append(f"[{c['category']}] {c['hook_title']}")
                try:
                    items = json.loads(c["news_items"])
                    for item in items[:3]:
                        if isinstance(item, dict):
                            lines.append(f"  - {item.get('title', item)}")
                        else:
                            lines.append(f"  - {item}")
                except (json.JSONDecodeError, TypeError):
                    pass
            lines.append("")

        return "\n".join(lines)

    # ============================================================
    # 长期偏好分析
    # ============================================================
    async def analyze_preferences(self, days: int = 14) -> str:
        """分析长期偏好趋势并提出建议

        Args:
            days: 分析天数

        Returns:
            Markdown 格式的分析报告
        """
        stats = self.memory.get_stats_summary(days)
        topic_history = self.memory.get_topic_history(days)
        recent_suggestions = self.memory.get_suggestions(days=7)

        # 构建数据上下文
        data_text = self._format_preference_data(stats, topic_history, recent_suggestions)

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": PREFERENCE_ANALYSIS_SYSTEM},
                    {"role": "user", "content": f"以下是最近 {days} 天的运营数据：\n\n{data_text}"},
                ],
                temperature=0.4,
                max_tokens=2500,
            )
            analysis = resp.choices[0].message.content.strip()
            # 保存为建议
            self.memory.save_suggestion(
                "weekly" if days >= 7 else "daily",
                analysis,
                {"days": days, "sessions": stats["total_sessions"]},
            )
            return analysis
        except Exception as e:
            return f"# 📈 偏好分析（近 {days} 天）\n\n⚠️ AI 分析失败: {e}\n\n## 原始统计\n\n{data_text}"

    def _format_preference_data(self, stats: dict, topics: list, suggestions: list) -> str:
        """格式化偏好分析数据"""
        lines = []
        lines.append(f"## 运营统计（近 {stats['period_days']} 天）")
        lines.append(f"总运行次数: {stats['total_sessions']} (成功: {stats['success_sessions']}, 失败: {stats['failed_sessions']})")
        lines.append(f"总采集量: {stats['total_crawled']} 条")
        lines.append(f"总发布量: {stats['total_published']} 条")
        lines.append(f"发布内容数: {stats['content_count']} 篇")
        lines.append(f"平均耗时: {stats['avg_duration_seconds']} 秒")
        lines.append(f"科技/财经比例: {stats['category_ratio']}")
        lines.append("")

        if stats["source_totals"]:
            lines.append("## 新闻源产出（按总量排序）")
            sorted_sources = sorted(stats["source_totals"].items(), key=lambda x: x[1], reverse=True)
            for src, cnt in sorted_sources:
                fail_cnt = stats["source_failures"].get(src, 0)
                fail_note = f" (失败 {fail_cnt} 次)" if fail_cnt else ""
                lines.append(f"  {src}: {cnt} 条{fail_note}")
            lines.append("")

        if stats["source_failures"]:
            lines.append("## 故障源")
            for src, cnt in stats["source_failures"].items():
                lines.append(f"  {src}: 失败 {cnt} 次")
            lines.append("")

        if stats["top_tags"]:
            lines.append("## 高频话题标签 TOP20")
            for tag, cnt in stats["top_tags"]:
                lines.append(f"  {tag}: {cnt} 次")
            lines.append("")

        if topics:
            lines.append("## 近期发布内容")
            for t in topics[-20:]:
                lines.append(f"  [{t.get('category', '')}] {t.get('hook_title', '无标题')}")
            lines.append("")

        if suggestions:
            lines.append("## 近期 AI 建议（供参考避免重复）")
            for s in suggestions[:3]:
                lines.append(f"  [{s['suggestion_type']}] {s['content'][:200]}...")
            lines.append("")

        return "\n".join(lines)

    # ============================================================
    # 异常检测
    # ============================================================
    def check_anomalies(self, days: int = 3) -> list[dict]:
        """检测近期异常，返回预警列表

        检测项目：
        - 连续任务失败
        - 采集量显著下降
        - 新闻源持续故障
        - 发布成功率下降
        """
        sessions = self.memory.get_sessions(days)
        if not sessions:
            return []

        anomalies = []

        # 1. 连续失败检测
        consecutive_fails = 0
        for s in sessions:
            if s["status"] == "failed":
                consecutive_fails += 1
            else:
                break
        if consecutive_fails >= 2:
            anomalies.append({
                "level": "high",
                "type": "consecutive_failure",
                "message": f"⚠️ 连续 {consecutive_fails} 次任务失败",
                "suggestion": "检查网络连接、API Key 是否有效、Mac 是否处于睡眠状态",
            })

        # 2. 采集量异常（低于近期平均的 50%）
        crawl_counts = [s["total_crawled"] for s in sessions if s["total_crawled"] > 0]
        if len(crawl_counts) >= 3:
            avg = sum(crawl_counts) / len(crawl_counts)
            latest = crawl_counts[0] if crawl_counts else 0
            if latest < avg * 0.5 and latest > 0:
                anomalies.append({
                    "level": "medium",
                    "type": "low_crawl_count",
                    "message": f"⚠️ 最近一次采集量 ({latest}) 低于均值 ({avg:.0f}) 的 50%",
                    "suggestion": "检查新闻源接口是否有变化",
                })

        # 3. 持续故障源
        source_fail_counts = {}
        for s in sessions:
            try:
                fails = json.loads(s["failed_sources"]) if s["failed_sources"] else []
                for f in fails:
                    source_fail_counts[f] = source_fail_counts.get(f, 0) + 1
            except (json.JSONDecodeError, TypeError):
                pass

        for src, cnt in source_fail_counts.items():
            if cnt >= len(sessions) * 0.8:  # 80% 以上的会话都失败
                anomalies.append({
                    "level": "medium",
                    "type": "source_persistent_failure",
                    "message": f"⚠️ {src} 在最近 {days} 天持续故障（{cnt}/{len(sessions)} 次失败）",
                    "suggestion": f"考虑临时禁用 {src} 或检查其接口变化",
                })

        # 4. 发布成功率
        total_pub = sum(s["publish_success"] + s["publish_failed"] for s in sessions)
        success_pub = sum(s["publish_success"] for s in sessions)
        if total_pub > 0 and success_pub / total_pub < 0.8:
            anomalies.append({
                "level": "high",
                "type": "low_publish_rate",
                "message": f"⚠️ 发布成功率偏低: {success_pub}/{total_pub} ({success_pub/total_pub*100:.0f}%)",
                "suggestion": "检查小红书登录态是否过期",
            })

        return anomalies

    # ============================================================
    # 偏好信号自动采集
    # ============================================================
    def collect_session_signals(self, session_id: int):
        """从已完成的会话中自动提取偏好信号"""
        conn = self.memory._get_conn()
        session = conn.execute(
            "SELECT * FROM daily_sessions WHERE id = ?", (session_id,)
        ).fetchone()

        if not session:
            conn.close()
            return

        # 信号1: 新闻源质量
        try:
            stats = json.loads(session["sources_stats"]) if session["sources_stats"] else {}
            if stats:
                self.memory.add_preference_signal("source_quality", {
                    "date": session["session_date"],
                    "sources": stats,
                    "total": session["total_crawled"],
                })
        except (json.JSONDecodeError, TypeError):
            pass

        # 信号2: 分类比例
        if session["tech_count"] > 0 or session["finance_count"] > 0:
            self.memory.add_preference_signal("category_ratio", {
                "date": session["session_date"],
                "tech": session["tech_count"],
                "finance": session["finance_count"],
                "ratio": (f"{session['tech_count']}:{session['finance_count']}"),
            })

        # 信号3: 筛选漏斗
        if session["total_crawled"] > 0:
            self.memory.add_preference_signal("filter_pattern", {
                "date": session["session_date"],
                "total": session["total_crawled"],
                "after_dedup": session["after_dedup"],
                "after_sensitive": session["after_sensitive"],
                "after_ai": session["after_ai_filter"],
                "pass_rate": round(session["after_ai_filter"] / session["total_crawled"] * 100, 1)
                if session["total_crawled"] > 0 else 0,
            })

        conn.close()
