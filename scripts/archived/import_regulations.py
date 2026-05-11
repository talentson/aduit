#!/usr/bin/env python3

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bid_review.core.legal_db import LegalRegulationDB, Regulation, RegulationCategory

db = LegalRegulationDB()

regulations = [
    # 审计法相关
    Regulation(
        id="AUDIT-001",
        title="中华人民共和国审计法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第一条",
        content="为了加强国家的审计监督，维护国家财政经济秩序，提高财政资金使用效益，促进廉政建设，保障国民经济和社会健康发展，根据宪法，制定本法。",
        keywords=["审计监督", "财政经济", "廉政建设"],
        effective_date="2021-01-01",
        is_valid=True
    ),
    Regulation(
        id="AUDIT-002",
        title="中华人民共和国审计法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第二条",
        content="国家实行审计监督制度。坚持中国共产党对审计工作的领导，构建集中统一、全面覆盖、权威高效的审计监督体系。国务院和县级以上地方人民政府设立审计机关。",
        keywords=["审计监督制度", "审计机关", "党的领导"],
        effective_date="2021-01-01",
        is_valid=True
    ),
    Regulation(
        id="AUDIT-003",
        title="中华人民共和国审计法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第三条",
        content="审计机关依照法律规定的职权和程序，进行审计监督。审计机关依据有关财政收支、财务收支的法律、法规和国家其他有关规定进行审计评价，在法定职权范围内作出审计决定。",
        keywords=["审计监督", "职权", "审计决定"],
        effective_date="2021-01-01",
        is_valid=True
    ),
    Regulation(
        id="AUDIT-004",
        title="中华人民共和国审计法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第十六条",
        content="审计机关对本级各部门（含直属单位）和下级政府预算的执行情况和决算以及其他财政收支情况，进行审计监督。",
        keywords=["预算执行", "决算", "财政收支"],
        effective_date="2021-01-01",
        is_valid=True
    ),
    # 预算法相关
    Regulation(
        id="BUDGET-001",
        title="中华人民共和国预算法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第一条",
        content="为了规范政府收支行为，强化预算约束，加强对预算的管理和监督，建立健全全面规范、公开透明的预算制度，保障经济社会的健康发展，根据宪法，制定本法。",
        keywords=["预算约束", "预算管理", "预算监督"],
        effective_date="2018-01-01",
        is_valid=True
    ),
    Regulation(
        id="BUDGET-002",
        title="中华人民共和国预算法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第三十二条",
        content="各部门、各单位应当按照国务院财政部门制定的政府收支分类科目编制预算草案。政府收支分类科目，收入分为类、款、项、目；支出按其功能分类分为类、款、项，按其经济性质分类分为类、款。",
        keywords=["收支分类", "预算编制", "政府收支"],
        effective_date="2018-01-01",
        is_valid=True
    ),
    # 财政违法行为处罚处分条例
    Regulation(
        id="FINANCE-001",
        title="财政违法行为处罚处分条例",
        category=RegulationCategory.GOVERNMENT_RULES,
        article_number="第六条",
        content="国家机关及其工作人员有下列违反规定使用、骗取财政资金的行为之一的，责令改正，调整有关会计账目，追回有关财政资金，限期退还违法所得。对单位给予警告或者通报批评。对直接负责的主管人员和其他直接责任人员给予记大过处分；情节较重的，给予降级或者撤职处分；情节严重的，给予开除处分。",
        keywords=["财政资金", "骗取", "处罚处分"],
        effective_date="2011-01-08",
        is_valid=True
    ),
    Regulation(
        id="FINANCE-002",
        title="财政违法行为处罚处分条例",
        category=RegulationCategory.GOVERNMENT_RULES,
        article_number="第九条",
        content="单位和个人有下列违反国家有关投资建设项目规定的行为之一的，责令改正，调整有关会计账目，追回被截留、挪用、骗取的国家建设资金，没收违法所得，核减或者停止拨付工程投资。",
        keywords=["投资项目", "建设资金", "截留挪用"],
        effective_date="2011-01-08",
        is_valid=True
    ),
    # 政府采购法相关
    Regulation(
        id="PROCURE-001",
        title="中华人民共和国政府采购法",
        category=RegulationCategory.GOVERNMENT_PROCUREMENT,
        article_number="第二条",
        content="在中华人民共和国境内进行的政府采购适用本法。本法所称政府采购，是指各级国家机关、事业单位和团体组织，使用财政性资金采购依法制定的集中采购目录以内的或者采购限额标准以上的货物、工程和服务的行为。",
        keywords=["政府采购", "财政性资金", "集中采购"],
        effective_date="2014-01-01",
        is_valid=True
    ),
    Regulation(
        id="PROCURE-002",
        title="中华人民共和国政府采购法",
        category=RegulationCategory.GOVERNMENT_PROCUREMENT,
        article_number="第二十六条",
        content="政府采购采用以下方式：（一）公开招标；（二）邀请招标；（三）竞争性谈判；（四）单一来源采购；（五）询价；（六）国务院政府采购监督管理部门认定的其他采购方式。公开招标应作为政府采购的主要采购方式。",
        keywords=["采购方式", "公开招标", "邀请招标"],
        effective_date="2014-01-01",
        is_valid=True
    ),
    # 招标投标法相关
    Regulation(
        id="BID-001",
        title="中华人民共和国招标投标法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第三条",
        content="在中华人民共和国境内进行下列工程建设项目包括项目的勘察、设计、施工、监理以及与工程建设有关的重要设备、材料等的采购，必须进行招标：（一）大型基础设施、公用事业等关系社会公共利益、公众安全的项目；（二）全部或者部分使用国有资金投资或者国家融资的项目；（三）使用国际组织或者外国政府贷款、援助资金的项目。",
        keywords=["必须招标", "基础设施", "国有资金"],
        effective_date="2017-01-01",
        is_valid=True
    ),
    Regulation(
        id="BID-002",
        title="中华人民共和国招标投标法",
        category=RegulationCategory.BIDDING_LAW,
        article_number="第四条",
        content="任何单位和个人不得将依法必须进行招标的项目化整为零或者以其他任何方式规避招标。",
        keywords=["规避招标", "化整为零", "必须招标"],
        effective_date="2017-01-01",
        is_valid=True
    ),
    # 会计法相关
    Regulation(
        id="ACCOUNT-001",
        title="中华人民共和国会计法",
        category=RegulationCategory.CONTRACT_LAW,
        article_number="第九条",
        content="各单位必须根据实际发生的经济业务事项进行会计核算，填制会计凭证，登记会计账簿，编制财务会计报告。任何单位不得以虚假的经济业务事项或者资料进行会计核算。",
        keywords=["会计核算", "会计凭证", "虚假业务"],
        effective_date="2017-01-01",
        is_valid=True
    ),
    Regulation(
        id="ACCOUNT-002",
        title="中华人民共和国会计法",
        category=RegulationCategory.CONTRACT_LAW,
        article_number="第十三条",
        content="会计凭证、会计账簿、财务会计报告和其他会计资料，必须符合国家统一的会计制度的规定。任何单位和个人不得伪造、变造会计凭证、会计账簿及其他会计资料，不得提供虚假的财务会计报告。",
        keywords=["会计凭证", "伪造变造", "虚假报告"],
        effective_date="2017-01-01",
        is_valid=True
    ),
    # 企业国有资产法
    Regulation(
        id="STATE-001",
        title="中华人民共和国企业国有资产法",
        category=RegulationCategory.ADMINISTRATIVE_PENALTY,
        article_number="第四十七条",
        content="国有独资企业、国有独资公司和国有资本控股公司合并、分立、改制，转让重大财产，以非货币财产对外投资，清算或者有法律、行政法规以及企业章程规定应当进行资产评估的其他情形的，应当按照规定对有关资产进行评估。",
        keywords=["国有资产", "资产评估", "国有独资"],
        effective_date="2009-01-01",
        is_valid=True
    ),
    Regulation(
        id="STATE-002",
        title="中华人民共和国企业国有资产法",
        category=RegulationCategory.ADMINISTRATIVE_PENALTY,
        article_number="第五十三条",
        content="履行出资人职责的机构任命或者建议任命的董事、监事、高级管理人员有下列行为之一，造成国有资产损失的，依法承担赔偿责任；属于国家工作人员的，并依法给予处分。",
        keywords=["国有资产损失", "赔偿责任", "处分"],
        effective_date="2009-01-01",
        is_valid=True
    ),
]

success, failed = db.add_regulation_batch(regulations)
print(f"导入完成: 成功 {success} 条, 失败 {failed} 条")

stats = db.get_statistics()
print(f"\n法规库统计:")
print(f"  总法规数: {stats['total_regulations']}")
print(f"  有效法规数: {stats['active_regulations']}")
print(f"  已失效法规数: {stats['invalidated_regulations']}")
print(f"  分类统计: {stats['by_category']}")
