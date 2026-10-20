import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')

conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()

total = cur.execute("SELECT COUNT(*) FROM regulations").fetchone()[0]
short_total = cur.execute(
    "SELECT COUNT(*) FROM regulations WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''"
).fetchone()[0]
empty = cur.execute(
    "SELECT COUNT(*) FROM regulations WHERE content IS NULL OR content = ''"
).fetchone()[0]

print(f"总法规: {total} | 短内容(<100字): {short_total} | 空内容: {empty}")
print()

print("=== 短内容按 category 分布 (Top 20) ===")
rows = cur.execute("""
    SELECT category, COUNT(*) as cnt, ROUND(AVG(LENGTH(content)), 0) as avg_len
    FROM regulations
    WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''
    GROUP BY category ORDER BY cnt DESC LIMIT 20
""").fetchall()
for cat, cnt, avg_len in rows:
    print(f"  {cat:30s} {cnt:>6} 条  平均长度: {avg_len:.0f}字")

print()
print("=== 短内容模式分析 (前40条) ===")
samples = cur.execute("""
    SELECT id, title, content, LENGTH(content) as len, category
    FROM regulations
    WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''
    LIMIT 40
""").fetchall()
for s in samples:
    cn = s[2].replace('\n', ' ').replace('\r', '')[:70]
    print(f"  [{s[4][:15]:15s}] {s[1][:30]:30s} | {cn}")

print()
print("=== 同title下长短混合情况 (Top 15) ===")
agg = cur.execute("""
    SELECT title, COUNT(*) as cnt,
           SUM(CASE WHEN LENGTH(content) >= 100 THEN 1 ELSE 0 END) as long_cnt,
           SUM(CASE WHEN LENGTH(content) < 100 THEN 1 ELSE 0 END) as short_cnt
    FROM regulations
    WHERE title IS NOT NULL AND title != ''
    GROUP BY title
    HAVING long_cnt > 0 AND short_cnt > 0
    ORDER BY cnt DESC LIMIT 15
""").fetchall()
for title, cnt, long_cnt, short_cnt in agg:
    print(f"  {title[:55]:55s} 总{cnt:>4}条  长{long_cnt}/短{short_cnt}")

# 哪些类别短内容占比最高
print()
print("=== 各类别短内容占比 ===")
cat_stats = cur.execute("""
    SELECT category,
           COUNT(*) as total,
           SUM(CASE WHEN LENGTH(content) < 100 AND content IS NOT NULL AND content != '' THEN 1 ELSE 0 END) as short_cnt
    FROM regulations
    WHERE category IS NOT NULL AND category != ''
    GROUP BY category
    ORDER BY short_cnt DESC LIMIT 20
""").fetchall()
for cat, t, s in cat_stats:
    pct = s / t * 100 if t > 0 else 0
    flag = " *** 严重" if pct > 50 else ""
    print(f"  {cat:30s} 总{t:>6} | 短{s:>6} ({pct:5.1f}%){flag}")

# 检查资源收集目录可能匹配但未被匹配的法规
print()
print("=== 短内容中可能通过资源目录补充的（title含明显法规名）===")
potential = cur.execute("""
    SELECT id, title, LENGTH(content) as len, category
    FROM regulations
    WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''
      AND (title LIKE '%法' OR title LIKE '%条例%' OR title LIKE '%规定%'
           OR title LIKE '%办法%' OR title LIKE '%细则%')
    LIMIT 20
""").fetchall()
for _rid, title, clen, cat in potential:
    print(f"  [{cat[:15]:15s}] {title[:50]:50s} len={clen}")

conn.close()
