# DEPRECATED: 已归档,使用方案:已被 services/knowledge/ 下的新检索替代
# 生成于: 2026-06-05T14:40:06.739658

import sqlite3, sys, time
sys.stdout.reconfigure(encoding='utf-8')

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")

conn = sqlite3.connect(r'E:\audit\audit_system.db')
cur = conn.cursor()

log("终极归并 - 残余三大类别")

# 三个残余类别
cats = ['发展环境审计', '安居工程审计', '资源环境审计']

total_deleted = 0

for cat in cats:
    shorts = cur.execute("""
        SELECT id, title, content FROM regulations
        WHERE category = ? AND LENGTH(content) < 100
        AND content IS NOT NULL AND content != ''
        ORDER BY title
    """, (cat,)).fetchall()

    if not shorts:
        log(f"  {cat}: 已无短内容 ✓")
        continue

    log(f"  {cat}: {len(shorts)} 条碎片待归并")

    # 找该category的最长文档作为parent
    parent = cur.execute("""
        SELECT id, title, content FROM regulations
        WHERE category = ? AND LENGTH(content) >= 100
        ORDER BY LENGTH(content) DESC LIMIT 1
    """, (cat,)).fetchone()

    if not parent:
        shorts = sorted(shorts, key=lambda x: len(x[2]) if x[2] else 0, reverse=True)
        parent = shorts[0]
        shorts = shorts[1:]

    pid, ptitle, pcontent = parent

    # 按title首字分组构建附录
    appendix = f"\n\n---\n## 📋 法规条目附录\n\n"

    groups = {}
    for s in shorts:
        key = s[1][:3] if s[1] and len(s[1]) >= 3 else '其他'
        if key not in groups:
            groups[key] = []
        groups[key].append(s)

    for key, entries in sorted(groups.items()):
        appendix += f"### {key}\n\n"
        for e in entries:
            cn = e[2].replace('\n', ' ').replace('\r', '')[:100] if e[2] else ''
            appendix += f"- **{e[1]}**: {cn}\n"
        appendix += "\n"

    if len(appendix) < 200000:  # 安全上限
        cur.execute("UPDATE regulations SET content = ? WHERE id = ?", (pcontent + appendix, pid))
    else:
        log(f"    ⚠ 附录过长({len(appendix)}chars)，截断")
        cur.execute("UPDATE regulations SET content = ? WHERE id = ?", (pcontent + appendix[:200000], pid))

    del_ids = [s[0] for s in shorts]
    for bid in range(0, len(del_ids), 500):
        batch = del_ids[bid:bid+500]
        placeholders = ','.join('?' * len(batch))
        cur.execute(f"DELETE FROM regulations WHERE id IN ({placeholders})", batch)
    total_deleted += len(del_ids)
    log(f"    ✓ 归并{len(shorts)}条到父文档, 删除碎片")

conn.commit()

# 检查还有没有遗漏
remaining = cur.execute("""
    SELECT category, COUNT(*) as cnt FROM regulations
    WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''
    GROUP BY category ORDER BY cnt DESC
""").fetchall()

log("\n最终短内容分布:")
for cat, cnt in remaining:
    total = cur.execute("SELECT COUNT(*) FROM regulations WHERE category = ?", (cat,)).fetchone()[0]
    log(f"  {cat:30s} {cnt:>5}/{total:<5} ({cnt/total*100:.1f}%)")

final_short = sum(r[1] for r in remaining)
log(f"\n短内容总计: {final_short}")
log(f"本次删除: {total_deleted}")

if final_short == 0:
    log("\n🎉 彻底解决！零短内容法规！")

conn.close()