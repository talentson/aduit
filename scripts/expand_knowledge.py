"""扩充知识库种子数据：增加审计案例、审计问题、审计方法。"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import aiohttp

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

BASE_URL = "http://localhost:8000/api/v1"


ADDITIONAL_CASES = [
    {"case_type": "经济责任审计", "case_name": "某区区长任期经济责任审计案例", "audit_target": "某区人民政府", "audit_period": "2021-2024年", "issues": [{"description": "违规决策引进高耗能项目,造成财政资金损失", "severity": "重大"}, {"description": "土地出让收入未按规定纳入预算管理", "severity": "重要"}, {"description": "政府投资项目超概算严重", "severity": "重要"}], "methods": ["访谈法", "审阅法", "实地查看", "分析性复核"], "regulations": ["党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定", "中华人民共和国预算法"], "lessons": "完善重大决策程序,加强土地出让收支管理,严格项目概算审核。", "tags": ["经济责任", "政府决策", "土地出让"]},
    {"case_type": "投资审计", "case_name": "某高速公路建设项目竣工决算审计案例", "audit_target": "某高速公路项目", "audit_period": "2020-2024年", "issues": [{"description": "多计工程价款8600万元", "severity": "重大"}, {"description": "变更签证管理不规范,虚假签证涉及金额2300万元", "severity": "重要"}, {"description": "挪用建设资金用于其他项目", "severity": "重要"}, {"description": "未按规定招标直接发包工程", "severity": "重要"}], "methods": ["现场勘查", "工程量复核", "招投标审查", "资金流向追踪"], "regulations": ["建设工程价款结算暂行办法", "中华人民共和国招标投标法", "政府投资项目审计规定"], "lessons": "加强工程变更签证管理,严格招投标程序,强化建设资金监管。", "tags": ["投资审计", "工程价款", "招投标"]},
    {"case_type": "金融审计", "case_name": "某商业银行信贷资产质量审计案例", "audit_target": "某商业银行", "audit_period": "2023年度", "issues": [{"description": "违规向关系人发放信用贷款", "severity": "重大"}, {"description": "贷款五级分类不准确,少计不良贷款12亿元", "severity": "重大"}, {"description": "信贷资金违规流入股市和房地产", "severity": "重要"}, {"description": "承兑汇票业务保证金来源不合规", "severity": "一般"}], "methods": ["数据分析法", "资金追踪", "贷款档案审查", "内控测试"], "regulations": ["中华人民共和国商业银行法", "贷款通则", "商业银行金融资产风险分类办法"], "lessons": "加强信贷风险分类管理,严格贷款三查制度,严防信贷资金违规流向。", "tags": ["金融审计", "信贷风险", "不良贷款"]},
    {"case_type": "社保审计", "case_name": "某市社保基金审计案例", "audit_target": "某市社会保险基金管理中心", "audit_period": "2022-2023年", "issues": [{"description": "违规扩大社保基金支出范围,挪用基金5000万元", "severity": "重大"}, {"description": "重复领取养老金涉及320人", "severity": "重要"}, {"description": "社保费征缴不到位,欠费3.2亿元", "severity": "重要"}, {"description": "定点医疗机构违规套取医保基金", "severity": "重要"}], "methods": ["大数据比对", "数据挖掘", "延伸审计", "交叉验证"], "regulations": ["中华人民共和国社会保险法", "社会保险基金财务制度"], "lessons": "建立多部门数据共享机制,加强定点医疗机构监管,严格基金支出审核。", "tags": ["社保审计", "基金安全", "大数据审计"]},
    {"case_type": "企业审计", "case_name": "某上市公司财务造假审计案例", "audit_target": "某上市公司", "audit_period": "2021-2023年", "issues": [{"description": "虚增营业收入28亿元,虚构应收账款", "severity": "重大"}, {"description": "关联方交易未披露,资金被控股股东占用15亿元", "severity": "重大"}, {"description": "商誉减值测试不充分,虚增利润", "severity": "重要"}, {"description": "货币资金造假,银行存单系伪造", "severity": "重大"}], "methods": ["函证法", "资金流水核查", "关联方穿透", "分析性复核"], "regulations": ["中华人民共和国证券法", "企业会计准则", "上市公司信息披露管理办法"], "lessons": "加强函证程序控制,重视关联方交易识别,警惕货币资金造假迹象。", "tags": ["企业审计", "财务造假", "关联交易"]},
    {"case_type": "农业审计", "case_name": "某县乡村振兴资金审计案例", "audit_target": "某县乡村振兴局", "audit_period": "2022-2023年", "issues": [{"description": "产业项目资金被套取,通过虚假合同转移资金", "severity": "重大"}, {"description": "扶贫项目资产后续管理不到位,闲置浪费", "severity": "重要"}, {"description": "惠农补贴资金发放不精准,存在冒领", "severity": "重要"}, {"description": "项目招投标流于形式", "severity": "一般"}], "methods": ["入户调查", "GPS定位核实", "银行流水核对", "项目资料审查"], "regulations": ["中央财政衔接推进乡村振兴补助资金管理办法", "中华人民共和国招标投标法"], "lessons": "加强产业项目真实性核查,建立项目资产台账,完善补贴发放审核机制。", "tags": ["农业审计", "乡村振兴", "惠农补贴"]},
    {"case_type": "资源环境审计", "case_name": "某流域水污染防治资金审计案例", "audit_target": "某市生态环境局", "audit_period": "2021-2023年", "issues": [{"description": "污水处理厂建成后长期闲置,财政资金浪费1.8亿元", "severity": "重大"}, {"description": "违规审批排污许可证,企业超标排放", "severity": "重要"}, {"description": "环保专项资金挪用用于平衡预算", "severity": "重要"}, {"description": "环境监测数据造假", "severity": "重大"}], "methods": ["卫星遥感", "现场监测", "绩效评价", "数据比对"], "regulations": ["中华人民共和国环境保护法", "水污染防治专项资金管理办法"], "lessons": "加强环保项目可行性论证,建立项目运行监控机制,严格环境执法监管。", "tags": ["资源环境审计", "水污染防治", "环保资金"]},
    {"case_type": "行政事业审计", "case_name": "某高校科研经费审计案例", "audit_target": "某重点大学", "audit_period": "2022-2023年", "issues": [{"description": "虚列劳务费、咨询费套取科研经费", "severity": "重要"}, {"description": "科研经费报销虚假发票", "severity": "重要"}, {"description": "违规将科研经费转出至关联公司", "severity": "重大"}, {"description": "横向科研项目管理混乱", "severity": "一般"}], "methods": ["发票真伪查验", "银行流水核查", "访谈", "合同审查"], "regulations": ["关于进一步完善中央财政科研项目资金管理等政策的若干意见", "科研项目资金管理办法"], "lessons": "完善科研经费报销审核,加强横向课题管理,建立科研诚信机制。", "tags": ["行政事业审计", "科研经费", "高校"]},
    {"case_type": "外资审计", "case_name": "某世界银行贷款项目审计案例", "audit_target": "某市世行贷款项目办", "audit_period": "2020-2024年", "issues": [{"description": "提款报账资料不实,多报世行贷款", "severity": "重大"}, {"description": "项目采购未遵循世行指南", "severity": "重要"}, {"description": "配套资金到位不及时", "severity": "一般"}, {"description": "项目效益未达预期目标", "severity": "重要"}], "methods": ["报账资料审核", "采购程序审查", "现场检查", "绩效评估"], "regulations": ["国际金融组织和外国政府贷款赠款管理办法", "世界银行采购指南"], "lessons": "严格提款报账审核,遵守国际金融组织采购规则,加强项目绩效管理。", "tags": ["外资审计", "世行贷款", "项目采购"]},
    {"case_type": "经济责任审计", "case_name": "某国企董事长任期经济责任审计案例", "audit_target": "某省属国企", "audit_period": "2019-2024年", "issues": [{"description": "违规对外担保造成巨额损失", "severity": "重大"}, {"description": "三重一大决策程序违规,个人擅自决定重大投资", "severity": "重要"}, {"description": "虚增业绩完成考核指标,寅吃卯粮", "severity": "重要"}, {"description": "违规发放薪酬福利", "severity": "一般"}], "methods": ["决策程序审查", "投资绩效分析", "薪酬核算", "董事会记录查阅"], "regulations": ["中央企业违规经营投资责任追究实施办法", "关于进一步推进国有企业贯彻落实三重一大决策制度的意见"], "lessons": "规范三重一大决策程序,加强对外担保管控,建立科学的业绩考核体系。", "tags": ["经济责任审计", "国企", "三重一大"]},
]

ADDITIONAL_ISSUES = [
    {"issue_type": "预算管理问题", "issue_name": "无预算支出", "description": "未列入年度预算的项目发生支出,违反预算管理规定。", "detection_method": "比对预算批复与实际支出,筛选无预算项目的支出记录。", "impact": "削弱预算约束力,影响财政资金使用效益。", "severity": "重要", "recommendation": "严格执行先有预算后有支出原则,确需新增支出应按程序报批调整预算。", "related_regulations": ["中华人民共和国预算法", "中华人民共和国预算法实施条例"], "tags": ["预算管理", "无预算支出"]},
    {"issue_type": "预算管理问题", "issue_name": "超预算支出", "description": "实际支出超出预算批复金额,未经批准擅自突破预算。", "detection_method": "按预算科目对比预算数与实际支出数,计算超支比例和金额。", "impact": "导致预算执行失控,影响其他项目资金安排。", "severity": "重要", "recommendation": "建立预算执行动态监控机制,超预算支出必须履行预算调整程序。", "related_regulations": ["中华人民共和国预算法"], "tags": ["预算管理", "超预算"]},
    {"issue_type": "预算管理问题", "issue_name": "年末突击花钱", "description": "年底集中大额支出,预算执行进度前慢后快。", "detection_method": "按月分析支出进度,重点关注11-12月大额异常支出。", "impact": "资金使用效益低下,容易滋生腐败和浪费。", "severity": "一般", "recommendation": "建立预算执行进度定期通报机制,对进度慢的项目提前预警。", "related_regulations": ["中华人民共和国预算法"], "tags": ["预算执行", "突击花钱"]},
    {"issue_type": "收入征管问题", "issue_name": "应缴未缴财政收入", "description": "按规定应上缴财政的各项收入未及时足额缴库。", "detection_method": "核对收入台账与国库入库记录,筛选未缴或少缴收入。", "impact": "造成财政收入流失,影响预算完整性。", "severity": "重要", "recommendation": "严格执行收支两条线规定,确保各项应收尽收、应缴尽缴。", "related_regulations": ["中华人民共和国预算法", "财政违法行为处罚处分条例"], "tags": ["收入征管", "应缴未缴"]},
    {"issue_type": "收入征管问题", "issue_name": "违规减免税费", "description": "超越权限擅自减免税收或非税收入。", "detection_method": "审查减免税审批文件,比对减免政策依据,发现越权减免。", "impact": "造成财政收入流失,破坏公平竞争环境。", "severity": "重大", "recommendation": "严格税费减免审批权限,不得越权减免或出台与上位法冲突的优惠政策。", "related_regulations": ["中华人民共和国税收征收管理法"], "tags": ["收入征管", "违规减免"]},
    {"issue_type": "支出管理问题", "issue_name": "虚列支出套取资金", "description": "通过虚假合同、虚假发票、虚构业务等方式虚列支出套取财政资金。", "detection_method": "核查支出真实性,比对合同、发票、验收记录和资金流向。", "impact": "财政资金被套取挪用,性质严重。", "severity": "重大", "recommendation": "加强支出审核,严格执行国库集中支付,追查套取资金去向。", "related_regulations": ["财政违法行为处罚处分条例", "中华人民共和国刑法"], "tags": ["支出管理", "虚列支出", "套取资金"]},
    {"issue_type": "支出管理问题", "issue_name": "挤占挪用专项资金", "description": "将具有专门用途的专项资金挪作他用或弥补日常经费不足。", "detection_method": "跟踪专项资金流向,检查是否按指定用途使用。", "impact": "影响特定政策目标实现,损害群众利益。", "severity": "重要", "recommendation": "严格专项资金专款专用,严禁挤占挪用,对已挪用资金限期归还原渠道。", "related_regulations": ["中华人民共和国预算法", "财政违法行为处罚处分条例"], "tags": ["专项资金", "挤占挪用"]},
    {"issue_type": "支出管理问题", "issue_name": "三公经费超预算", "description": "因公出国(境)费、公务用车购置及运行费、公务接待费超预算支出。", "detection_method": "比对三公经费预算数与实际支出数,分析超支原因。", "impact": "违反厉行节约规定,铺张浪费。", "severity": "一般", "recommendation": "严格控制三公经费预算,建立三公经费公开和预警机制。", "related_regulations": ["党政机关厉行节约反对浪费条例"], "tags": ["三公经费", "厉行节约"]},
    {"issue_type": "工程建设问题", "issue_name": "多计工程价款", "description": "通过高套定额、重复计算工程量、虚增材料价格等方式多计工程款。", "detection_method": "现场复核工程量,核实定额套用和材料单价,对比合同价与结算价。", "impact": "建设资金损失浪费。", "severity": "重大", "recommendation": "严格工程结算审核,必要时聘请第三方造价机构审核,追回多付工程款。", "related_regulations": ["建设工程价款结算暂行办法"], "tags": ["工程审计", "多计价款"]},
    {"issue_type": "工程建设问题", "issue_name": "未招标先施工", "description": "应招标的工程建设项目未按规定进行招投标即开工建设。", "detection_method": "对比招标时间、合同签订时间和开工时间,检查招标程序合规性。", "impact": "容易滋生腐败,难以保证工程质量。", "severity": "重要", "recommendation": "严格执行招投标制度,对应招未招项目严肃追究责任。", "related_regulations": ["中华人民共和国招标投标法"], "tags": ["工程审计", "招投标"]},
    {"issue_type": "工程建设问题", "issue_name": "违法转分包", "description": "中标单位将工程违法转包或违规分包给不具备资质的单位。", "detection_method": "核查实际施工单位与中标单位是否一致,检查分包合同和实际施工人员。", "impact": "工程质量安全隐患,拖欠农民工工资风险。", "severity": "重要", "recommendation": "加强施工现场管理,严厉打击违法转分包行为。", "related_regulations": ["中华人民共和国建筑法", "中华人民共和国招标投标法"], "tags": ["工程审计", "转分包"]},
    {"issue_type": "国有资产管理问题", "issue_name": "国有资产流失", "description": "在企业改制、产权转让、资产处置过程中国有资产被低价转让或无偿占有。", "detection_method": "评估资产处置价格是否合理,检查资产转让程序是否合规。", "impact": "国有资产损失,损害国家权益。", "severity": "重大", "recommendation": "严格资产评估程序,进场公开交易,防止暗箱操作。", "related_regulations": ["企业国有资产法", "企业国有资产交易监督管理办法"], "tags": ["国资管理", "资产流失"]},
    {"issue_type": "国有资产管理问题", "issue_name": "账外资产", "description": "应入账核算的资产未在账面上反映,形成账外资产小金库。", "detection_method": "全面盘点实物资产,核对资产台账与财务账,关注资产出租收入。", "impact": "资产失控,容易被侵占挪用。", "severity": "重要", "recommendation": "全面清理账外资产并纳入账内核算,建立资产定期盘点制度。", "related_regulations": ["行政单位国有资产管理暂行办法"], "tags": ["国资管理", "账外资产"]},
    {"issue_type": "政府采购问题", "issue_name": "化整为零规避公开招标", "detection_method": "分析同一类项目的采购频次和金额,检查是否人为拆分包件规避招标限额。", "description": "将达到公开招标数额标准的采购项目拆分为多个小项目规避招标。", "impact": "破坏政府采购公平竞争。", "severity": "重要", "recommendation": "严格政府采购预算管理,严禁化整为零规避招标。", "related_regulations": ["中华人民共和国政府采购法"], "tags": ["政府采购", "规避招标"]},
    {"issue_type": "银行账户问题", "issue_name": "违规开立银行账户", "description": "未经审批擅自开立银行账户,或多头开户逃避监管。", "detection_method": "取得所有银行账户开立审批文件,与实际开户情况比对。", "impact": "资金分散管理,易形成小金库。", "severity": "一般", "recommendation": "严格银行账户审批管理,建立账户年检制度,撤销违规账户。", "related_regulations": ["人民币银行结算账户管理办法"], "tags": ["银行账户", "账户管理"]},
    {"issue_type": "票据管理问题", "issue_name": "使用虚假发票报销", "description": "使用伪造、变造的发票或虚开发票套取资金。", "detection_method": "通过税务发票查验系统核实发票真伪,关注连号发票、异地发票。", "impact": "套取资金,偷逃税款。", "severity": "重要", "recommendation": "严格发票审核,推行电子发票报销,查验发票真实性。", "related_regulations": ["中华人民共和国发票管理办法"], "tags": ["发票管理", "虚假发票"]},
    {"issue_type": "财务核算问题", "issue_name": "账实不符", "description": "会计账簿记录与实物资产、货币资金实际情况不相符。", "detection_method": "进行实物盘点、银行对账、往来款函证,核对账实差异。", "impact": "会计信息失真,资产安全存在隐患。", "severity": "一般", "recommendation": "定期进行资产清查和账务核对,及时处理差异。", "related_regulations": ["中华人民共和国会计法"], "tags": ["财务核算", "账实不符"]},
    {"issue_type": "内控缺陷问题", "issue_name": "不相容岗位未分离", "description": "出纳兼管稽核、会计档案保管,采购兼验收等不相容职务未分离。", "detection_method": "了解岗位职责分工,检查关键岗位是否做到不相容分离。", "impact": "增加舞弊风险,缺乏有效制约。", "severity": "一般", "recommendation": "严格执行不相容岗位分离制度,形成有效内部牵制。", "related_regulations": ["行政事业单位内部控制规范"], "tags": ["内部控制", "岗位分离"]},
    {"issue_type": "绩效管理问题", "issue_name": "项目绩效目标未达成", "description": "财政资金投入的项目未达到预期绩效目标,资金使用效益低下。", "detection_method": "对比项目可行性研究报告设定的绩效目标与实际完成情况。", "impact": "财政资金浪费,政策效果不佳。", "severity": "重要", "recommendation": "建立全过程预算绩效管理机制,强化绩效评价结果应用。", "related_regulations": ["项目支出绩效评价管理办法"], "tags": ["绩效管理", "资金效益"]},
    {"issue_type": "惠民补贴问题", "issue_name": "虚报冒领惠民补贴", "description": "通过虚构对象、虚报面积或人数等方式骗取惠农惠民补贴资金。", "detection_method": "多部门数据比对（工商、公安、民政、房产等）,筛选不符合条件人员。", "impact": "损害群众利益,影响政策公信力。", "severity": "重大", "recommendation": "建立多部门数据共享和交叉验证机制,加强补贴对象资格审核。", "related_regulations": ["财政违法行为处罚处分条例"], "tags": ["惠民补贴", "虚报冒领"]},
]

ADDITIONAL_METHODS = [
    {"method_type": "数据分析方法", "method_name": "Benford定律分析法", "description": "利用Benford定律检测财务数据异常,识别人为篡改数据的痕迹。", "steps": ["获取被审计单位完整的电子数据", "提取需要分析的数值字段", "计算首位数字1-9的出现频率", "与Benford定律理论分布对比", "对偏差大的数字区间进行重点抽查"], "applicable_scenarios": ["财务收支审计", "发票真伪鉴别", "销售收入核查", "费用报销审查"], "advantages": "快速定位异常数据,效率高,覆盖面广", "limitations": "需要大数据量,对精确控制的数字不适用", "tags": ["数据分析", "Benford", "异常检测"]},
    {"method_type": "数据分析方法", "method_name": "社会网络分析法", "description": "通过分析关联关系网络识别隐蔽的关联方交易和利益输送。", "steps": ["收集企业工商、投资、任职等关联数据", "构建资金往来和关联关系图谱", "识别关键节点和异常关系路径", "穿透核查最终受益人", "对异常关联交易进行延伸审计"], "applicable_scenarios": ["关联方交易审计", "资金追踪", "利益输送识别"], "advantages": "可视化关联关系,发现隐蔽关联方", "limitations": "数据获取难度大,分析工具要求高", "tags": ["数据分析", "关联方", "网络分析"]},
    {"method_type": "审计取证方法", "method_name": "银行流水穿透核查法", "description": "逐笔核查银行账户资金流水,追踪资金来源和去向。", "steps": ["获取被审计单位所有银行账户流水", "筛选大额、整数、异常时间交易", "追踪对手方信息和资金去向", "对多层转账进行穿透追踪", "识别资金闭环回流和异常资金路径"], "applicable_scenarios": ["经济责任审计", "财务造假核查", "套取资金审计"], "advantages": "直接获取资金真实流向,证据力强", "limitations": "数据量大,需要银行配合,多层穿透难度大", "tags": ["资金追踪", "银行流水", "穿透核查"]},
    {"method_type": "审计取证方法", "method_name": "现场盘点法", "description": "到实物资产存放地点进行实地盘点,核实资产是否真实存在。", "steps": ["制定盘点计划,确定盘点范围和时间", "到达现场监督盘点过程", "记录实存数量和状态", "与账面记录对比分析差异", "对差异原因进行调查"], "applicable_scenarios": ["存货审计", "固定资产审计", "现金盘点"], "advantages": "直接验证资产存在性,发现账外资产", "limitations": "耗时耗力,难以覆盖全部资产", "tags": ["实物核查", "盘点", "现场审计"]},
    {"method_type": "审计取证方法", "method_name": "函证法", "description": "通过向第三方发函询证来验证往来款项、银行存款等的真实性。", "steps": ["确定函证对象和函证内容", "审计人员直接控制函证收发过程", "对回函结果进行分析", "对未回函项目实施替代程序", "记录函证过程和结果"], "applicable_scenarios": ["银行存款验证", "往来款项核实", "外存存货确认"], "advantages": "获取外部证据,可靠性高", "limitations": "回函率可能不高,存在函证造假风险", "tags": ["外部取证", "函证", "往来款"]},
    {"method_type": "审计分析方法", "method_name": "趋势分析法", "description": "通过对比多期财务数据和业务数据,分析变化趋势发现异常波动。", "steps": ["收集多期可比数据", "计算各期变动额和变动率", "绘制趋势图表", "识别异常波动点", "调查波动原因"], "applicable_scenarios": ["收入分析", "成本费用分析", "预算执行分析"], "advantages": "直观发现异常变化,提供审计线索", "limitations": "只能发现异常,不能直接定性问题", "tags": ["分析性复核", "趋势分析", "异常波动"]},
    {"method_type": "审计分析方法", "method_name": "比率分析法", "description": "计算财务比率和业务比率,通过比率异常发现潜在问题。", "steps": ["选择相关财务和业务指标", "计算各期比率值", "与行业标准、历史数据对比", "对比率异常项目深入分析", "结合业务实质判断问题性质"], "applicable_scenarios": ["企业财务分析", "偿债能力分析", "运营效率分析"], "advantages": "简单易行,快速识别风险领域", "limitations": "单一比率参考价值有限,需结合多维度分析", "tags": ["财务分析", "比率", "风险识别"]},
    {"method_type": "IT审计方法", "method_name": "数据备份恢复测试法", "description": "测试信息系统数据备份和恢复机制的有效性。", "steps": ["审查备份策略和记录", "在测试环境中执行恢复操作", "验证恢复数据的完整性和准确性", "检查恢复时间是否满足要求", "评估备份恢复机制的可靠性"], "applicable_scenarios": ["信息系统审计", "数据安全审计"], "advantages": "实际验证备份有效性", "limitations": "测试风险较大,需在隔离环境进行", "tags": ["IT审计", "数据安全", "灾难恢复"]},
    {"method_type": "IT审计方法", "method_name": "日志分析法", "description": "分析信息系统操作日志,发现异常操作和违规行为。", "steps": ["获取系统操作日志和数据库日志", "筛选异常时间、异常账号操作", "分析操作序列是否符合业务逻辑", "追踪异常操作的详细内容", "固定审计证据"], "applicable_scenarios": ["信息系统审计", "数据篡改排查", "权限滥用审计"], "advantages": "记录用户真实操作,证据确凿", "limitations": "日志可能被删除或篡改,日志量巨大", "tags": ["IT审计", "日志", "操作审计"]},
    {"method_type": "绩效审计方法", "method_name": "成本效益分析法", "description": "对比项目成本与产生的效益,评价财政资金使用经济性、效率性、效果性。", "steps": ["确定项目投入成本", "量化项目产出和效果", "计算成本效益比率", "与预期目标和同类项目对比", "评价资金使用绩效并提出建议"], "applicable_scenarios": ["政府投资项目审计", "专项资金绩效审计"], "advantages": "量化评价资金使用效果", "limitations": "社会效益难以量化", "tags": ["绩效审计", "成本效益", "绩效评价"]},
    {"method_type": "专项审计方法", "method_name": "多维数据碰撞法", "description": "将多个部门、多个来源的数据进行交叉比对,发现数据矛盾和疑点。", "steps": ["确定审计目标和所需数据源", "采集多部门数据（工商、税务、房产、车辆、社保等）", "建立数据关联规则", "执行数据碰撞比对", "对疑点数据进行核实"], "applicable_scenarios": ["惠民补贴审计", "保障房资格审计", "公积金审计"], "advantages": "精准定位违规对象,效率极高", "limitations": "跨部门数据协调难度大", "tags": ["大数据审计", "数据比对", "精准审计"]},
    {"method_type": "专项审计方法", "method_name": "GPS/GIS核实法", "description": "利用卫星遥感和地理信息系统技术核实工程项目、土地使用等的真实性。", "steps": ["获取历史卫星影像数据", "获取项目申报和建设资料", "对比不同时期影像变化", "现场GPS定位核实", "核实项目实际建设情况"], "applicable_scenarios": ["土地审计", "林业审计", "工程建设审计", "农业补贴审计"], "advantages": "客观验证实物状况,难以造假", "limitations": "影像获取有时滞,恶劣天气影响精度", "tags": ["资源环境审计", "遥感", "GIS"]},
    {"method_type": "访谈方法", "method_name": "个别谈话法", "description": "与被审计单位相关人员单独谈话了解情况,获取审计线索。", "steps": ["确定谈话对象和谈话提纲", "选择合适谈话环境", "按提纲进行开放式提问", "注意观察对方反应和逻辑矛盾", "做好谈话记录并签字确认"], "applicable_scenarios": ["经济责任审计", "案件线索核实", "内控了解"], "advantages": "获取书面资料以外的信息,发现线索", "limitations": "口头证据可靠性有限,需要其他证据佐证", "tags": ["访谈", "谈话", "线索发现"]},
    {"method_type": "抽样审计方法", "method_name": "货币单位抽样法", "description": "以货币单位为抽样单元进行属性抽样,高效测试总体中是否存在重大错报。", "steps": ["确定抽样总体和置信水平", "计算样本量和抽样间隔", "按等距间隔选取样本", "对样本进行详细审查", "根据样本结果推断总体"], "applicable_scenarios": ["实质性测试", "费用报销抽查", "支出合规性测试"], "advantages": "自动聚焦大额项目,统计科学", "limitations": "对零余额和负余额项目处理复杂", "tags": ["审计抽样", "货币单位抽样", "统计抽样"]},
    {"method_type": "持续审计方法", "method_name": "审计预警指标法", "description": "建立关键风险指标(KRI)体系,实时监控异常变化实现持续审计。", "steps": ["识别关键风险领域", "设定预警指标和阈值", "建立数据采集和分析模型", "实时监控指标变动", "触发预警后及时核查"], "applicable_scenarios": ["金融机构审计", "预算执行监控", "国企日常监督"], "advantages": "实现事中监控,及时发现问题", "limitations": "初始建设成本高,需要持续优化指标", "tags": ["持续审计", "预警", "实时监控"]},
]


def format_case(item: dict) -> dict:
    parts = [
        f"【{item['case_type']}】{item['case_name']}",
        f"被审计单位: {item.get('audit_target', '')}",
        f"审计期间: {item.get('audit_period', '')}",
        "",
        "主要问题:",
    ]
    for i, issue in enumerate(item.get("issues", []), 1):
        parts.append(f"  {i}. [{issue.get('severity', '一般')}] {issue.get('description', '')}")
    parts.append("")
    parts.append(f"采用的审计方法: {', '.join(item.get('methods', []))}")
    parts.append(f"涉及法规: {', '.join(item.get('regulations', []))}")
    if item.get("lessons"):
        parts.append(f"经验教训: {item['lessons']}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return {"title": item["case_name"], "content": "\n".join(parts), "category": "案例"}


def format_issue(item: dict) -> dict:
    parts = [
        f"【{item['issue_type']}】{item['issue_name']}",
        f"问题描述: {item.get('description', '')}",
        f"发现方法: {item.get('detection_method', '')}",
        f"影响: {item.get('impact', '')}",
        f"严重程度: {item.get('severity', '一般')}",
        f"审计建议: {item.get('recommendation', '')}",
    ]
    if item.get("related_regulations"):
        parts.append(f"相关法规: {', '.join(item['related_regulations'])}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return {"title": item["issue_name"], "content": "\n".join(parts), "category": "问题"}


def format_method(item: dict) -> dict:
    parts = [
        f"【{item['method_type']}】{item['method_name']}",
        f"简介: {item.get('description', '')}",
        "",
        "实施步骤:",
    ]
    for i, step in enumerate(item.get("steps", []), 1):
        parts.append(f"  {i}. {step}")
    if item.get("applicable_scenarios"):
        parts.append(f"适用场景: {', '.join(item['applicable_scenarios'])}")
    if item.get("advantages"):
        parts.append(f"优点: {item['advantages']}")
    if item.get("limitations"):
        parts.append(f"局限性: {item['limitations']}")
    if item.get("tags"):
        parts.append(f"标签: {', '.join(item['tags'])}")
    return {"title": item["method_name"], "content": "\n".join(parts), "category": "方法"}


async def login(session: aiohttp.ClientSession) -> str:
    async with session.post(f"{BASE_URL}/auth/login", json={"username": "admin", "password": _admin_password()}) as resp:
        data = await resp.json()
        token = data.get("data", {}).get("access_token") or data.get("access_token")
        if not token:
            print(f"登录失败: {data}")
            sys.exit(1)
        return token


async def bulk_create(session: aiohttp.ClientSession, token: str, items: list[dict], batch_size: int = 50) -> int:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    created = 0
    errors = 0
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        try:
            async with session.post(
                f"{BASE_URL}/knowledge/bulk/create",
                headers=headers,
                json={"items": batch},
            ) as resp:
                data = await resp.json()
                if data.get("code") == 0:
                    c = data.get("data", {}).get("success", 0)
                    created += c
                    print(f"  batch {i//batch_size+1}: created {c}")
                else:
                    errors += len(batch)
                    print(f"  batch {i//batch_size+1} error: {data.get('message', '')}")
        except Exception as e:
            errors += len(batch)
            print(f"  batch {i//batch_size+1} exception: {e}")
    return created


async def main():
    all_items = []
    for c in ADDITIONAL_CASES:
        all_items.append(format_case(c))
    for iss in ADDITIONAL_ISSUES:
        all_items.append(format_issue(iss))
    for m in ADDITIONAL_METHODS:
        all_items.append(format_method(m))

    print(f"准备导入 {len(all_items)} 条知识库数据")
    print(f"  - 案例: {len(ADDITIONAL_CASES)}")
    print(f"  - 问题: {len(ADDITIONAL_ISSUES)}")
    print(f"  - 方法: {len(ADDITIONAL_METHODS)}")

    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        print("\n正在登录...")
        token = await login(session)
        print("登录成功")

        print("\n开始批量导入...")
        started = time.time()
        created = await bulk_create(session, token, all_items)
        elapsed = time.time() - started
        print(f"\n导入完成: 创建 {created} 条, 用时 {elapsed:.1f}s")


if __name__ == "__main__":
    asyncio.run(main())
