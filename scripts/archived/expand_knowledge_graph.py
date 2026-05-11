#!/usr/bin/env python3
"""
扩充知识图谱 - 增加违规行为实体
"""
import sqlite3, sys, json
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "audit_system.db"
sys.stdout.reconfigure(encoding='utf-8')

def get_connection():
    return sqlite3.connect(str(DB_PATH))

# 违规行为实体（按知识图谱schema）
violation_entities = [
    ('违规行为', '虚报套取财政资金', '骗取财政资金行为', '财政资金审计'),
    ('违规行为', '挪用专项资金', '改变资金用途行为', '资金管理审计'),
    ('违规行为', '截留财政资金', '隐瞒截留应缴款项行为', '财政收入审计'),
    ('违规行为', '私存私放资金', '账外循环使用资金行为', '小金库审计'),
    ('违规行为', '违规担保举债', '违规承诺变相举债行为', '政府债务审计'),
    ('违规行为', '骗取社保基金', '虚报冒领社保资金行为', '社保资金审计'),
    ('违规行为', '违规使用医保基金', '过度医疗虚列项目行为', '医保基金审计'),
    ('违规行为', '套取科研经费', '虚报差旅虚开发票行为', '科研经费审计'),
    ('违规行为', '转包工程', '全部转交无资质方施工行为', '工程建设审计'),
    ('违规行为', '违法分包', '分包给无资质企业行为', '工程建设审计'),
    ('违规行为', '挂靠经营', '借用资质投标施工行为', '资质管理审计'),
    ('违规行为', '串通投标', '围标陪标串标行为', '招投标审计'),
    ('违规行为', '违规变更工程', '未经审批擅自变更行为', '项目管理审计'),
    ('违规行为', '工程质量问题', '偷工减料不按图施工行为', '工程质量审计'),
    ('违规行为', '未批先建', '未办理审批即开工行为', '基建程序审计'),
    ('违规行为', '采购程序违规', '应公开招标拆分规避行为', '政府采购审计'),
    ('违规行为', '虚假采购', '虚构需求虚假供应商行为', '政府采购审计'),
    ('违规行为', '采购价格虚高', '串通抬高采购价格行为', '政府采购审计'),
    ('违规行为', '违规收受礼金', '收受管理对象礼金礼品行为', '廉政审计'),
    ('违规行为', '违规经商办企业', '本人或亲属违规经商行为', '廉政审计'),
    ('违规行为', '违规发放津补贴', '巧立名目违规发放福利行为', '薪酬管理审计'),
    ('违规行为', '违规公款吃喝', '超标准接待浪费公款行为', '作风纪律审计'),
    ('违规行为', '超标准配备公务用车', '超标准购车公车私用行为', '公车管理审计'),
    ('违规行为', '违规因公出国', '借考察之名公款旅游行为', '外事管理审计'),
    ('违规行为', '违规减免税费', '越权减免应征不征行为', '税收征管审计'),
    ('违规行为', '少缴社会保险费', '瞒报缴费基数欠缴社保行为', '社保征缴审计'),
    ('违规行为', '违规处置国有资产', '低价转让私分国有资产行为', '资产管理审计'),
    ('违规行为', '违规用地', '未批先用批少占多行为', '土地管理审计'),
    ('违规行为', '环保违规', '超标排污未批先建行为', '环境保护审计'),
    ('违规行为', '套取土地补偿款', '虚报面积伪造资料行为', '征地拆迁审计'),
    ('违规行为', '行政不作为', '推诿拖延不履行职责行为', '行政效能审计'),
    ('违规行为', '超期办理审批', '超时未办结审批事项行为', '行政效率审计'),
    ('违规行为', '擅自设立审批事项', '违法增设许可事项行为', '简政放权审计'),
    ('违规行为', '少记收入', '隐瞒截留各种收入行为', '财务管理审计'),
    ('违规行为', '虚列支出冲抵', '虚构开支冲抵账目行为', '财务造假审计'),
    ('违规行为', '违规举借民间借贷', '变相举借高息借贷行为', '债务管理审计'),
    ('违规行为', '滞留挪用移民资金', '移民安置资金被挪用行为', '移民资金审计'),
    ('违规行为', '违规发放贷款', '违规向关系人发放贷款行为', '金融审计'),
]

def main():
    print("=" * 60)
    print("知识图谱 - 违规行为实体扩充")
    print("=" * 60)
    
    conn = get_connection()
    cur = conn.cursor()
    
    # 统计扩充前
    before = cur.execute(
        "SELECT COUNT(*) FROM knowledge_graph WHERE entity_type = '违规行为'"
    ).fetchone()[0]
    print(f"\n扩充前违规行为实体: {before} 条")
    
    # 检查已存在的
    existing = set(
        r[0] for r in cur.execute(
            "SELECT entity_name FROM knowledge_graph WHERE entity_type = '违规行为'"
        ).fetchall()
    )
    print(f"已存在: {len(existing)} 条")
    
    # 插入新实体（跳过已存在的）
    inserted = 0
    skipped = 0
    for entity_type, entity_name, relation, category in violation_entities:
        if entity_name in existing:
            skipped += 1
            continue
        
        try:
            cur.execute('''
                INSERT INTO knowledge_graph 
                (entity_type, entity_name, relation, related_entity, source, category)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                entity_type,
                entity_name,
                relation,
                '',  # related_entity: 无直接关联主语，留空
                '案例库扩充',
                category
            ))
            inserted += 1
        except Exception as e:
            print(f"  插入失败: {entity_name} - {e}")
    
    conn.commit()
    
    # 统计扩充后
    after = cur.execute(
        "SELECT COUNT(*) FROM knowledge_graph WHERE entity_type = '违规行为'"
    ).fetchone()[0]
    total_kg = cur.execute("SELECT COUNT(*) FROM knowledge_graph").fetchone()[0]
    
    print(f"\n本次新增: {inserted} 条（跳过已存在: {skipped} 条）")
    print(f"扩充后违规行为实体: {after} 条")
    print(f"知识图谱总实体: {total_kg} 条")
    
    # 列出新增的
    new_ones = cur.execute('''
        SELECT entity_name, relation, category 
        FROM knowledge_graph 
        WHERE entity_type = '违规行为' AND source = '案例库扩充'
    ''').fetchall()
    print(f"\n新增违规行为列表:")
    for n in new_ones:
        print(f"  {n[0]} ({n[2]})")
    
    conn.close()
    print(f"\n✅ 知识图谱扩充完成！违规行为: {before} → {after}")

if __name__ == "__main__":
    main()
