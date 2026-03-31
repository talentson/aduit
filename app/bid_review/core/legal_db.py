import os
import json
import sqlite3
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from enum import Enum


class RegulationCategory(str, Enum):
    BIDDING_LAW = "招标投标法"
    GOVERNMENT_PROCUREMENT = "政府采购法"
    CONTRACT_LAW = "合同法"
    ADMINISTRATIVE_PENALTY = "行政处罚法"
    BIDDING_REGULATIONS = "招投标实施条例"
    PROCUREMENT_REGULATIONS = "政府采购法实施条例"
    BIDDING_RULES = "招标投标规则"
    GOVERNMENT_RULES = "政府采购规章"


@dataclass
class Regulation:
    id: str
    title: str
    category: RegulationCategory
    article_number: str
    content: str
    keywords: List[str]
    effective_date: Optional[str] = None
    is_valid: bool = True
    related_regulations: List[str] = None
    metadata: Dict[str, Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'title': self.title,
            'category': self.category.value,
            'article_number': self.article_number,
            'content': self.content,
            'keywords': self.keywords,
            'effective_date': self.effective_date,
            'is_valid': self.is_valid,
            'related_regulations': self.related_regulations or [],
            'metadata': self.metadata or {}
        }


@dataclass
class SearchResult:
    regulation: Regulation
    relevance_score: float
    matched_keywords: List[str]
    context_snippet: str


class LegalRegulationDB:
    DEFAULT_DB_PATH = "./data/legal_regulations.db"

    def __init__(self, db_path: str = None):
        self.db_path = db_path or self.DEFAULT_DB_PATH
        self._ensure_db_dir()
        self.conn = None
        self._init_connection()
        self._init_schema()

    def _ensure_db_dir(self):
        db_dir = os.path.dirname(self.db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

    def _init_connection(self):
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row

    def _init_schema(self):
        cursor = self.conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS regulations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                article_number TEXT,
                content TEXT NOT NULL,
                keywords TEXT,
                effective_date TEXT,
                is_valid INTEGER DEFAULT 1,
                related_regulations TEXT,
                metadata TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS regulation_history (
                id TEXT PRIMARY KEY,
                regulation_id TEXT,
                content TEXT NOT NULL,
                effective_date TEXT,
                expire_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (regulation_id) REFERENCES regulations(id)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS search_index (
                keyword TEXT PRIMARY KEY,
                regulation_ids TEXT,
                frequency INTEGER DEFAULT 0
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_category ON regulations(category)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_is_valid ON regulations(is_valid)
        ''')

        cursor.execute('''
            CREATE VIRTUAL TABLE IF NOT EXISTS regulations_fts
            USING fts5(title, content, keywords, content=regulations, content_rowid=rowid)
        ''')

        self.conn.commit()

    def add_regulation(self, regulation: Regulation) -> bool:
        try:
            cursor = self.conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO regulations
                (id, title, category, article_number, content, keywords,
                 effective_date, is_valid, related_regulations, metadata, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                regulation.id,
                regulation.title,
                regulation.category.value,
                regulation.article_number,
                regulation.content,
                json.dumps(regulation.keywords, ensure_ascii=False),
                regulation.effective_date,
                1 if regulation.is_valid else 0,
                json.dumps(regulation.related_regulations or [], ensure_ascii=False),
                json.dumps(regulation.metadata or {}, ensure_ascii=False)
            ))

            cursor.execute('''
                INSERT OR REPLACE INTO search_index (keyword, regulation_ids, frequency)
                SELECT keyword, ?, frequency + 1
                FROM (SELECT ? as keyword, ? as regulation_ids, 0 as frequency
                      UNION ALL
                      SELECT keyword, ? as regulation_ids, 1 as frequency
                      FROM search_index WHERE keyword IN (?, ?, ?))
            ''', (
                regulation.id, regulation.id, regulation.id,
                json.dumps(regulation.keywords, ensure_ascii=False)
            ))

            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            return False

    def add_regulation_batch(self, regulations: List[Regulation]) -> Tuple[int, int]:
        success_count = 0
        fail_count = 0

        for reg in regulations:
            if self.add_regulation(reg):
                success_count += 1
            else:
                fail_count += 1

        return success_count, fail_count

    def get_regulation(self, regulation_id: str) -> Optional[Regulation]:
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM regulations WHERE id = ?', (regulation_id,))

        row = cursor.fetchone()
        if not row:
            return None

        return self._row_to_regulation(row)

    def search(
        self,
        query: str,
        category: RegulationCategory = None,
        is_valid: bool = True,
        limit: int = 20
    ) -> List[SearchResult]:
        results = []
        query_keywords = self._extract_keywords(query)

        cursor = self.conn.cursor()

        sql = '''
            SELECT * FROM regulations
            WHERE is_valid = ?
        '''
        params = [1 if is_valid else 0]

        if category:
            sql += ' AND category = ?'
            params.append(category.value)

        if query_keywords:
            fts_query = ' OR '.join(['content LIKE ?' for _ in query_keywords])
            sql += f' AND ({fts_query})'
            params.extend([f'%{kw}%' for kw in query_keywords])

        sql += ' ORDER BY updated_at DESC LIMIT ?'
        params.append(limit)

        cursor.execute(sql, params)
        rows = cursor.fetchall()

        for row in rows:
            regulation = self._row_to_regulation(row)
            matched_kw, context = self._find_matched_context(regulation, query_keywords)

            relevance = len(matched_kw) / max(len(query_keywords), 1) * 0.7 + \
                       (1.0 if query in regulation.title else 0) * 0.3

            results.append(SearchResult(
                regulation=regulation,
                relevance_score=relevance,
                matched_keywords=matched_kw,
                context_snippet=context
            ))

        results.sort(key=lambda x: x.relevance_score, reverse=True)
        return results

    def search_by_keywords(
        self,
        keywords: List[str],
        category: RegulationCategory = None,
        is_valid: bool = True
    ) -> List[SearchResult]:
        results = []

        cursor = self.conn.cursor()

        for kw in keywords:
            sql = '''
                SELECT * FROM regulations
                WHERE is_valid = ? AND (content LIKE ? OR title LIKE ? OR keywords LIKE ?)
            '''
            params = [1 if is_valid else 0, f'%{kw}%', f'%{kw}%', f'%{kw}%']

            if category:
                sql += ' AND category = ?'
                params.append(category.value)

            cursor.execute(sql, params)
            rows = cursor.fetchall()

            for row in rows:
                regulation = self._row_to_regulation(row)
                matched_kw = [kw] if kw in regulation.content or kw in regulation.title else []

                existing = next((r for r in results if r.regulation.id == regulation.id), None)
                if existing:
                    existing.matched_keywords.extend(matched_kw)
                    existing.relevance_score = len(set(existing.matched_keywords)) / max(len(keywords), 1)
                else:
                    results.append(SearchResult(
                        regulation=regulation,
                        relevance_score=len(matched_kw) / max(len(keywords), 1),
                        matched_keywords=matched_kw,
                        context_snippet=self._get_snippet(regulation.content, kw)
                    ))

        results.sort(key=lambda x: x.relevance_score, reverse=True)
        return results

    def get_related_regulations(self, regulation_id: str) -> List[Regulation]:
        regulation = self.get_regulation(regulation_id)
        if not regulation or not regulation.related_regulations:
            return []

        related = []
        for rel_id in regulation.related_regulations:
            rel_reg = self.get_regulation(rel_id)
            if rel_reg:
                related.append(rel_reg)

        return related

    def get_by_category(
        self,
        category: RegulationCategory,
        is_valid: bool = True
    ) -> List[Regulation]:
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT * FROM regulations
            WHERE category = ? AND is_valid = ?
            ORDER BY article_number
        ''', (category.value, 1 if is_valid else 0))

        rows = cursor.fetchall()
        return [self._row_to_regulation(row) for row in rows]

    def update_regulation(self, regulation: Regulation) -> bool:
        try:
            cursor = self.conn.cursor()
            cursor.execute('''
                UPDATE regulations
                SET title = ?, category = ?, article_number = ?, content = ?,
                    keywords = ?, effective_date = ?, is_valid = ?,
                    related_regulations = ?, metadata = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (
                regulation.title,
                regulation.category.value,
                regulation.article_number,
                regulation.content,
                json.dumps(regulation.keywords, ensure_ascii=False),
                regulation.effective_date,
                1 if regulation.is_valid else 0,
                json.dumps(regulation.related_regulations or [], ensure_ascii=False),
                json.dumps(regulation.metadata or {}, ensure_ascii=False),
                regulation.id
            ))

            self.conn.commit()
            return cursor.rowcount > 0
        except Exception:
            self.conn.rollback()
            return False

    def invalidate_regulation(self, regulation_id: str) -> bool:
        try:
            cursor = self.conn.cursor()
            cursor.execute('''
                UPDATE regulations
                SET is_valid = 0, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (regulation_id,))

            self.conn.commit()
            return cursor.rowcount > 0
        except Exception:
            self.conn.rollback()
            return False

    def _extract_keywords(self, text: str) -> List[str]:
        keywords = []
        current_word = ""

        for char in text:
            if '\u4e00' <= char <= '\u9fff':
                if current_word:
                    if len(current_word) >= 2:
                        keywords.append(current_word)
                    current_word = ""
                keywords.append(char)
            elif char.isalnum():
                current_word += char
            else:
                if current_word and len(current_word) >= 2:
                    keywords.append(current_word)
                current_word = ""

        if current_word and len(current_word) >= 2:
            keywords.append(current_word)

        return list(set(keywords))

    def _find_matched_context(
        self,
        regulation: Regulation,
        keywords: List[str]
    ) -> Tuple[List[str], str]:
        matched = []
        context = ""

        for kw in keywords:
            if kw in regulation.content:
                matched.append(kw)
                if not context:
                    context = self._get_snippet(regulation.content, kw)

        return matched, context

    def _get_snippet(self, content: str, keyword: str, context_len: int = 100) -> str:
        idx = content.find(keyword)
        if idx == -1:
            return content[:context_len] + "..." if len(content) > context_len else content

        start = max(0, idx - context_len // 2)
        end = min(len(content), idx + len(keyword) + context_len // 2)

        snippet = content[start:end]
        if start > 0:
            snippet = "..." + snippet
        if end < len(content):
            snippet = snippet + "..."

        return snippet

    def _row_to_regulation(self, row: sqlite3.Row) -> Regulation:
        keywords = json.loads(row['keywords']) if row['keywords'] else []
        related = json.loads(row['related_regulations']) if row['related_regulations'] else []
        metadata = json.loads(row['metadata']) if row['metadata'] else {}

        return Regulation(
            id=row['id'],
            title=row['title'],
            category=RegulationCategory(row['category']),
            article_number=row['article_number'] or "",
            content=row['content'],
            keywords=keywords,
            effective_date=row['effective_date'],
            is_valid=bool(row['is_valid']),
            related_regulations=related,
            metadata=metadata
        )

    def export_to_json(self, file_path: str, category: RegulationCategory = None):
        cursor = self.conn.cursor()

        if category:
            cursor.execute('SELECT * FROM regulations WHERE category = ?', (category.value,))
        else:
            cursor.execute('SELECT * FROM regulations')

        rows = cursor.fetchall()
        regulations = [self._row_to_regulation(row).to_dict() for row in rows]

        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump({
                'export_time': datetime.now().isoformat(),
                'count': len(regulations),
                'regulations': regulations
            }, f, ensure_ascii=False, indent=2)

    def import_from_json(self, file_path: str) -> Tuple[int, int]:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        regulations = []
        for reg_data in data.get('regulations', []):
            try:
                regulation = Regulation(
                    id=reg_data['id'],
                    title=reg_data['title'],
                    category=RegulationCategory(reg_data['category']),
                    article_number=reg_data.get('article_number', ''),
                    content=reg_data['content'],
                    keywords=reg_data.get('keywords', []),
                    effective_date=reg_data.get('effective_date'),
                    is_valid=reg_data.get('is_valid', True),
                    related_regulations=reg_data.get('related_regulations', []),
                    metadata=reg_data.get('metadata', {})
                )
                regulations.append(regulation)
            except Exception:
                continue

        return self.add_regulation_batch(regulations)

    def get_statistics(self) -> Dict[str, Any]:
        cursor = self.conn.cursor()

        cursor.execute('SELECT COUNT(*) as total FROM regulations WHERE is_valid = 1')
        total = cursor.fetchone()['total']

        cursor.execute('SELECT category, COUNT(*) as count FROM regulations WHERE is_valid = 1 GROUP BY category')
        category_stats = {row['category']: row['count'] for row in cursor.fetchall()}

        cursor.execute('SELECT COUNT(*) as count FROM regulations WHERE is_valid = 0')
        invalidated = cursor.fetchone()['count']

        return {
            'total_regulations': total,
            'active_regulations': total,
            'invalidated_regulations': invalidated,
            'by_category': category_stats,
            'db_path': self.db_path
        }

    def close(self):
        if self.conn:
            self.conn.close()


class RegulationAssociation:
    def __init__(self, db: LegalRegulationDB):
        self.db = db

    def find_related(
        self,
        regulation_id: str,
        max_depth: int = 2
    ) -> Dict[str, Any]:
        visited = set()
        result = {
            'regulation_id': regulation_id,
            'direct_related': [],
            'indirect_related': [],
            'association_chain': []
        }

        direct = self.db.get_related_regulations(regulation_id)
        result['direct_related'] = [r.id for r in direct]

        for rel_reg in direct:
            visited.add(rel_reg.id)

        if max_depth >= 2:
            for rel_reg in direct:
                second_level = self.db.get_related_regulations(rel_reg.id)
                for sl_reg in second_level:
                    if sl_reg.id not in visited:
                        result['indirect_related'].append(sl_reg.id)
                        visited.add(sl_reg.id)

        return result

    def suggest_related(self, regulation_id: str) -> List[Regulation]:
        regulation = self.db.get_regulation(regulation_id)
        if not regulation:
            return []

        suggestions = []

        for kw in regulation.keywords[:5]:
            results = self.db.search_by_keywords([kw])
            for res in results:
                if res.regulation.id != regulation_id:
                    suggestions.append(res.regulation)

        suggestions = list({r.id: r for r in suggestions}.values())
        suggestions.sort(key=lambda x: x.title)
        return suggestions[:10]

    def link_regulations(self, reg_id1: str, reg_id2: str) -> bool:
        reg1 = self.db.get_regulation(reg_id1)
        reg2 = self.db.get_regulation(reg_id2)

        if not reg1 or not reg2:
            return False

        if reg1.related_regulations is None:
            reg1.related_regulations = []
        if reg2.related_regulations is None:
            reg2.related_regulations = []

        if reg_id2 not in reg1.related_regulations:
            reg1.related_regulations.append(reg_id2)
            self.db.update_regulation(reg1)

        if reg_id1 not in reg2.related_regulations:
            reg2.related_regulations.append(reg_id1)
            self.db.update_regulation(reg2)

        return True

    def unlink_regulations(self, reg_id1: str, reg_id2: str) -> bool:
        reg1 = self.db.get_regulation(reg_id1)
        reg2 = self.db.get_regulation(reg_id2)

        if not reg1 or not reg2:
            return False

        if reg1.related_regulations and reg_id2 in reg1.related_regulations:
            reg1.related_regulations.remove(reg_id2)
            self.db.update_regulation(reg1)

        if reg2.related_regulations and reg_id1 in reg2.related_regulations:
            reg2.related_regulations.remove(reg_id1)
            self.db.update_regulation(reg2)

        return True