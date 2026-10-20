import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
DB_PATH = r"E:\audit\audit_system.db"
REPORT_DIR = Path(r"E:\audit\data\quality_reports")

def run_inspection():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    alerts = []
    metrics = {}

    # 1. 检查cases表
    cases_total = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    cases_short = cur.execute("SELECT COUNT(*) FROM cases WHERE LENGTH(problem_desc) < 30").fetchone()[0]
    cases_nocat = cur.execute("SELECT COUNT(*) FROM cases WHERE category IS NULL OR category = ''").fetchone()[0]
    cases_dup = cur.execute("""
        SELECT COUNT(*) FROM (
            SELECT problem_desc FROM cases WHERE problem_desc IS NOT NULL AND problem_desc != ''
            GROUP BY problem_desc HAVING COUNT(*) > 1
        )
    """).fetchone()[0]

    metrics["cases"] = {"total": cases_total, "short_content": cases_short, "no_category": cases_nocat, "duplicate_groups": cases_dup}
    if cases_short > cases_total * 0.05:
        alerts.append(f"案例库短内容占比过高: {cases_short}/{cases_total}")
    if cases_nocat > 0:
        alerts.append(f"案例库仍有 {cases_nocat} 条缺category标签")
    if cases_dup > 0:
        alerts.append(f"案例库发现 {cases_dup} 组重复内容")

    # 2. 检查regulations表
    regs_total = cur.execute("SELECT COUNT(*) FROM regulations").fetchone()[0]
    regs_short = cur.execute("SELECT COUNT(*) FROM regulations WHERE LENGTH(content) < 100 AND content IS NOT NULL AND content != ''").fetchone()[0]
    regs_empty = cur.execute("SELECT COUNT(*) FROM regulations WHERE content IS NULL OR content = ''").fetchone()[0]

    metrics["regulations"] = {"total": regs_total, "short_content": regs_short, "empty_content": regs_empty}
    if regs_short > 0:
        alerts.append(f"法规库仍有 {regs_short} 条内容<100字")
    if regs_empty > 0:
        alerts.append(f"法规库有 {regs_empty} 条空内容")

    # 3. 检查knowledge_items
    ki_total = cur.execute("SELECT COUNT(*) FROM knowledge_items").fetchone()[0]
    ki_short = cur.execute("SELECT COUNT(*) FROM knowledge_items WHERE LENGTH(content) < 20").fetchone()[0]
    metrics["knowledge_items"] = {"total": ki_total, "short_content": ki_short}

    # 4. 检查向量索引
    meta_file = Path(r"E:\audit\data\vector_index\metadata.json")
    vector_ok = False
    if meta_file.exists():
        with open(meta_file, encoding="utf-8") as f:
            meta = json.load(f)
        metrics["vector_index"] = meta
        if meta.get("needs_rebuild"):
            alerts.append("向量索引标记为需要重建!")
        else:
            vector_ok = True
    else:
        alerts.append("向量索引metadata文件不存在!")

    # 计算健康分数
    health_score = 100
    if cases_short > 0:
        health_score -= min(10, cases_short)
    if cases_nocat > 0:
        health_score -= min(10, cases_nocat)
    if cases_dup > 0:
        health_score -= cases_dup * 5
    if regs_short > 0:
        health_score -= min(15, regs_short // 100)
    if regs_empty > 0:
        health_score -= regs_empty * 5
    if not vector_ok:
        health_score -= 20

    health_score = max(0, health_score)

    report = {
        "timestamp": datetime.now().isoformat(),
        "health_score": health_score,
        "alerts": alerts,
        "metrics": metrics,
        "status": "healthy" if health_score >= 80 else "warning" if health_score >= 60 else "critical"
    }

    report_path = REPORT_DIR / f"quality_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    conn.close()

    print(f"巡检完成 | 健康分: {health_score}/100 | 状态: {report['status']} | 警告: {len(alerts)}条")
    for a in alerts:
        print(f"  ⚠ {a}")
    print(f"报告: {report_path}")

if __name__ == "__main__":
    run_inspection()
