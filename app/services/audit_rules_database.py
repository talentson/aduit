import json
import os
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class AuditRulesDatabase:
    """审计规则数据库 - 存储所有审计规则和定性表述"""

    _instance: Optional["AuditRulesDatabase"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        logger.info("初始化审计规则数据库")
        self.rules_db: List[Dict] = []
        self.category_index: Dict[str, List[int]] = {}
        self.keyword_index: Dict[str, List[int]] = {}
        self._load_rules()

    def _load_rules(self):
        """加载审计规则"""
        try:
            # 跳过导入审计法规向导，直接使用默认规则
            # 避免因文件路径问题导致启动卡住
            logger.info("使用默认审计规则")
            self.rules_db = self._get_default_rules()
            self._build_index()
            logger.info(f"审计规则数据库加载完成: {len(self.rules_db)}条规则")
        except Exception as e:
            logger.warning(f"加载规则失败: {e}, 使用默认规则")
            self.rules_db = self._get_default_rules()
            self._build_index()

    def _build_index(self):
        """构建索引"""
        self.category_index = {}
        self.keyword_index = {}

        for idx, rule in enumerate(self.rules_db):
            category = rule.get("category", "other")
            if category not in self.category_index:
                self.category_index[category] = []
            self.category_index[category].append(idx)

            for kw in rule.get("keywords", []):
                if kw not in self.keyword_index:
                    self.keyword_index[kw] = []
                self.keyword_index[kw].append(idx)

    def _get_default_rules(self) -> List[Dict]:
        """获取默认规则 - 来自审计常用定性表述及适用法规向导"""
        return [
            # ========== 固定资产投资审计 ==========
            {
                "id": "FA001",
                "category": "fixed_assets",
                "sub_category": "重大政策措施和决策部署贯彻落实",
                "name": "违反政府投资管理相关政策规定",
                "keywords": ["投融资体制改革", "三个清单", "歧视性政策", "政府投资"],
                "description": '投融资体制改革与其他领域改革不协同；贯彻落实投资项目"三个清单"管理制度不到位；没有制定深化投融资体制改革的具体方案，或任务分工、时间节点不明确',
                "severity": "重要",
                "regulation_basis": [
                    "《中共中央 国务院关于深化投融资体制改革的意见》",
                    "《政府投资条例》第六条",
                    "《优化营商环境条例》第十二条",
                ],
                "handling": "责令改正，对负有责任的领导人员和直接责任人员依法给予处分",
            },
            {
                "id": "FA002",
                "category": "fixed_assets",
                "sub_category": "重大政策措施和决策部署贯彻落实",
                "name": "违反政府投资计划管理相关政策规定",
                "keywords": ["政府投资计划", "三年滚动", "中期财政规划"],
                "description": "三年滚动政府投资计划与中期财政规划不衔接；政府投资年度计划未细化，或未与本级预算衔接",
                "severity": "重要",
                "regulation_basis": [
                    "《政府投资条例》第八条",
                    "《关于深化投融资体制改革的意见》(七)",
                ],
                "handling": "责令改正，对负有责任的领导人员和直接责任人员依法给予处分",
            },
            {
                "id": "FA003",
                "category": "fixed_assets",
                "sub_category": "重大政策措施和决策部署贯彻落实",
                "name": "违反政府投资资金安排相关政策规定",
                "keywords": ["政府投资资金", "经营性项目", "未入库"],
                "description": "政府投资资金投向市场能够有效配置资源的领域或大量支持经营性项目；对未入库项目安排政府投资",
                "severity": "重大",
                "regulation_basis": [
                    "《政府投资条例》第三条",
                    "《关于深化投融资体制改革的意见》(五)",
                ],
                "handling": "责令改正，为不符合规定的项目安排投资补助、贷款贴息等政府投资资金的，追回资金",
            },
            {
                "id": "FA004",
                "category": "fixed_assets",
                "sub_category": "重大政策措施和决策部署贯彻落实",
                "name": "违规收费",
                "keywords": ["违规收费", "行政事业性收费", "保证金", "评估评审费"],
                "description": "违规征收国家已取消或停征的行政事业性收费；依托行政职权、行政资源及影响力通过垄断经营、指定服务、强制培训等违规收费",
                "severity": "重要",
                "regulation_basis": [
                    "《优化营商环境条例》",
                    "《财政部关于加强和规范强省会建设工作的实施意见》",
                ],
                "handling": "责令改正，退还违规收取的费用",
            },
            {
                "id": "FA005",
                "category": "fixed_assets",
                "sub_category": "项目建设程序",
                "name": "违规审批、越权审批建设项目",
                "keywords": ["违规审批", "越权审批", "降低标准"],
                "description": "违规、超越规定审批权限审批建设项目；降低标准批准建设项目",
                "severity": "重大",
                "regulation_basis": ["《政府投资条例》", "《企业投资项目核准和备案管理办法》"],
                "handling": "责令改正，对负有责任的领导人员和直接责任人员依法给予处分",
            },
            {
                "id": "FA006",
                "category": "fixed_assets",
                "sub_category": "项目建设程序",
                "name": "批准、核准建设不符合国家有关规定的建设项目",
                "keywords": ["不符合产业政策", "不符合节能标准", "核准建设"],
                "description": "批准、核准建设不符合国家产业政策的生产项目；批准、核准建设不符合国家强制性节能标准的工程建设项目",
                "severity": "重大",
                "regulation_basis": ["《政府投资条例》第九条", "《节约能源法》第十一条"],
                "handling": "责令改正，对不符合规定的项目予以撤销",
            },
            {
                "id": "FA007",
                "category": "fixed_assets",
                "sub_category": "项目建设程序",
                "name": "未按规定办理项目审批等手续",
                "keywords": ["未办理审批", "化整为零", "虚假资料"],
                "description": "建设单位未严格执行立项、可研、初步设计、用地、环评等基本建设程序；建设单位以化整为零，提供虚假资料等不正当手段取得项目审批等文件",
                "severity": "重要",
                "regulation_basis": ["《政府投资条例》", "《企业投资项目核准和备案管理办法》"],
                "handling": "责令改正，追回违法取得的资金",
            },
            {
                "id": "FA008",
                "category": "fixed_assets",
                "sub_category": "项目建设程序",
                "name": "建设项目违规开工或违规建设",
                "keywords": ["未履行环评", "未取得规划许可证", "未取得施工许可证", "擅自开工"],
                "description": "未履行环评程序擅自开工；未取得规划许可证或者未按照规划许可证的规定进行建设；应取得而未取得施工许可证擅自施工",
                "severity": "重要",
                "regulation_basis": [
                    "《环境影响评价法》第三十一条",
                    "《城乡规划法》第六十四条",
                    "《建筑法》第六十四条",
                ],
                "handling": "责令停止建设，罚款",
            },
            {
                "id": "FA009",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "项目资本金不符合要求",
                "keywords": ["资本金", "项目资本金", "未到位", "名股实债"],
                "description": "项目最低资本金比例不符合规定；资本金未按照规定进度和数额到位；项目未落实资本金就进行建设",
                "severity": "重大",
                "regulation_basis": [
                    "《国务院关于调整和完善固定资产投资项目资本金制度的通知》",
                    "《政府投资条例》",
                ],
                "handling": "责令改正，暂停项目建设",
            },
            {
                "id": "FA010",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "项目违规举债产生政府性债务风险",
                "keywords": ["违规举债", "政府性债务", "担保函", "承诺函"],
                "description": "政府部门以文件、会议纪要等形式违规举债，落实项目配套财政资金；政府部门以担保函、承诺函等形式为建设项目融资提供担保",
                "severity": "重大",
                "regulation_basis": ["《预算法》,《地方政府隐性债务问责办法》"],
                "handling": "责令改正，对责任人给予处分，追究问责",
            },
            {
                "id": "FA011",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "滞留、截留、转移、侵占、挪用建设资金",
                "keywords": ["滞留", "截留", "转移", "侵占", "挪用"],
                "description": "滞留、截留建设资金；转移、侵占、挪用建设资金",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条", "《政府投资条例》"],
                "handling": "责令改正，追回被截留、侵占、挪用的资金；收缴财政；对责任人给予行政处分",
            },
            {
                "id": "FA012",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "骗取国家建设资金",
                "keywords": ["套取", "骗取", "虚假项目", "多头申报", "重复申报"],
                "description": "通过编制虚假材料、虚构项目等方式骗取国家建设资金；将同一项目多头申报、重复申报，骗取国家建设资金",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条", "《刑法》"],
                "handling": "追回被骗取的资金，没收违法所得，罚款；追究刑事责任",
            },
            {
                "id": "FA013",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "虚列投资完成额",
                "keywords": ["虚列", "建筑安装工程", "设备投资", "待摊投资"],
                "description": "虚列建筑安装工程投资；虚列设备投资；虚列转出投资；虚列待摊投资和其他投资",
                "severity": "重要",
                "regulation_basis": ["《基本建设财务管理规定》"],
                "handling": "责令改正，追回虚列的资金",
            },
            {
                "id": "FA014",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "概（预）算执行不严格",
                "keywords": ["超概算", "超规模", "超标准", "擅自增加建设内容"],
                "description": "未按照批准的概（预）算内容实施，超标准、超规模、超概（预）算建设；擅自增加建设内容，超概（预）算建设",
                "severity": "重要",
                "regulation_basis": ["《政府投资条例》第十七条", "《基本建设财务管理规定》"],
                "handling": "责令改正，调整概算",
            },
            {
                "id": "FA015",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "name": "违反中央八项规定及实施细则精神列支项目建设成本",
                "keywords": ["八项规定", "业务招待费", "差旅费", "津贴"],
                "description": "无概（预）算列支项目业务招待费；超范围超标准列支项目业务招待费；超标准报销项目差旅费；超标准发放人员工资及施工现场津贴",
                "severity": "重大",
                "regulation_basis": ["《中央八项规定精神及实施细则》", "《基本建设财务管理规定》"],
                "handling": "清退违规费用，对相关责任人给予党纪政务处分",
            },
            {
                "id": "FA016",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "name": "未按规定招标",
                "keywords": ["未招标", "化整为零", "规避招标", "拆分项目"],
                "description": "项目和设备材料采购等未按规定招标；项目化整为零规避招标；利用划分标段规避招标",
                "severity": "重大",
                "regulation_basis": [
                    "《招标投标法》第三条",
                    "《政府采购法》第七条",
                    "《必须招标的工程项目规定》",
                ],
                "handling": "责令改正，处项目金额千分之五以上千分之十以下的罚款；对责任人给予处分",
            },
            {
                "id": "FA017",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "name": "违规采取邀请招标方式",
                "keywords": ["邀请招标", "未经批准", "虚假资料"],
                "description": "未经批准邀请招标；提供虚假资料获批邀请招标；应公开招标而采取邀请招标",
                "severity": "重要",
                "regulation_basis": ["《招标投标法》第十一条", "《政府采购法》"],
                "handling": "责令改正，罚款",
            },
            {
                "id": "FA018",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "name": "违规串通投标",
                "keywords": ["串通投标", "围标", "陪标", "行贿"],
                "description": "投标人相互串通投标；投标人与招标人串通投标；投标人向招标人或评标委员会成员行贿谋取中标",
                "severity": "重大",
                "regulation_basis": ["《招标投标法》第三十二条", "《政府采购法》第七十七条"],
                "handling": "中标无效，没收投标保证金；对责任人给予处分；追究刑事责任",
            },
            {
                "id": "FA019",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "name": "违规签订合同",
                "keywords": ["背离实质性内容", "招标文件", "投标文件"],
                "description": "不按照招标文件和中标人的投标文件订立合同；订立背离合同实质性内容的协议",
                "severity": "重要",
                "regulation_basis": ["《招标投标法》第四十六条", "《政府采购法》"],
                "handling": "责令改正，罚款",
            },
            {
                "id": "FA020",
                "category": "fixed_assets",
                "sub_category": "项目建设管理",
                "name": "建设单位违规发包",
                "keywords": ["违规发包", "资质条件", "肢解发包"],
                "description": "建设单位将工程发包给不具有相应资质条件的勘察、设计、施工单位；将工程肢解发包",
                "severity": "重大",
                "regulation_basis": ["《建筑法》第二十二条", "《建设工程质量管理条例》第九条"],
                "handling": "责令改正，罚款",
            },
            {
                "id": "FA021",
                "category": "fixed_assets",
                "sub_category": "项目建设管理",
                "name": "施工单位转包、违法分包工程",
                "keywords": ["转包", "违法分包", "肢解发包", "主体结构分包"],
                "description": "施工单位将其承包的全部工程转包给他人；将其承包的工程肢解以后以分包的名义分别转包给他人；将工程主体结构施工分包给其他单位",
                "severity": "重大",
                "regulation_basis": ["《建筑法》第二十八条", "《建设工程质量管理条例》第七十八条"],
                "handling": "责令改正，没收违法所得；对施工单位处工程合同价款百分之五以上百分之十以下的罚款",
            },
            {
                "id": "FA022",
                "category": "fixed_assets",
                "sub_category": "项目建设管理",
                "name": "擅自修改建设工程勘察、设计文件或未按照设计图纸和技术标准施工",
                "keywords": ["擅自修改", "偷工减料", "不合格材料", "未按图施工"],
                "description": "施工单位违反相关规定，在施工中偷工减料；使用不合格的建筑材料、建筑配件和设备；未按照工程设计图纸或者施工技术标准施工",
                "severity": "重大",
                "regulation_basis": ["《建筑法》第五十八条", "《建设工程质量管理条例》第六十四条"],
                "handling": "责令改正，罚款；情节严重的，责令停业整顿",
            },
            {
                "id": "FA023",
                "category": "fixed_assets",
                "sub_category": "建设征地拆迁和移民",
                "name": "建设单位非法占地",
                "keywords": ["非法占地", "未经批准", "超批准数量", "骗取批准"],
                "description": "建设单位未经批准或者采取欺骗手段骗取批准，非法占用土地；超过批准的数量占用土地",
                "severity": "重大",
                "regulation_basis": ["《土地管理法》第七十七条", "《土地管理法实施条例》"],
                "handling": "责令退还非法占用的土地，限期拆除地上建筑物，没收地上建筑物，罚款",
            },
            {
                "id": "FA024",
                "category": "fixed_assets",
                "sub_category": "建设征地拆迁和移民",
                "name": "违规改变项目容积率",
                "keywords": ["容积率", "改变容积率", "土地出让金"],
                "description": "擅自改变容积率标准；违规办理容积率调整许可；容积率变更后未按规定征缴（补缴）土地出让金",
                "severity": "重要",
                "regulation_basis": ["《城乡规划法》", "《国有土地使用权出让合同》"],
                "handling": "责令改正，补缴土地出让金",
            },
            {
                "id": "FA025",
                "category": "fixed_assets",
                "sub_category": "生态环境保护",
                "name": "环境影响评价工作违反相关规定",
                "keywords": ["环评", "环境影响评价", "未批先建"],
                "description": "建设单位未按规定重新报批或者报请重新审核环境影响报告书、报告表，擅自开工建设",
                "severity": "重大",
                "regulation_basis": ["《环境影响评价法》第三十一条"],
                "handling": "责令停止建设，罚款；对责任人给予处分",
            },
            {
                "id": "FA026",
                "category": "fixed_assets",
                "sub_category": "生态环境保护",
                "name": "环境保护等相关设施未与主体工程同时投入生产或者运行",
                "keywords": ["环保设施", "三同时", "同时投入生产"],
                "description": "环境保护设施未与主体工程同时投入生产或者运行；水污染防治设施未建成、未经验收或者验收不合格，主体工程即投入生产或者使用",
                "severity": "重大",
                "regulation_basis": ["《环境保护法》第四十一条", "《建设项目环境保护管理条例》"],
                "handling": "责令停止生产或者使用，罚款",
            },
            # ========== 预算执行审计 ==========
            {
                "id": "BE001",
                "category": "budget_execution",
                "sub_category": "预算管理",
                "name": "超预算支出",
                "keywords": ["超预算", "无预算", "预算调整"],
                "description": "在未办理预算调整审批手续的情况下，超出预算安排支出",
                "severity": "重要",
                "regulation_basis": ["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                "handling": "核减相关经费；完善预算调整程序",
            },
            {
                "id": "BE002",
                "category": "budget_execution",
                "sub_category": "收入管理",
                "name": "截留隐瞒收入",
                "keywords": ["截留收入", "坐收坐支", "私设小金库", "隐瞒收入"],
                "description": "将应纳入单位预算管理的收入截留、隐匿或设立账外账",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》第四条"],
                "handling": "收缴隐瞒收入；追究相关责任人责任；对单位处以罚款",
            },
            {
                "id": "BE003",
                "category": "budget_execution",
                "sub_category": "支出管理",
                "name": "虚列支出套取资金",
                "keywords": ["虚列支出", "套取资金", "虚报冒领"],
                "description": "通过虚构业务、伪造凭证等方式套取财政资金",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条"],
                "handling": "追回违规资金，收缴财政；对相关责任人给予行政处分",
            },
            {
                "id": "BE004",
                "category": "budget_execution",
                "sub_category": "资产管理",
                "name": "资产账实不符",
                "keywords": ["账实不符", "资产未入账", "资产盘亏"],
                "description": "资产未纳入财务账核算，或资产实际数量与账面不符",
                "severity": "重要",
                "regulation_basis": ["《行政事业单位国有资产管理条例》"],
                "handling": "补记资产入账；调整账务",
            },
            {
                "id": "BE005",
                "category": "budget_execution",
                "sub_category": "资产管理",
                "name": "资产闲置浪费",
                "keywords": ["资产闲置", "闲置浪费", "使用效率低"],
                "description": "国有资产长期闲置未发挥作用，或配置超标造成浪费",
                "severity": "一般",
                "regulation_basis": ["《行政事业单位国有资产管理条例》"],
                "handling": "调剂使用闲置资产；按规定处置超标资产",
            },
            {
                "id": "BE006",
                "category": "budget_execution",
                "sub_category": "政府采购",
                "name": "规避招标",
                "keywords": ["未招标", "拆分项目", "规避招标", "单一来源采购不合规"],
                "description": "将应公开招标的项目拆分或采用其他方式规避招标",
                "severity": "重大",
                "regulation_basis": ["《政府采购法》第七条", "《招标投标法》第三条"],
                "handling": "纠正采购方式；对相关责任人进行处理；纳入不良行为记录",
            },
            {
                "id": "BE007",
                "category": "budget_execution",
                "sub_category": "政府采购",
                "name": "围标串标",
                "keywords": ["围标", "串标", "陪标"],
                "description": "投标企业之间相互串通，抬高或压低报价，损害招标人利益",
                "severity": "重大",
                "regulation_basis": ["《招标投标法》第三十二条", "《政府采购法》第七十七条"],
                "handling": "取消中标资格；没收投标保证金；处以罚款；追究刑事责任",
            },
            {
                "id": "BE008",
                "category": "budget_execution",
                "sub_category": "违反八项规定",
                "name": "违规发放津补贴",
                "keywords": ["违规发放津补贴", "乱发奖金", "违规发放福利"],
                "description": "违反规定擅自发放津补贴、奖金或福利",
                "severity": "重大",
                "regulation_basis": ["《中央八项规定精神及实施细则》"],
                "handling": "清退违规发放资金；对相关责任人给予党纪政务处分",
            },
            {
                "id": "BE009",
                "category": "budget_execution",
                "sub_category": "违反八项规定",
                "name": "违规公款吃喝",
                "keywords": ["违规吃喝", "超标准接待", "公款宴请"],
                "description": "违反公务接待规定，超标准接待或公款吃喝",
                "severity": "重要",
                "regulation_basis": [
                    "《中央八项规定精神及实施细则》",
                    "《党政机关国内公务接待管理规定》",
                ],
                "handling": "追回相关费用；对相关责任人给予党纪政务处分",
            },
            {
                "id": "BE010",
                "category": "budget_execution",
                "sub_category": "违反八项规定",
                "name": "违规公款旅游",
                "keywords": ["公款旅游", "变相旅游", "借培训名义旅游"],
                "description": "借考察、学习、培训等名义变相公款旅游",
                "severity": "重要",
                "regulation_basis": ["《中央八项规定精神及实施细则》"],
                "handling": "追回相关费用；对相关责任人给予党纪政务处分",
            },
            # ========== 资源环境审计 ==========
            {
                "id": "RE001",
                "category": "resource_env",
                "sub_category": "土地资源管理",
                "name": "非法占地",
                "keywords": ["非法占地", "未经批准", "超批准数量"],
                "description": "建设单位未经批准或者采取欺骗手段骗取批准，非法占用土地",
                "severity": "重大",
                "regulation_basis": ["《土地管理法》第七十七条", "《土地管理法实施条例》"],
                "handling": "责令退还非法占用的土地；没收地上建筑物；罚款",
            },
            {
                "id": "RE002",
                "category": "resource_env",
                "sub_category": "土地资源管理",
                "name": "违规用地",
                "keywords": ["改变土地用途", "临时用地", "占补平衡"],
                "description": "建设单位未经批准改变土地建设用途；未履行占补平衡规定；临时用地到期不归还",
                "severity": "重要",
                "regulation_basis": ["《土地管理法》", "《土地管理法实施条例》"],
                "handling": "责令改正，补缴土地出让金",
            },
            {
                "id": "RE003",
                "category": "resource_env",
                "sub_category": "环境保护",
                "name": "环境影响评价违规",
                "keywords": ["未批先建", "环评违规", "擅自开工"],
                "description": "建设单位未按规定重新报批或者报请重新审核环境影响报告书、报告表，擅自开工建设",
                "severity": "重大",
                "regulation_basis": ["《环境影响评价法》第三十一条"],
                "handling": "责令停止建设，罚款；对责任人给予处分",
            },
            {
                "id": "RE004",
                "category": "resource_env",
                "sub_category": "环境保护",
                "name": "违反饮用水水源保护相关规定",
                "keywords": ["饮用水水源", "排污口", "一级保护区", "二级保护区"],
                "description": "在饮用水水源区内设置排污口；未经批准新建、改建或扩大排污口",
                "severity": "重大",
                "regulation_basis": ["《水污染防治法》", "《饮用水水源保护区污染防治管理规定》"],
                "handling": "责令关闭，罚款",
            },
            {
                "id": "RE005",
                "category": "resource_env",
                "sub_category": "污染防治",
                "name": "水污染防治设施违规",
                "keywords": ["水污染防治设施", "工艺设备", "超标排放"],
                "description": "建设项目水污染防治设施中存在国家明令禁止使用的严重污染水环境的工艺和设备",
                "severity": "重大",
                "regulation_basis": ["《水污染防治法》第八十三条"],
                "handling": "责令改正，罚款；责令停业、关闭",
            },
            {
                "id": "RE006",
                "category": "resource_env",
                "sub_category": "生态环境保护",
                "name": "在自然保护区内违规建设项目",
                "keywords": ["自然保护区", "核心区", "缓冲区", "实验区"],
                "description": "在自然保护区的核心区和缓冲区内建设生产设施；在实验区违规建设污染环境、破坏资源或者景观的生产设施",
                "severity": "重大",
                "regulation_basis": ["《自然保护区条例》第三十二条"],
                "handling": "责令停止建设，罚款；恢复原状",
            },
            {
                "id": "RE007",
                "category": "resource_env",
                "sub_category": "生态环境保护",
                "name": "建设项目水土保持方案违规",
                "keywords": ["水土保持", "水土保持方案", "水土流失"],
                "description": "水土保持方案未编制或未经批准而开工建设项目；水土保持设施未经验收或者验收不合格而投产使用",
                "severity": "重要",
                "regulation_basis": ["《水土保持法》", "《水土保持法实施条例》"],
                "handling": "责令停止生产或者运行，罚款",
            },
            # ========== 社保资金审计 ==========
            {
                "id": "SS001",
                "category": "social_security",
                "sub_category": "社会保险基金管理",
                "name": "骗取社保基金",
                "keywords": ["骗取", "社保基金", "欺诈", "虚构"],
                "description": "通过虚构事实、伪造材料等方式骗取社会保险基金",
                "severity": "重大",
                "regulation_basis": ["《社会保险法》第八十七条", "《刑法》"],
                "handling": "责令退回骗取的社会保险金；罚款；追究刑事责任",
            },
            {
                "id": "SS002",
                "category": "social_security",
                "sub_category": "社会保险基金管理",
                "name": "违规使用社保基金",
                "keywords": ["违规使用", "挪用", "侵占"],
                "description": "违规使用社会保险基金，用于平衡财政预算或其他用途",
                "severity": "重大",
                "regulation_basis": ["《社会保险法》第六十四条", "《财政违法行为处罚处分条例》"],
                "handling": "追回违规资金，对责任人给予处分",
            },
            {
                "id": "SS003",
                "category": "social_security",
                "sub_category": "社会保险待遇",
                "name": "违规发放社保待遇",
                "keywords": ["违规发放", "重复领取", "死亡后继续领取"],
                "description": "向不符合条件的人员发放社会保险待遇；重复领取社会保险待遇；参保人员死亡后继续领取社会保险待遇",
                "severity": "重要",
                "regulation_basis": ["《社会保险法》", "《社会保险基金监督举报工作管理办法》"],
                "handling": "追回违规发放的待遇",
            },
            # ========== 乡村振兴审计 ==========
            {
                "id": "RV001",
                "category": "rural_village",
                "sub_category": "政策落实",
                "name": "乡村振兴政策落实不到位",
                "keywords": ["政策落实", "乡村振兴", "目标任务"],
                "description": "未按要求完成乡村振兴目标任务；政策措施执行不到位",
                "severity": "重要",
                "regulation_basis": ["《乡村振兴战略规划(2018-2022年)》"],
                "handling": "责令改正，对责任人给予处分",
            },
            {
                "id": "RV002",
                "category": "rural_village",
                "sub_category": "资金管理",
                "name": "套取骗取惠农资金",
                "keywords": ["套取", "骗取", "惠农资金", "扶贫资金", "虚报冒领"],
                "description": "通过编制虚假材料、虚构项目等方式套取骗取惠农资金、扶贫资金",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》", "《扶贫资金管理办法》"],
                "handling": "追回违规资金，收缴财政；追究责任人责任",
            },
            {
                "id": "RV003",
                "category": "rural_village",
                "sub_category": "资金管理",
                "name": "截留挪用惠农资金",
                "keywords": ["截留", "挪用", "惠农资金"],
                "description": "截留、挪用惠农资金用于其他支出",
                "severity": "重大",
                "regulation_basis": ["《财政违法行为处罚处分条例》"],
                "handling": "追回被截留、挪用的资金",
            },
            {
                "id": "RV004",
                "category": "rural_village",
                "sub_category": "项目实施",
                "name": "扶贫项目实施不规范",
                "keywords": ["扶贫项目", "项目实施", "未招标"],
                "description": "扶贫项目未按规定招标；项目未按计划实施；项目验收不规范",
                "severity": "重要",
                "regulation_basis": ["《政府采购法》", "《招标投标法》", "《扶贫项目管理办法》"],
                "handling": "责令改正，罚款",
            },
            # ========== 教科文卫审计 ==========
            {
                "id": "EC001",
                "category": "education_culture",
                "sub_category": "教育经费管理",
                "name": "教育经费违规使用",
                "keywords": ["教育经费", "违规使用", "挤占挪用"],
                "description": "挤占、挪用教育经费用于其他支出；教育经费未按规定使用",
                "severity": "重要",
                "regulation_basis": ["《教育法》", "《教育经费管理暂行办法》"],
                "handling": "追回违规资金，责令改正",
            },
            {
                "id": "EC002",
                "category": "education_culture",
                "sub_category": "收费管理",
                "name": "违规收费",
                "keywords": ["违规收费", "自立项目收费", "超标准收费"],
                "description": "违反规定自立项目收费或超标准收费",
                "severity": "重要",
                "regulation_basis": ["《教育收费管理暂行办法》", "《价格法》"],
                "handling": "责令停止违规行为，退还违规收取的费用",
            },
            # ========== 财政预决算及债务审计 ==========
            {
                "id": "FD001",
                "category": "fiscal_debt",
                "sub_category": "预算管理",
                "name": "预算编制不规范",
                "keywords": ["预算编制", "不规范", "细化"],
                "description": "预算编制不完整、不细化；未将政府性基金预算和国有资本经营预算纳入预算管理",
                "severity": "重要",
                "regulation_basis": ["《预算法》"],
                "handling": "责令改正",
            },
            {
                "id": "FD002",
                "category": "fiscal_debt",
                "sub_category": "财政收入",
                "name": "财政收入违规",
                "keywords": ["财政收入", "违规", "空转"],
                "description": "采取空转等方式虚增财政收入；违规减免或缓征财政收入",
                "severity": "重大",
                "regulation_basis": ["《预算法》,《财政违法行为处罚处分条例》"],
                "handling": "责令改正，追回违规资金",
            },
            {
                "id": "FD003",
                "category": "fiscal_debt",
                "sub_category": "财政支出",
                "name": "财政支出违规",
                "keywords": ["财政支出", "违规", "虚列支出"],
                "description": "虚列财政支出；违反规定拨付财政资金",
                "severity": "重要",
                "regulation_basis": ["《预算法》,《财政违法行为处罚处分条例》"],
                "handling": "责令改正，追回违规资金",
            },
            {
                "id": "FD004",
                "category": "fiscal_debt",
                "sub_category": "债务管理",
                "name": "违规举债",
                "keywords": ["违规举债", "政府性债务", "变相举债", "隐性债务"],
                "description": "政府部门以文件、会议纪要等形式违规举债，或通过变相方式举债形成隐性债务",
                "severity": "重大",
                "regulation_basis": ["《预算法》,《地方政府隐性债务问责办法》"],
                "handling": "责令改正；对责任人给予处分，追究问责",
            },
            {
                "id": "FD005",
                "category": "fiscal_debt",
                "sub_category": "债务管理",
                "name": "违规担保",
                "keywords": ["违规担保", "承诺函", "担保函"],
                "description": "违法违规为他人提供担保或承诺",
                "severity": "重大",
                "regulation_basis": ["《预算法》,《地方政府隐性债务问责办法》"],
                "handling": "责令改正，对责任人给予处分",
            },
            # ========== 国外贷援款项目审计 ==========
            {
                "id": "FL001",
                "category": "foreign_aid",
                "sub_category": "项目立项",
                "name": "国外贷援款项目立项违规",
                "keywords": ["国外贷援款", "项目立项", "未经批准"],
                "description": "国外贷援款项目未经批准擅自立项；项目可行性研究不充分",
                "severity": "重要",
                "regulation_basis": ["《国际金融组织和外国政府贷款赠款管理办法》"],
                "handling": "责令改正",
            },
            {
                "id": "FL002",
                "category": "foreign_aid",
                "sub_category": "资金管理",
                "name": "国外贷援款资金违规使用",
                "keywords": ["国外贷援款", "资金使用", "挪用"],
                "description": "挪用国外贷援款资金；资金未按规定用途使用",
                "severity": "重大",
                "regulation_basis": [
                    "《国际金融组织和外国政府贷款赠款管理办法》",
                    "《财政违法行为处罚处分条例》",
                ],
                "handling": "追回违规资金，罚款",
            },
            {
                "id": "FL003",
                "category": "foreign_aid",
                "sub_category": "采购管理",
                "name": "国外贷援款项目采购违规",
                "keywords": ["国外贷援款", "采购", "招标"],
                "description": "国外贷援款项目采购未按规定招标；采购程序不规范",
                "severity": "重要",
                "regulation_basis": ["《招标投标法》", "《政府采购法》"],
                "handling": "责令改正",
            },
        ]

    def search_rules(self, keyword: str = "", category: str = "", severity: str = "") -> List[Dict]:
        """搜索规则"""
        results = []

        for rule in self.rules_db:
            if (
                keyword
                and keyword not in rule.get("name", "")
                and keyword not in rule.get("description", "")
            ):
                continue
            if category and rule.get("category", "") != category:
                continue
            if severity and rule.get("severity", "") != severity:
                continue
            results.append(rule)

        return results

    def get_rule_by_id(self, rule_id: str) -> Optional[Dict]:
        """根据ID获取规则"""
        for rule in self.rules_db:
            if rule.get("id") == rule_id:
                return rule
        return None

    def get_categories(self) -> List[str]:
        """获取所有类别"""
        categories = set()
        for rule in self.rules_db:
            categories.add(rule.get("category", "other"))
        return list(categories)

    def get_rules_by_category(self, category: str) -> List[Dict]:
        """根据类别获取规则"""
        return self.search_rules(category=category)

    def get_all_rules(self) -> List[Dict]:
        """获取所有规则"""
        return self.rules_db

    def match_issue(self, issue_description: str) -> List[Dict]:
        """根据问题描述匹配规则"""
        matched = []
        for rule in self.rules_db:
            keywords = rule.get("keywords", [])
            for kw in keywords:
                if kw in issue_description:
                    matched.append(rule)
                    break
        return matched

    def export_rules(self) -> Dict[str, Any]:
        """导出所有规则"""
        return {
            "total": len(self.rules_db),
            "categories": self.get_categories(),
            "rules": self.rules_db,
        }


audit_rules_database = AuditRulesDatabase()
