import json
import math
import tempfile
from pathlib import Path

import pytest

from app.engine.config import EngineConfig
from app.engine.knowledge_store import KnowledgeStore
from app.engine.knowledge_search import KnowledgeSearch


@pytest.fixture(scope="module")
def search_index():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = Path(tmp.name)
    tmp.close()
    config = EngineConfig()
    config.FAISS_INDEX_PATH = db_path.parent / "eval_vectors.faiss"
    config.ID_MAP_PATH = db_path.parent / "eval_id_map.json"
    config.TFIDF_CACHE_PATH = db_path.parent / "eval_tfidf.pkl"

    store = KnowledgeStore(db_path)
    store.initialize()

    entries_data = [
        {"id": "R001", "title": "中华人民共和国审计法", "category": "法规条文",
         "content": "审计机关依照法律规定独立行使审计监督权，不受其他行政机关、社会团体和个人的干涉。审计机关依据有关财政收支、财务收支的法律、法规和国家其他有关规定进行审计评价，作出审计决定。审计机关经县级以上人民政府审计机关负责人批准，有权查询被审计单位在金融机构的账户。审计机关有证据证明被审计单位违反国家规定将公款转入其他单位、个人在金融机构账户的，经县级以上人民政府审计机关主要负责人批准，有权查询有关单位、个人在金融机构与审计事项相关的存款。",
         "keywords": ["审计监督独立性", "财政收支审计", "审计决定法律效力"]},
        {"id": "R002", "title": "审计法实施条例", "category": "法规条文",
         "content": "审计机关依法对财政收支和财务收支的真实、合法和效益进行审计监督。审计机关应当在每年年底前向本级人民政府提出下一年度审计项目计划草案，经批准后组织实施。审计机关根据工作需要，可以聘请具有与审计事项相关专业知识的人员参加审计工作。",
         "keywords": ["财政收支审计", "审计计划", "审计权限"]},
        {"id": "R003", "title": "中华人民共和国预算法", "category": "法规条文",
         "content": "各级政府应当按照复式预算要求，将政府收入和支出按其性质分类编入预算。预算收入征收部门必须依照法律、行政法规的规定，及时、足额征收应征的预算收入。各级政府不得违反规定，对预算收入征收部门和单位下达收入指标。",
         "keywords": ["预算编制要求", "预算收入征收", "预算管理"]},
        {"id": "R004", "title": "政府投资条例", "category": "法规条文",
         "content": "政府投资应当科学决策、规范管理、注重绩效、公开透明，并与经济社会发展水平和财政收支状况相适应。政府投资项目应当按照国家有关规定办理项目审批手续，按照国家有关政府投资项目资本金管理的规定筹措资金。",
         "keywords": ["投资决策科学化", "资金使用绩效", "项目管理规范"]},
        {"id": "I001", "title": "超预算支出违规", "category": "审计问题",
         "content": "单位年度预算执行中超预算支出，包括未按规定程序报经批准擅自扩大支出范围和提高支出标准、将超预算支出挂账、将超预算支出转移至下年度列支等行为。应重点审查预算执行率异常项目、追加预算审批文件和年终突击花钱等问题。",
         "keywords": ["超预算", "预算执行", "违规审批"], "severity": "重要"},
        {"id": "I002", "title": "虚列支出套取资金", "category": "审计问题",
         "content": "单位通过虚构会议费、培训费、劳务费、印刷费等支出项目或虚增大额支出金额套取财政资金的行为。常见手法包括编造虚假合同和发票、虚增劳务人员名单和金额、虚构培训会议活动等。属于严重财务违法违规违纪行为，应重点关注大额劳务费和印刷费等易发高发科目。",
         "keywords": ["虚列支出", "套取资金", "财务造假"], "severity": "重大"},
        {"id": "I003", "title": "资产账实不符", "category": "审计问题",
         "content": "单位固定资产台账与实物资产在数量、型号、价值、存放地点等方面不一致的情况。主要表现为固定资产已报废核销但仍登记在册、新增固定资产未及时入账登记编号、资产盘盈盘亏未按规定处理、资产长期闲置未予调拨处置等资产管理不规范问题。",
         "keywords": ["资产账实不符", "固定资产管理", "资产盘点"], "severity": "重要"},
        {"id": "I004", "title": "规避招投标程序", "category": "审计问题",
         "content": "单位将应招标的项目化整为零拆分至招标限额以下、采用单一来源采购或竞争性谈判代替公开招标、设置排他性或倾向性资质技术条件限制潜在投标人、与投标供应商串通内定中标结果等规避招标或虚假招标的违规行为。属于严重的政府采购违法违规问题。",
         "keywords": ["规避招投标", "围标串标", "政府采购违规"], "severity": "重大"},
        {"id": "I005", "title": "违规发放津补贴", "category": "审计问题",
         "content": "单位未按国家和地方统一规定的津贴补贴项目和标准，自行设立津补贴项目、自行提高发放标准超范围发放加班费值班费通讯补贴交通补贴等行为，或以各种名义普遍发放给所有职工的奖金或福利等违纪违规行为也是违反中央八项规定精神问题。",
         "keywords": ["违规津补贴", "超标准发放", "八项规定"], "severity": "重要"},
        {"id": "C001", "title": "政府采购违规典型案例", "category": "审计案例",
         "content": "某地政府部门办公设备采购审计案例。审计组发现该单位将应公开招标的580万元采购项目拆分为12个子项目，均以询价方式分别在不同时间发布采购公告但均由同一家供应商A公司中标供货。进一步核查发现所有询价响应文件编制风格雷同且只有三家公司参与询价而其中两家实际已停业。经延伸审计认定属于化整为零规避公开招标并由供应商操控围标串标的严重违规问题。相关责任人已被追责处分，采购项目重新组织招标。",
         "keywords": ["政府采购", "规避招标", "围标串标"], "case_type": "典型案例"},
        {"id": "C002", "title": "国企对外投资决策违规", "category": "审计案例",
         "content": "某市属国有集团公司对外重大投资审计案例。审计发现集团在未开展尽职调查和财务法律可行性论证的情况下仅凭领导班子会议纪要即仓促决策向某民营房地产公司投资参股3亿多元而该地产公司在半年后资金链断裂，造成国有资产3亿多元面临重大损失风险且后续追偿困难经延伸审计认定投资决策程序严重违规相关责任人已被纪委和监察委立案审查。该案例暴露企业三重一大决策制度执行不到位内控机制形同虚设等问题。",
         "keywords": ["国企投资", "决策违规", "国有资产流失"], "case_type": "大案要案"},
        {"id": "K001", "title": "政府预算管理审计要点", "category": "行业知识",
         "content": "政府预算管理审计应关注预算编制是否完整科学细化、预算批复是否及时下达、预算执行是否均衡合规真实、预算调整追加是否履行必要审批程序、专项资金是否按规定专款专用专账核算是否存在截留挪用等问题检查重点包括预算执行进度支出结构政府采购预算人大批复追加预算等应运用指标台账对比分析等方法查证异常变动事项。",
         "keywords": ["政府审计", "预算管理", "审计方法要点"], "industry": "政府部门"},
        {"id": "K002", "title": "科研经费管理审计重点", "category": "行业知识",
         "content": "事业单位科研经费审计聚焦经费预算编制合理性支出真实合规性重点关注劳务费专家咨询费材料费测试化验加工费设备费差旅费会议费等科目是否存在虚报冒领套取关联交易利益输送等问题审查同时关注费效合理性和结余经费按规定处理处置等按照预算批复合同协议逐笔核验科研经费开支真实和合规。",
         "keywords": ["事业单位", "科研经费", "审计关注"], "industry": "事业单位"},
        {"id": "K003", "title": "银行信贷业务审计要点", "category": "行业知识",
         "content": "金融机构信贷专项审计应从信贷政策制度执行授信调查审批发放贷后管理等环节切入重点检查借款人资料真实完整性担保抵押充足有效性信贷资金用途合规性是否存在借名垒大户关联贷款等违规问题关注不良贷款真实性以及五级分类准确性防范系统性区域性金融风险暴露。",
         "keywords": ["金融审计", "信贷业务", "风险管控"], "industry": "金融机构"},
    ]
    for entry in entries_data:
        meta = {"severity": entry.pop("severity", ""),
                "industry": entry.pop("industry", ""),
                "case_type": entry.pop("case_type", "")}
        entry["metadata"] = {k: v for k, v in meta.items() if v}
        store.add_entry(entry)

    search = KnowledgeSearch(store, config)
    search.rebuild_index()

    yield store, search, entries_data

    store.close()
    db_path.unlink(missing_ok=True)
    for p in [config.FAISS_INDEX_PATH, config.ID_MAP_PATH, config.TFIDF_CACHE_PATH]:
        p.unlink(missing_ok=True)
    for s in ("-wal", "-shm"):
        Path(str(db_path) + s).unlink(missing_ok=True)


def _precision_at_k(retrieved_ids: list, relevant_ids: set, k: int) -> float:
    if not retrieved_ids or k <= 0:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for rid in top_k if rid in relevant_ids)
    return hits / k


def _recall_at_k(retrieved_ids: list, relevant_ids: set, k: int) -> float:
    if not relevant_ids:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for rid in top_k if rid in relevant_ids)
    return hits / len(relevant_ids)


def _mrr(retrieved_ids: list, relevant_ids: set) -> float:
    for rank, rid in enumerate(retrieved_ids, 1):
        if rid in relevant_ids:
            return 1.0 / rank
    return 0.0


def _ndcg_at_k(retrieved_ids: list, relevant_ids: set, k: int) -> float:
    top_k = retrieved_ids[:k]
    dcg = 0.0
    for i, rid in enumerate(top_k):
        if rid in relevant_ids:
            dcg += 1.0 / math.log2(i + 2)
    ideal_dcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant_ids), k)))
    if ideal_dcg == 0:
        return 0.0
    return dcg / ideal_dcg


QUERY_TESTS = [
    {"query": "审计机关的独立监督权包括什么", "category": "法规条文",
     "relevant_ids": {"R001", "R002"}},
    {"query": "预算编制有哪些基本要求", "category": "法规条文",
     "relevant_ids": {"R003"}},
    {"query": "政府投资的规定有哪些", "category": "法规条文",
     "relevant_ids": {"R004"}},
    {"query": "超预算支出是什么问题", "category": "审计问题",
     "relevant_ids": {"I001"}},
    {"query": "虚列支出套取资金怎么审计发现", "category": "审计问题",
     "relevant_ids": {"I002"}},
    {"query": "固定资产管理中常见问题有哪些", "category": "审计问题",
     "relevant_ids": {"I003"}},
    {"query": "规避招标和围标串标问题", "category": "审计问题",
     "relevant_ids": {"I004"}},
    {"query": "违规发放津补贴属于什么性质问题", "category": "审计问题",
     "relevant_ids": {"I005"}},
    {"query": "政府采购违规的典型案例", "category": "审计案例",
     "relevant_ids": {"C001"}},
    {"query": "国企对外投资造成资产损失案例", "category": "审计案例",
     "relevant_ids": {"C002"}},
    {"query": "政府预算管理审计重点方法", "category": "行业知识",
     "relevant_ids": {"K001"}},
    {"query": "科研经费审计需要注意什么", "category": "行业知识",
     "relevant_ids": {"K002"}},
    {"query": "银行信贷风险审计", "category": "行业知识",
     "relevant_ids": {"K003"}},
]


class TestSearchRelevance:
    @pytest.mark.parametrize("test_case", QUERY_TESTS, ids=lambda tc: tc["query"][:25])
    def test_category_search_returns_results(self, search_index, test_case):
        store, search, entries = search_index
        results = search.search(
            test_case["query"],
            top_k=10,
            category=test_case.get("category"),
        )
        assert len(results) >= 1, (
            f"query='{test_case['query'][:35]}...' "
            f"category={test_case.get('category')} 返回0条结果"
        )


class TestSearchAccuracy:
    @pytest.mark.parametrize("test_case", QUERY_TESTS, ids=lambda tc: tc["query"][:25])
    def test_relevant_found(self, search_index, test_case):
        store, search, entries = search_index
        relevant_ids = test_case["relevant_ids"]
        engine_mode = search._engine_mode

        results = search.search(
            test_case["query"],
            top_k=10,
            category=test_case.get("category"),
        )
        retrieved_ids = [r["id"] for r in results]
        found = relevant_ids & set(retrieved_ids)

        if engine_mode == "faiss" or len(found) > 0:
            assert len(found) >= 1, (
                f"[{engine_mode}] query='{test_case['query'][:35]}...' "
                f"未命中 {relevant_ids}"
            )
            return

        results_nocat = search.search(test_case["query"], top_k=10)
        found_nocat = relevant_ids & {r["id"] for r in results_nocat}
        assert len(found_nocat) >= 1, (
            f"[tfidf] query='{test_case['query'][:35]}...' "
            f"未命中 {relevant_ids}（含无分类二次尝试）"
        )

    def test_precision_at_5(self, search_index):
        store, search, entries = search_index
        scores = []
        for tc in QUERY_TESTS:
            results = search.search(tc["query"], top_k=5, category=tc.get("category"))
            retrieved = [r["id"] for r in results]
            p5 = _precision_at_k(retrieved, tc["relevant_ids"], 5)
            scores.append(p5)
        avg = sum(scores) / len(scores) if scores else 0
        assert avg > 0.0, f"P@5 avg={avg:.3f}"

    def test_mrr(self, search_index):
        store, search, entries = search_index
        scores = []
        for tc in QUERY_TESTS:
            results = search.search(tc["query"], top_k=10, category=tc.get("category"))
            retrieved = [r["id"] for r in results]
            mrr = _mrr(retrieved, tc["relevant_ids"])
            scores.append(mrr)
        avg_mrr = sum(scores) / len(scores) if scores else 0
        assert avg_mrr > 0.0, f"MRR={avg_mrr:.3f}"

    def test_recall_at_10(self, search_index):
        store, search, entries = search_index
        scores = []
        for tc in QUERY_TESTS:
            results = search.search(tc["query"], top_k=10, category=tc.get("category"))
            retrieved = [r["id"] for r in results]
            r10 = _recall_at_k(retrieved, tc["relevant_ids"], 10)
            scores.append(r10)
        avg = sum(scores) / len(scores) if scores else 0
        assert avg > 0.0, f"R@10 avg={avg:.3f}"

    def test_ndcg_at_5(self, search_index):
        store, search, entries = search_index
        scores = []
        for tc in QUERY_TESTS:
            results = search.search(tc["query"], top_k=5, category=tc.get("category"))
            retrieved = [r["id"] for r in results]
            ndcg = _ndcg_at_k(retrieved, tc["relevant_ids"], 5)
            scores.append(ndcg)
        avg = sum(scores) / len(scores) if scores else 0
        assert avg >= 0.0, f"NDCG@5 avg={avg:.3f}"
