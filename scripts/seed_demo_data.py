"""清理残余测试数据 + 补充G205演示数据"""
import sqlite3
from datetime import datetime

DB_PATH = "./data/audit.db"
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

# 先清理不属于G205项目的零散数据
cur.execute("SELECT id, name FROM projects")
projects = cur.fetchall()
print("现有项目:")
for p in projects:
    print(f"  {p['id']} | {p['name']}")

# 找出G205项目
proj_id = None
for p in projects:
    if '205' in (p['name'] or '') or 'G205' in (p['name'] or ''):
        proj_id = p['id']
        break

if not proj_id:
    # 第一个项目就是
    proj_id = projects[0]['id'] if projects else None

print(f"\n目标项目: {proj_id}")

# 清空不属于该项目的evidences和work_papers
cur.execute("DELETE FROM evidences WHERE project_id != ?", (proj_id,))
cur.execute("DELETE FROM work_papers WHERE project_id != ?", (proj_id,))
cur.execute("DELETE FROM work_paper_evidence_links WHERE work_paper_id NOT IN (SELECT id FROM work_papers)")
cur.execute("DELETE FROM reports WHERE project_id != ?", (proj_id,))
conn.commit()
print("已清理非目标项目的关联数据")

# 统计现有数据
cur.execute("SELECT COUNT(*) as c FROM evidences WHERE project_id=?", (proj_id,))
ev_count = cur.fetchone()["c"]
cur.execute("SELECT COUNT(*) as c FROM work_papers WHERE project_id=?", (proj_id,))
wp_count = cur.fetchone()["c"]
cur.execute("SELECT COUNT(*) as c FROM reports WHERE project_id=?", (proj_id,))
rp_count = cur.fetchone()["c"]
print(f"现有数据: evidences={ev_count}, work_papers={wp_count}, reports={rp_count}")

now = datetime.utcnow().isoformat()

# 补充取证单
evidences = [
    ("ev-g205-001",
     "K5+200~K8+500段路基填筑分层厚度超标，压实度检测数据涉嫌造假",
     "《公路路基施工技术规范》JTG/T 3610-2019；《建设工程质量管理条例》",
     7200000.0, "pending"),
    ("ev-g205-002",
     "第三标段沥青砼采购三家投标人投标保证金同户转出、技术标雷同、报价规律性差异，涉嫌围标串标",
     "《招标投标法》第三十二条、第五十三条；《招标投标法实施条例》第四十条",
     32500000.0, "pending"),
    ("ev-g205-003",
     "12项设计变更共增加投资1863万元，其中8项无三方签字、4项先施工后审批",
     "《公路工程设计变更管理办法》；《建设工程价款结算暂行办法》",
     18630000.0, "confirmed"),
    ("ev-g205-004",
     "34户征地拆迁补偿款滞发约860万元，最长滞发14个月",
     "《某省征地补偿安置办法》；《土地管理法》",
     8600000.0, "confirmed"),
    ("ev-g205-005",
     "监理单位现场人员到位率仅61%，关键岗位专业监理工程师长期空缺",
     "《建设工程监理规范》GB/T 50319-2013；监理合同",
     0.0, "closed"),
]
added = 0
for eid, issue, reg, amount, status in evidences:
    try:
        cur.execute(
            "INSERT INTO evidences(id,project_id,issue,regulation_basis,amount,status,created_by,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (eid, proj_id, issue, reg, amount, status, "1", now, now)
        )
        added += 1
    except sqlite3.IntegrityError:
        pass
conn.commit()
print(f"[补充] 取证单: +{added}")

# 补充工作底稿
wps = [
    ("wp-g205-001", "路基工程质量问题审计工作底稿",
     "核查K5+200~K8+500段路基填筑施工质量是否符合设计和规范要求",
     "1.查阅施工日志、压实度检测报告；2.现场测量分层厚度；3.比对检测报告日期与施工日志",
     "分层厚度超标30-100%；部分检测报告日期早于施工日期，数据真实性存疑",
     "该段路基施工质量存在重大隐患，压实度数据不真实", "completed"),
    ("wp-g205-002", "第三标段沥青砼采购招投标合规性审计工作底稿",
     "核查第三标段沥青混凝土采购招投标程序的合规性",
     "1.比对投标文件相似度；2.核查投标保证金来源账户；3.分析报价规律；4.市场价格比对",
     "三投标人保证金同源、技术标雷同、报价呈规律性差异；中标价高于市场均价8.5%",
     "第三标段招标涉嫌围标串标，应移送主管部门查处", "completed"),
    ("wp-g205-003", "征地拆迁补偿资金审计工作底稿",
     "核查征地拆迁补偿资金拨付的及时性和合规性",
     "1.核对补偿协议签订情况；2.比对资金拨付流水；3.入户走访核实补偿到位情况",
     "34户补偿款滞发，滞发时间3-14个月，涉及金额860万元",
     "征地补偿资金拨付不及时，侵害群众利益，应限期整改", "reviewed"),
]
added = 0
for wid, title, obj, proc, findings, conclusion, status in wps:
    try:
        content = f"目标：{obj}\n\n审计程序：{proc}\n\n审计发现：{findings}\n\n审计结论：{conclusion}"
        cur.execute(
            "INSERT INTO work_papers(id,project_id,title,objective,procedures,findings,conclusion,status,prepared_by,content,byte_size,version,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (wid, proj_id, title, obj, proc, findings, conclusion, status, "1",
             content, len(content.encode('utf-8')), 1, now, now)
        )
        added += 1
    except sqlite3.IntegrityError:
        pass
conn.commit()
print(f"[补充] 工作底稿: +{added}")

# 补充报告
summary = "G205国道改建工程跟踪审计中期发现问题5项，涉及违规金额约4110万元"
content = ("G205国道某某段改建工程跟踪审计中期报告\n\n"
           "一、项目概况\n"
           "本项目为G205国道某某市境内段改建工程，路线全长约32公里，双向四车道一级公路标准，"
           "批复概算约18.6亿元。\n\n"
           "二、审计发现\n"
           "1.（高风险）K5+200~K8+500段路基填筑分层厚度超标，压实度检测数据涉嫌造假，涉及金额720万元\n"
           "2.（高风险）第三标段沥青砼采购涉嫌围标串标，中标价高于市场价8.5%，涉及合同金额3250万元\n"
           "3.（中风险）设计变更程序不规范，12项变更增加投资1863万元未经充分审批\n"
           "4.（中风险）征地拆迁补偿款滞发34户共860万元\n"
           "5.（低风险）监理人员到位率不足，影响工程质量管控\n\n"
           "三、审计建议\n"
           "1. 对涉嫌围标串标问题移送行政主管部门查处\n"
           "2. 要求施工单位对质量不合格路段返工处理\n"
           "3. 完善设计变更管理制度，严格审批程序\n"
           "4. 限期拨付滞发的征地补偿款\n"
           "5. 督促监理单位按合同配齐监理人员")
try:
    cur.execute(
        "INSERT INTO reports(id,project_id,title,summary,risk_level,format,content,byte_size,issues_count,high_severity_count,medium_severity_count,total_amount,status,version,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("rp-g205-interim", proj_id, "G205国道改建工程阶段性审计报告（中期）",
         summary, "high", "markdown", content, len(content.encode('utf-8')),
         5, 2, 2, 41100000.0, "published", 1, now, now)
    )
    conn.commit()
    print("[补充] 审计报告: 1份")
except sqlite3.IntegrityError:
    print("[跳过] 报告已存在")

# 最终统计
print("\n=== 最终数据统计 ===")
for tbl in ["projects", "evidences", "work_papers", "reports", "knowledge_items", "users"]:
    cur.execute(f"SELECT COUNT(*) as c FROM {tbl}")
    print(f"  {tbl}: {cur.fetchone()['c']}")

# 清理用户表中多余的测试用户（只保留admin和一个审计员）
cur.execute("SELECT id, username, role FROM users")
users = cur.fetchall()
print("\n用户列表:")
for u in users:
    print(f"  {u['id']} | {u['username']} | {u['role']}")

conn.close()
print("\n=== 完成 ===")
