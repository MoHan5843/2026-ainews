"""SQLite 数据库操作"""

import sqlite3
import os
from typing import Optional
from src.crawlers.base import NewsItem


class Database:
    """新闻数据存储"""

    def __init__(self, db_path: str = "data/ainews.db"):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                summary TEXT DEFAULT '',
                url TEXT DEFAULT '',
                source TEXT DEFAULT '',
                hot_score INTEGER DEFAULT 0,
                category TEXT DEFAULT '',
                image_url TEXT DEFAULT '',
                crawled_at TEXT NOT NULL,
                is_published INTEGER DEFAULT 0,
                published_at TEXT DEFAULT NULL,
                rewritten_title TEXT DEFAULT NULL,
                rewritten_content TEXT DEFAULT NULL,
                cover_path TEXT DEFAULT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_title ON news(title);
            CREATE INDEX IF NOT EXISTS idx_published ON news(is_published);
        """)
        conn.close()

    def exists(self, title: str) -> bool:
        """检查标题是否已存在（去重）"""
        conn = self._get_conn()
        row = conn.execute("SELECT 1 FROM news WHERE title = ?", (title,)).fetchone()
        conn.close()
        return row is not None

    def save_news(self, item: NewsItem) -> Optional[int]:
        """保存新闻，已存在则跳过，返回 id"""
        if self.exists(item.title):
            return None
        conn = self._get_conn()
        cursor = conn.execute(
            """INSERT INTO news (title, summary, url, source, hot_score, category, image_url, crawled_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.title, item.summary, item.url, item.source,
             item.hot_score, item.category, item.image_url, item.crawled_at),
        )
        conn.commit()
        news_id = cursor.lastrowid
        conn.close()
        return news_id

    def save_or_get_id(self, item: NewsItem) -> int:
        """保存新闻并返回 id；若已存在则返回已有记录的 id"""
        news_id = self.save_news(item)
        if news_id is not None:
            return news_id
        conn = self._get_conn()
        row = conn.execute("SELECT id FROM news WHERE title = ?", (item.title,)).fetchone()
        conn.close()
        return row["id"]

    def get_by_id(self, news_id: int) -> Optional[dict]:
        """根据 id 获取单条新闻"""
        conn = self._get_conn()
        row = conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def reset_for_rewrite(self, news_id: int):
        """重置某条新闻的改写和封面状态，以便重新处理"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE news SET rewritten_title = NULL, rewritten_content = NULL,
               cover_path = NULL, is_published = 0, published_at = NULL
               WHERE id = ?""",
            (news_id,),
        )
        conn.commit()
        conn.close()

    def save_batch(self, items: list[NewsItem]) -> int:
        """批量保存，返回新增条数"""
        count = 0
        for item in items:
            if self.save_news(item) is not None:
                count += 1
        return count

    def get_unpublished(self, limit: int = 5) -> list[dict]:
        """获取未发布的新闻，按热度排序"""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT * FROM news
               WHERE is_published = 0 AND rewritten_title IS NOT NULL
               ORDER BY hot_score DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_unrewritten(self, limit: int = 5) -> list[dict]:
        """获取未改写的新闻"""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT * FROM news
               WHERE rewritten_title IS NULL
               ORDER BY hot_score DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def update_rewritten(self, news_id: int, title: str, content: str):
        """更新改写内容"""
        conn = self._get_conn()
        conn.execute(
            """UPDATE news SET rewritten_title = ?, rewritten_content = ?
               WHERE id = ?""",
            (title, content, news_id),
        )
        conn.commit()
        conn.close()

    def update_cover(self, news_id: int, cover_path: str):
        """更新封面图路径"""
        conn = self._get_conn()
        conn.execute(
            "UPDATE news SET cover_path = ? WHERE id = ?",
            (cover_path, news_id),
        )
        conn.commit()
        conn.close()

    def mark_published(self, news_id: int):
        """标记为已发布"""
        from datetime import datetime
        conn = self._get_conn()
        conn.execute(
            "UPDATE news SET is_published = 1, published_at = ? WHERE id = ?",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), news_id),
        )
        conn.commit()
        conn.close()
