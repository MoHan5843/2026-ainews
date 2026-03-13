"""记忆系统 - 核心存储层

功能：
1. 每日会话记录（运行摘要、采集/筛选/发布各阶段数据）
2. 内容表现追踪（发布内容 + 用户偏好信号）
3. 长期偏好画像（基于历史数据的用户兴趣演变）
4. AI 智能建议（基于累积数据提出内容策略优化建议）

数据库表：
- daily_sessions:  每日运行记录（时间、新闻源统计、筛选结果、发布结果）
- content_records: 已发布内容详情（标题、分类、评分、新闻条目）
- preference_signals: 用户偏好信号（手动调整、关注领域变化）
- ai_suggestions: AI 生成的优化建议历史
"""

import os
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Optional


class MemoryStore:
    """记忆系统存储"""

    def __init__(self, db_path: str = "data/ainews.db"):
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        self.db_path = db_path
        self._init_memory_tables()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_memory_tables(self):
        """初始化记忆系统相关表"""
        conn = self._get_conn()
        conn.executescript("""
            -- 每日运行会话记录
            CREATE TABLE IF NOT EXISTS daily_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_date TEXT NOT NULL,           -- 日期 YYYY-MM-DD
                schedule_time TEXT DEFAULT '',         -- 时段（早8点/午间11:30/晚6点/手动触发）
                started_at TEXT NOT NULL,              -- 开始时间
                finished_at TEXT DEFAULT NULL,         -- 结束时间
                duration_seconds REAL DEFAULT 0,       -- 耗时（秒）
                status TEXT DEFAULT 'running',         -- running/success/failed/partial

                -- 采集阶段
                total_crawled INTEGER DEFAULT 0,       -- 总采集条数
                sources_stats TEXT DEFAULT '{}',        -- 各源采集数 JSON
                failed_sources TEXT DEFAULT '[]',       -- 失败的源 JSON

                -- 筛选阶段
                after_dedup INTEGER DEFAULT 0,         -- 去重后条数
                after_sensitive INTEGER DEFAULT 0,      -- 敏感过滤后
                after_ai_filter INTEGER DEFAULT 0,      -- AI筛选后
                ai_score_distribution TEXT DEFAULT '{}', -- 评分分布 JSON

                -- 分类结果
                tech_count INTEGER DEFAULT 0,           -- 科技新闻条数
                finance_count INTEGER DEFAULT 0,         -- 财经新闻条数

                -- 发布结果
                publish_success INTEGER DEFAULT 0,      -- 发布成功数
                publish_failed INTEGER DEFAULT 0,        -- 发布失败数
                publish_details TEXT DEFAULT '[]',       -- 发布详情 JSON

                -- 飞书通知
                feishu_webhook_ok INTEGER DEFAULT 0,     -- Webhook 通知是否成功
                feishu_bitable_ok INTEGER DEFAULT 0,     -- 多维表格是否成功

                -- 异常与备注
                errors TEXT DEFAULT '[]',                -- 错误信息 JSON
                notes TEXT DEFAULT ''                     -- 人工备注
            );

            CREATE INDEX IF NOT EXISTS idx_session_date ON daily_sessions(session_date);
            CREATE INDEX IF NOT EXISTS idx_session_status ON daily_sessions(status);

            -- 已发布内容详情
            CREATE TABLE IF NOT EXISTS content_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,                      -- 关联 daily_sessions
                published_at TEXT NOT NULL,               -- 发布时间
                category TEXT NOT NULL,                   -- 科技/财经
                hook_title TEXT DEFAULT '',                -- 钩子标题
                news_items TEXT DEFAULT '[]',              -- 新闻条目 JSON
                copy_text TEXT DEFAULT '',                 -- 发布文案
                cover_path TEXT DEFAULT '',                -- 封面图路径
                card_path TEXT DEFAULT '',                 -- 详情卡片路径
                ai_scores TEXT DEFAULT '[]',               -- AI 评分详情 JSON

                -- 表现数据（后续可扩展对接小红书数据）
                estimated_quality TEXT DEFAULT '',         -- AI 预估质量评级
                topic_tags TEXT DEFAULT '[]',              -- 话题标签 JSON

                FOREIGN KEY (session_id) REFERENCES daily_sessions(id)
            );

            -- 用户偏好信号
            CREATE TABLE IF NOT EXISTS preference_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_date TEXT NOT NULL,                -- 信号产生日期
                signal_type TEXT NOT NULL,                 -- 信号类型
                signal_data TEXT DEFAULT '{}',              -- 信号数据 JSON
                source TEXT DEFAULT 'auto'                 -- auto(系统采集) / manual(用户操作)
            );

            CREATE INDEX IF NOT EXISTS idx_signal_date ON preference_signals(signal_date);

            -- AI 优化建议历史
            CREATE TABLE IF NOT EXISTS ai_suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                suggestion_type TEXT NOT NULL,              -- daily/weekly/topic/strategy
                content TEXT NOT NULL,                      -- 建议内容（Markdown）
                based_on TEXT DEFAULT '{}',                 -- 基于哪些数据 JSON
                is_applied INTEGER DEFAULT 0,               -- 是否已采纳
                applied_at TEXT DEFAULT NULL
            );
        """)
        conn.close()

    # ============================================================
    # 会话记录 CRUD
    # ============================================================
    def start_session(self, schedule_time: str = "") -> int:
        """开始一次新的会话，返回 session_id"""
        now = datetime.now()
        conn = self._get_conn()
        cursor = conn.execute(
            """INSERT INTO daily_sessions (session_date, schedule_time, started_at, status)
               VALUES (?, ?, ?, 'running')""",
            (now.strftime("%Y-%m-%d"), schedule_time, now.strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        session_id = cursor.lastrowid
        conn.close()
        return session_id

    def update_crawl_stats(self, session_id: int, total: int, sources: dict, failed: list):
        """更新采集阶段统计"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE daily_sessions
               SET total_crawled = ?, sources_stats = ?, failed_sources = ?
               WHERE id = ?""",
            (total, json.dumps(sources, ensure_ascii=False),
             json.dumps(failed, ensure_ascii=False), session_id),
        )
        conn.commit()
        conn.close()

    def update_filter_stats(self, session_id: int, after_dedup: int,
                            after_sensitive: int, after_ai: int,
                            score_dist: dict = None):
        """更新筛选阶段统计"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE daily_sessions
               SET after_dedup = ?, after_sensitive = ?, after_ai_filter = ?,
                   ai_score_distribution = ?
               WHERE id = ?""",
            (after_dedup, after_sensitive, after_ai,
             json.dumps(score_dist or {}, ensure_ascii=False), session_id),
        )
        conn.commit()
        conn.close()

    def update_category_stats(self, session_id: int, tech: int, finance: int):
        """更新分类统计"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE daily_sessions SET tech_count = ?, finance_count = ? WHERE id = ?""",
            (tech, finance, session_id),
        )
        conn.commit()
        conn.close()

    def update_publish_result(self, session_id: int, success: int, failed: int,
                              details: list):
        """更新发布结果"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE daily_sessions
               SET publish_success = ?, publish_failed = ?, publish_details = ?
               WHERE id = ?""",
            (success, failed, json.dumps(details, ensure_ascii=False), session_id),
        )
        conn.commit()
        conn.close()

    def update_feishu_result(self, session_id: int, webhook_ok: bool, bitable_ok: bool):
        """更新飞书通知结果"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE daily_sessions SET feishu_webhook_ok = ?, feishu_bitable_ok = ? WHERE id = ?""",
            (1 if webhook_ok else 0, 1 if bitable_ok else 0, session_id),
        )
        conn.commit()
        conn.close()

    def finish_session(self, session_id: int, status: str = "success", errors: list = None):
        """完成会话"""
        now = datetime.now()
        conn = self._get_conn()
        # 计算耗时
        row = conn.execute(
            "SELECT started_at FROM daily_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        duration = 0
        if row:
            started = datetime.strptime(row["started_at"], "%Y-%m-%d %H:%M:%S")
            duration = (now - started).total_seconds()

        conn.execute(
            """UPDATE daily_sessions
               SET finished_at = ?, duration_seconds = ?, status = ?, errors = ?
               WHERE id = ?""",
            (now.strftime("%Y-%m-%d %H:%M:%S"), duration, status,
             json.dumps(errors or [], ensure_ascii=False), session_id),
        )
        conn.commit()
        conn.close()

    def add_session_error(self, session_id: int, error_msg: str):
        """追加一条错误信息"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT errors FROM daily_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        errors = json.loads(row["errors"]) if row else []
        errors.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "msg": error_msg[:500],
        })
        conn.execute(
            "UPDATE daily_sessions SET errors = ? WHERE id = ?",
            (json.dumps(errors, ensure_ascii=False), session_id),
        )
        conn.commit()
        conn.close()

    # ============================================================
    # 内容记录
    # ============================================================
    def add_content_record(self, session_id: int, category: str,
                           hook_title: str, news_items: list,
                           copy_text: str = "", cover_path: str = "",
                           card_path: str = "", ai_scores: list = None,
                           topic_tags: list = None):
        """记录已发布的内容详情"""
        conn = self._get_conn()
        conn.execute(
            """INSERT INTO content_records
               (session_id, published_at, category, hook_title, news_items,
                copy_text, cover_path, card_path, ai_scores, topic_tags)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (session_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             category, hook_title,
             json.dumps(news_items, ensure_ascii=False),
             copy_text, cover_path, card_path,
             json.dumps(ai_scores or [], ensure_ascii=False),
             json.dumps(topic_tags or [], ensure_ascii=False)),
        )
        conn.commit()
        conn.close()

    # ============================================================
    # 偏好信号
    # ============================================================
    def add_preference_signal(self, signal_type: str, signal_data: dict,
                              source: str = "auto"):
        """记录一条偏好信号

        signal_type 类型：
        - topic_trend:   话题趋势（哪些话题持续高分）
        - source_quality: 新闻源质量（各源的有效产出率）
        - category_ratio: 科技/财经比例变化
        - time_pattern:   发布时段表现
        - filter_pattern:  筛选模式变化（敏感词命中率、AI过滤率）
        - manual_adjust:   用户手动调整偏好
        """
        conn = self._get_conn()
        conn.execute(
            """INSERT INTO preference_signals (signal_date, signal_type, signal_data, source)
               VALUES (?, ?, ?, ?)""",
            (datetime.now().strftime("%Y-%m-%d"), signal_type,
             json.dumps(signal_data, ensure_ascii=False), source),
        )
        conn.commit()
        conn.close()

    # ============================================================
    # 查询接口
    # ============================================================
    def get_sessions(self, days: int = 7) -> list[dict]:
        """获取最近 N 天的会话记录"""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT * FROM daily_sessions
               WHERE session_date >= ?
               ORDER BY started_at DESC""",
            (since,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_content_records(self, days: int = 7) -> list[dict]:
        """获取最近 N 天的内容记录"""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT cr.*, ds.session_date, ds.schedule_time
               FROM content_records cr
               JOIN daily_sessions ds ON cr.session_id = ds.id
               WHERE ds.session_date >= ?
               ORDER BY cr.published_at DESC""",
            (since,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_preference_signals(self, days: int = 30, signal_type: str = None) -> list[dict]:
        """获取偏好信号"""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        conn = self._get_conn()
        if signal_type:
            rows = conn.execute(
                """SELECT * FROM preference_signals
                   WHERE signal_date >= ? AND signal_type = ?
                   ORDER BY signal_date DESC""",
                (since, signal_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM preference_signals
                   WHERE signal_date >= ?
                   ORDER BY signal_date DESC""",
                (since,),
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_daily_summary(self, date: str = None) -> dict:
        """获取某一天的完整摘要"""
        date = date or datetime.now().strftime("%Y-%m-%d")
        conn = self._get_conn()

        # 当天所有会话
        sessions = conn.execute(
            "SELECT * FROM daily_sessions WHERE session_date = ? ORDER BY started_at",
            (date,),
        ).fetchall()

        # 当天内容记录
        session_ids = [s["id"] for s in sessions]
        contents = []
        if session_ids:
            placeholders = ",".join("?" * len(session_ids))
            contents = conn.execute(
                f"SELECT * FROM content_records WHERE session_id IN ({placeholders})",
                session_ids,
            ).fetchall()

        conn.close()
        return {
            "date": date,
            "sessions": [dict(s) for s in sessions],
            "contents": [dict(c) for c in contents],
            "total_sessions": len(sessions),
            "successful_sessions": sum(1 for s in sessions if s["status"] == "success"),
        }

    def get_topic_history(self, days: int = 14) -> list[dict]:
        """获取近期发布的话题分布，用于趋势分析"""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT cr.published_at, cr.category, cr.hook_title, cr.news_items, cr.topic_tags
               FROM content_records cr
               JOIN daily_sessions ds ON cr.session_id = ds.id
               WHERE ds.session_date >= ?
               ORDER BY cr.published_at""",
            (since,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ============================================================
    # AI 建议
    # ============================================================
    def save_suggestion(self, suggestion_type: str, content: str, based_on: dict = None):
        """保存一条 AI 优化建议"""
        conn = self._get_conn()
        conn.execute(
            """INSERT INTO ai_suggestions (created_at, suggestion_type, content, based_on)
               VALUES (?, ?, ?, ?)""",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), suggestion_type,
             content, json.dumps(based_on or {}, ensure_ascii=False)),
        )
        conn.commit()
        conn.close()

    def get_suggestions(self, days: int = 7, suggestion_type: str = None) -> list[dict]:
        """获取近期建议"""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        conn = self._get_conn()
        if suggestion_type:
            rows = conn.execute(
                """SELECT * FROM ai_suggestions
                   WHERE created_at >= ? AND suggestion_type = ?
                   ORDER BY created_at DESC""",
                (since, suggestion_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM ai_suggestions
                   WHERE created_at >= ?
                   ORDER BY created_at DESC""",
                (since,),
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def mark_suggestion_applied(self, suggestion_id: int):
        """标记建议已采纳"""
        conn = self._get_conn()
        conn.execute(
            "UPDATE ai_suggestions SET is_applied = 1, applied_at = ? WHERE id = ?",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), suggestion_id),
        )
        conn.commit()
        conn.close()

    # ============================================================
    # 统计聚合
    # ============================================================
    def get_stats_summary(self, days: int = 7) -> dict:
        """生成统计摘要（用于 AI 分析）"""
        conn = self._get_conn()
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        # 会话统计
        sessions = conn.execute(
            "SELECT * FROM daily_sessions WHERE session_date >= ? ORDER BY started_at",
            (since,),
        ).fetchall()

        total_sessions = len(sessions)
        success_sessions = sum(1 for s in sessions if s["status"] == "success")
        failed_sessions = sum(1 for s in sessions if s["status"] == "failed")

        # 采集数据汇总
        total_crawled = sum(s["total_crawled"] for s in sessions)
        total_published = sum(s["publish_success"] for s in sessions)
        avg_duration = (sum(s["duration_seconds"] for s in sessions) / total_sessions
                        if total_sessions else 0)

        # 新闻源质量统计
        source_totals = {}
        source_failures = {}
        for s in sessions:
            try:
                stats = json.loads(s["sources_stats"]) if s["sources_stats"] else {}
                for src, cnt in stats.items():
                    source_totals[src] = source_totals.get(src, 0) + cnt
            except (json.JSONDecodeError, TypeError):
                pass
            try:
                fails = json.loads(s["failed_sources"]) if s["failed_sources"] else []
                for f in fails:
                    source_failures[f] = source_failures.get(f, 0) + 1
            except (json.JSONDecodeError, TypeError):
                pass

        # 分类比例
        total_tech = sum(s["tech_count"] for s in sessions)
        total_finance = sum(s["finance_count"] for s in sessions)

        # 内容记录
        contents = conn.execute(
            """SELECT cr.category, cr.hook_title, cr.topic_tags
               FROM content_records cr
               JOIN daily_sessions ds ON cr.session_id = ds.id
               WHERE ds.session_date >= ?""",
            (since,),
        ).fetchall()

        # 话题提取
        all_tags = []
        for c in contents:
            try:
                tags = json.loads(c["topic_tags"]) if c["topic_tags"] else []
                all_tags.extend(tags)
            except (json.JSONDecodeError, TypeError):
                pass

        tag_freq = {}
        for t in all_tags:
            tag_freq[t] = tag_freq.get(t, 0) + 1
        top_tags = sorted(tag_freq.items(), key=lambda x: x[1], reverse=True)[:20]

        conn.close()
        return {
            "period_days": days,
            "total_sessions": total_sessions,
            "success_sessions": success_sessions,
            "failed_sessions": failed_sessions,
            "total_crawled": total_crawled,
            "total_published": total_published,
            "avg_duration_seconds": round(avg_duration, 1),
            "source_totals": source_totals,
            "source_failures": source_failures,
            "tech_count": total_tech,
            "finance_count": total_finance,
            "category_ratio": (f"{total_tech}:{total_finance}"
                               if (total_tech + total_finance) > 0 else "N/A"),
            "top_tags": top_tags,
            "content_count": len(contents),
        }
