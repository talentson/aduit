import hashlib
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class KnowledgeStore:
    def __init__(self, db_path: Path):
        self._db_path = db_path
        self._local = threading.local()
        self._quality_hook = None
        self._suspend_quality_hooks = False
        logger.info(f"KnowledgeStore 初始化: {self._db_path}")

    @property
    def _conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return self._local.conn

    def close(self) -> None:
        if hasattr(self._local, "conn") and self._local.conn is not None:
            try:
                self._local.conn.close()
            except Exception:
                pass
            self._local.conn = None

    def initialize(self) -> None:
        conn = self._conn
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_entries (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT DEFAULT '',
                tags TEXT DEFAULT '[]',
                keywords TEXT DEFAULT '[]',
                metadata TEXT DEFAULT '{}',
                version INTEGER DEFAULT 1,
                content_hash TEXT NOT NULL,
                char_count INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                created_by TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS knowledge_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                change_summary TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                created_by TEXT DEFAULT '',
                FOREIGN KEY (entry_id) REFERENCES knowledge_entries(id)
            );

            CREATE TABLE IF NOT EXISTS knowledge_relations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                strength REAL DEFAULT 1.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (source_id) REFERENCES knowledge_entries(id),
                FOREIGN KEY (target_id) REFERENCES knowledge_entries(id)
            );

            CREATE TABLE IF NOT EXISTS knowledge_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id TEXT,
                action TEXT NOT NULL,
                details TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                operator TEXT DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_entries_category
                ON knowledge_entries(category);
            CREATE INDEX IF NOT EXISTS idx_entries_title
                ON knowledge_entries(title);
            CREATE INDEX IF NOT EXISTS idx_entries_active
                ON knowledge_entries(is_active);
            CREATE INDEX IF NOT EXISTS idx_entries_hash
                ON knowledge_entries(content_hash);
            CREATE INDEX IF NOT EXISTS idx_versions_entry
                ON knowledge_versions(entry_id, version);
            CREATE INDEX IF NOT EXISTS idx_relations_source
                ON knowledge_relations(source_id);
            CREATE INDEX IF NOT EXISTS idx_relations_target
                ON knowledge_relations(target_id);
            CREATE INDEX IF NOT EXISTS idx_audit_action
                ON knowledge_audit_log(action);
            CREATE INDEX IF NOT EXISTS idx_audit_entry
                ON knowledge_audit_log(entry_id);
        """)
        conn.commit()
        logger.info("KnowledgeStore 数据库表初始化完成")

    def _now(self) -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _compute_hash(self, content: str) -> str:
        return hashlib.md5(content.encode("utf-8")).hexdigest()[:12]

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        if row is None:
            return None
        d = dict(row)
        for field in ("tags", "keywords", "metadata"):
            if field in d and isinstance(d[field], str):
                try:
                    d[field] = json.loads(d[field])
                except (json.JSONDecodeError, TypeError):
                    pass
        return d

    def add_entry(self, data: Dict[str, Any]) -> Optional[str]:
        entry_id = data.get("id") or hashlib.md5(
            data.get("content", "").encode()
        ).hexdigest()[:12]
        title = data.get("title", "")
        content = data.get("content", "")
        category = data.get("category", "通用")
        content_hash = self._compute_hash(content)

        existing = self._conn.execute(
            "SELECT id FROM knowledge_entries WHERE content_hash = ? AND is_active = 1",
            (content_hash,),
        ).fetchone()
        if existing:
            logger.info(f"去重：条目已存在 (hash={content_hash})，跳过: {entry_id}")
            return existing["id"]

        now = self._now()
        self._conn.execute(
            """INSERT INTO knowledge_entries
               (id, title, content, category, subcategory, tags, keywords,
                metadata, version, content_hash, char_count, is_active,
                created_at, updated_at, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)""",
            (
                entry_id,
                title,
                content[:50000],
                category,
                data.get("subcategory", ""),
                json.dumps(data.get("tags", []), ensure_ascii=False),
                json.dumps(data.get("keywords", []), ensure_ascii=False),
                json.dumps(data.get("metadata", {}), ensure_ascii=False),
                data.get("version", 1),
                content_hash,
                len(content),
                now,
                now,
                data.get("created_by", ""),
            ),
        )
        self._conn.commit()
        self.log_action(entry_id, "CREATE", {"title": title}, data.get("created_by", ""))
        logger.info(f"新增条目: id={entry_id}, title={title}")
        if self._quality_hook and not self._suspend_quality_hooks:
            self._quality_hook.after_add(entry_id, data)
        return entry_id

    def get_entry(self, entry_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM knowledge_entries WHERE id = ? AND is_active = 1",
            (entry_id,),
        ).fetchone()
        return self._row_to_dict(row)

    def update_entry(self, entry_id: str, data: Dict[str, Any]) -> bool:
        existing = self.get_entry(entry_id)
        if not existing:
            return False

        self._snapshot_version(entry_id, existing)

        now = self._now()
        fields = []
        values = []
        for key in ("title", "content", "category", "subcategory", "tags",
                     "keywords", "metadata"):
            if key in data:
                fields.append(f"{key} = ?")
                if key in ("tags", "keywords", "metadata"):
                    values.append(json.dumps(data[key], ensure_ascii=False))
                else:
                    values.append(data[key] if key != "content" else data[key][:50000])

        if "content" in data:
            content_hash = self._compute_hash(data["content"])
            fields.append("content_hash = ?")
            values.append(content_hash)
            fields.append("char_count = ?")
            values.append(len(data["content"]))

        fields.append("version = ?")
        values.append(existing.get("version", 1) + 1)
        fields.append("updated_at = ?")
        values.append(now)
        values.append(entry_id)

        sql = f"UPDATE knowledge_entries SET {', '.join(fields)} WHERE id = ?"
        self._conn.execute(sql, values)
        self._conn.commit()
        self.log_action(entry_id, "UPDATE", {"fields": list(data.keys())},
                        data.get("created_by", ""))
        logger.info(f"更新条目: id={entry_id}")
        if self._quality_hook and not self._suspend_quality_hooks:
            self._quality_hook.after_update(entry_id, data)
        return True

    def delete_entry(self, entry_id: str) -> bool:
        existing = self.get_entry(entry_id)
        if not existing:
            return False
        now = self._now()
        self._conn.execute(
            "UPDATE knowledge_entries SET is_active = 0, updated_at = ? WHERE id = ?",
            (now, entry_id),
        )
        self._conn.commit()
        self.log_action(entry_id, "DELETE", {}, "")
        logger.info(f"软删除条目: id={entry_id}")
        if self._quality_hook and not self._suspend_quality_hooks:
            self._quality_hook.after_delete(entry_id)
        return True

    def list_entries(
        self,
        category: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
        **filters,
    ) -> List[Dict[str, Any]]:
        where = ["is_active = 1"]
        params = []
        if category:
            where.append("category = ?")
            params.append(category)
        if filters.get("title"):
            where.append("title LIKE ?")
            params.append(f"%{filters['title']}%")

        sql = f"SELECT * FROM knowledge_entries WHERE {' AND '.join(where)} ORDER BY updated_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, skip])
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_entry_count(self, category: Optional[str] = None) -> int:
        if category:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM knowledge_entries WHERE category = ? AND is_active = 1",
                (category,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM knowledge_entries WHERE is_active = 1"
            ).fetchone()
        return row["cnt"] if row else 0

    def get_active_entries(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM knowledge_entries WHERE is_active = 1 ORDER BY category, title"
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_category_stats(self) -> Dict[str, Any]:
        rows = self._conn.execute(
            """SELECT category, COUNT(*) as cnt
               FROM knowledge_entries WHERE is_active = 1
               GROUP BY category"""
        ).fetchall()
        categories = {}
        for r in rows:
            categories[r["category"]] = r["cnt"]
        total = sum(categories.values())
        return {"total_documents": total, "categories": categories,
                "documents_by_category": categories}

    def _snapshot_version(self, entry_id: str, existing: Dict[str, Any]) -> None:
        now = self._now()
        self._conn.execute(
            """INSERT INTO knowledge_versions
               (entry_id, version, title, content, change_summary, created_at, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                entry_id,
                existing.get("version", 1),
                existing.get("title", ""),
                existing.get("content", ""),
                "auto-snapshot",
                now,
                "",
            ),
        )

    def get_versions(self, entry_id: str) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM knowledge_versions WHERE entry_id = ? ORDER BY version DESC",
            (entry_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def rollback_version(self, entry_id: str, target_version: int) -> bool:
        row = self._conn.execute(
            "SELECT * FROM knowledge_versions WHERE entry_id = ? AND version = ?",
            (entry_id, target_version),
        ).fetchone()
        if not row:
            return False
        return self.update_entry(entry_id, {
            "title": row["title"],
            "content": row["content"],
        })

    def add_relation(
        self, source_id: str, target_id: str,
        relation_type: str, strength: float = 1.0
    ) -> int:
        now = self._now()
        cursor = self._conn.execute(
            """INSERT INTO knowledge_relations
               (source_id, target_id, relation_type, strength, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (source_id, target_id, relation_type, strength, now),
        )
        self._conn.commit()
        return cursor.lastrowid

    def get_relations(
        self, entry_id: str, direction: str = "both"
    ) -> List[Dict[str, Any]]:
        results = []
        if direction in ("both", "outgoing"):
            rows = self._conn.execute(
                "SELECT * FROM knowledge_relations WHERE source_id = ?",
                (entry_id,),
            ).fetchall()
            results.extend(dict(r) for r in rows)
        if direction in ("both", "incoming"):
            rows = self._conn.execute(
                "SELECT * FROM knowledge_relations WHERE target_id = ?",
                (entry_id,),
            ).fetchall()
            results.extend(dict(r) for r in rows)
        return results

    def get_all_relations(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM knowledge_relations"
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_relation(self, relation_id: int) -> bool:
        self._conn.execute(
            "DELETE FROM knowledge_relations WHERE id = ?", (relation_id,)
        )
        self._conn.commit()
        return True

    def log_action(
        self, entry_id: Optional[str], action: str,
        details: Dict[str, Any], operator: str = ""
    ) -> None:
        now = self._now()
        self._conn.execute(
            """INSERT INTO knowledge_audit_log
               (entry_id, action, details, created_at, operator)
               VALUES (?, ?, ?, ?, ?)""",
            (entry_id or "", action,
             json.dumps(details, ensure_ascii=False), now, operator),
        )
        self._conn.commit()

    def bulk_insert(self, entries: List[Dict[str, Any]]) -> int:
        count = 0
        try:
            self._conn.execute("BEGIN TRANSACTION")
            for entry in entries:
                result = self.add_entry(entry)
                if result:
                    count += 1
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        return count

    def search_by_keyword(
        self, keyword: str, category: Optional[str] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        if not keyword:
            return self.list_entries(category=category, limit=limit)
        like = f"%{keyword}%"
        if category:
            rows = self._conn.execute(
                """SELECT * FROM knowledge_entries
                   WHERE is_active = 1 AND category = ?
                     AND (title LIKE ? OR content LIKE ? OR keywords LIKE ?)
                   LIMIT ?""",
                (category, like, like, like, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """SELECT * FROM knowledge_entries
                   WHERE is_active = 1
                     AND (title LIKE ? OR content LIKE ? OR keywords LIKE ?)
                   LIMIT ?""",
                (like, like, like, limit),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_db_stats(self) -> Dict[str, Any]:
        db_size = self._db_path.stat().st_size if self._db_path.exists() else 0
        wal_size = 0
        wal_path = Path(str(self._db_path) + "-wal")
        if wal_path.exists():
            wal_size = wal_path.stat().st_size
        entry_count = self.get_entry_count()
        return {
            "db_path": str(self._db_path),
            "db_size_bytes": db_size,
            "wal_size_bytes": wal_size,
            "active_entries": entry_count,
        }

    def vacuum(self) -> None:
        self._conn.execute("PRAGMA vacuum")
        logger.info("SQLite VACUUM 完成")
