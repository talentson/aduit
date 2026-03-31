# 审计系统统一升级实施计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 统一审计系统前端页面，整合后端AI服务（LLM、知识库、知识图谱、AuditWen），提升用户交互体验和审计发现能力。

**Architecture:** 采用六层架构（Experience、Orchestration、Intelligence、Knowledge Access、Governance、Operations），前端统一为单页工作区，后端实现依赖注入和服务解耦，AI层采用GraphRAG模式增强知识检索。

**Tech Stack:** React 18 + TypeScript + Ant Design 5 + Zustand（前端），FastAPI + SQLAlchemy + Neo4j（后端），Ollama + Qwen/AuditWen + GraphRAG（AI）

---

## Chunk 1: 前端统一工作区

### Task 1.1: 创建统一布局组件

**Files:**
- Create: `frontend/src/components/layout/UnifiedWorkspace.tsx`
- Create: `frontend/src/components/layout/LeftSidebar.tsx`
- Create: `frontend/src/components/layout/MainContent.tsx`
- Create: `frontend/src/components/layout/RightAIPanel.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: 创建UnifiedWorkspace主布局**

```tsx
// frontend/src/components/layout/UnifiedWorkspace.tsx
import React, { useState } from 'react';
import { Layout } from 'antd';
import LeftSidebar from './LeftSidebar';
import MainContent from './MainContent';
import RightAIPanel from './RightAIPanel';

const UnifiedWorkspace: React.FC = () => {
  const [activeModule, setActiveModule] = useState('dashboard');
  const [aiPanelVisible, setAiPanelVisible] = useState(true);

  return (
    <Layout style={{ height: '100vh' }}>
      <LeftSidebar 
        activeModule={activeModule} 
        onModuleChange={setActiveModule} 
      />
      <MainContent activeModule={activeModule} />
      <RightAIPanel 
        visible={aiPanelVisible} 
        onToggle={() => setAiPanelVisible(!aiPanelVisible)} 
      />
    </Layout>
  );
};

export default UnifiedWorkspace;
```

- [ ] **Step 2: 创建LeftSidebar导航组件**

```tsx
// frontend/src/components/layout/LeftSidebar.tsx
import React from 'react';
import { Layout, Menu } from 'antd';
import {
  DashboardOutlined,
  AuditOutlined,
  BookOutlined,
  RobotOutlined,
  SettingOutlined,
} from '@ant-design/icons';

const { Sider } = Layout;

interface LeftSidebarProps {
  activeModule: string;
  onModuleChange: (module: string) => void;
}

const menuItems = [
  { key: 'dashboard', icon: <DashboardOutlined />, label: '仪表盘' },
  { key: 'audit', icon: <AuditOutlined />, label: '审计项目' },
  { key: 'knowledge', icon: <BookOutlined />, label: '知识中心' },
  { key: 'ai-assistant', icon: <RobotOutlined />, label: 'AI助手' },
  { key: 'settings', icon: <SettingOutlined />, label: '设置' },
];

const LeftSidebar: React.FC<LeftSidebarProps> = ({ activeModule, onModuleChange }) => {
  return (
    <Sider width={200} theme="dark">
      <div style={{ height: 64, padding: 16, color: '#fff', fontWeight: 'bold' }}>
        审计工作平台
      </div>
      <Menu
        theme="dark"
        mode="inline"
        selectedKeys={[activeModule]}
        items={menuItems}
        onClick={({ key }) => onModuleChange(key)}
      />
    </Sider>
  );
};

export default LeftSidebar;
```

- [ ] **Step 3: 创建MainContent动态内容区**

```tsx
// frontend/src/components/layout/MainContent.tsx
import React from 'react';
import { Layout } from 'antd';
import Dashboard from '../../pages/Dashboard';
import AuditWorkspace from '../../pages/AuditWorkspace';
import KnowledgeHub from '../../pages/KnowledgeHub';
import AIAssistantMain from '../../pages/AIAssistantMain';
import Settings from '../../pages/Settings';

const { Content } = Layout;

interface MainContentProps {
  activeModule: string;
}

const moduleComponents: Record<string, React.FC> = {
  dashboard: Dashboard,
  audit: AuditWorkspace,
  knowledge: KnowledgeHub,
  'ai-assistant': AIAssistantMain,
  settings: Settings,
};

const MainContent: React.FC<MainContentProps> = ({ activeModule }) => {
  const Component = moduleComponents[activeModule] || Dashboard;

  return (
    <Content style={{ padding: 24, overflow: 'auto' }}>
      <Component />
    </Content>
  );
};

export default MainContent;
```

- [ ] **Step 4: 创建RightAIPanel可折叠AI面板**

```tsx
// frontend/src/components/layout/RightAIPanel.tsx
import React, { useState } from 'react';
import { Layout, Input, Button, List, Avatar, Typography } from 'antd';
import { SendOutlined, RobotOutlined, UserOutlined } from '@ant-design/icons';

const { Sider } = Layout;
const { Text } = Typography;

interface RightAIPanelProps {
  visible: boolean;
  onToggle: () => void;
}

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

const RightAIPanel: React.FC<RightAIPanelProps> = ({ visible, onToggle }) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');

  const handleSend = () => {
    if (!input.trim()) return;
    setMessages([...messages, { role: 'user', content: input }]);
    // TODO: 调用AI服务
    setInput('');
  };

  return (
    <Sider
      width={visible ? 350 : 0}
      theme="light"
      style={{ borderLeft: '1px solid #f0f0f0', transition: 'width 0.2s' }}
    >
      {visible && (
        <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
          <div style={{ padding: 16, borderBottom: '1px solid #f0f0f0', fontWeight: 'bold' }}>
            AI审计助手
            <Button size="small" onClick={onToggle} style={{ float: 'right' }}>
              收起
            </Button>
          </div>
          <List
            style={{ flex: 1, overflow: 'auto', padding: 16 }}
            dataSource={messages}
            renderItem={(msg) => (
              <List.Item>
                <List.Item.Meta
                  avatar={<Avatar icon={msg.role === 'user' ? <UserOutlined /> : <RobotOutlined />} />}
                  title={msg.role === 'user' ? '您' : 'AI助手'}
                  description={<Text>{msg.content}</Text>}
                />
              </List.Item>
            )}
          />
          <div style={{ padding: 16, borderTop: '1px solid #f0f0f0' }}>
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onPressEnter={handleSend}
              placeholder="输入审计问题..."
              suffix={
                <Button type="primary" icon={<SendOutlined />} onClick={handleSend} />
              }
            />
          </div>
        </div>
      )}
    </Sider>
  );
};

export default RightAIPanel;
```

- [ ] **Step 5: 更新App.tsx使用统一布局**

- [ ] **Step 6: 运行前端验证布局**

```bash
cd frontend && npm run dev
```

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/layout/
git commit -m "feat: add unified workspace layout components"
```

### Task 1.2: 合并知识管理页面

**Files:**
- Create: `frontend/src/pages/KnowledgeHub.tsx`
- Delete: `frontend/src/pages/Knowledge.tsx` (功能合并)
- Delete: `frontend/src/pages/KnowledgeCenter.tsx` (功能合并)

- [ ] **Step 1: 创建KnowledgeHub统一知识中心**

```tsx
// frontend/src/pages/KnowledgeHub.tsx
import React, { useState } from 'react';
import { Tabs, Card } from 'antd';
import { BookOutlined, ApartmentOutlined, FileTextOutlined } from '@ant-design/icons';
import KnowledgeBase from '../components/knowledge/KnowledgeBase';
import KnowledgeGraph from '../components/knowledge/KnowledgeGraph';
import DocumentManager from '../components/knowledge/DocumentManager';

const KnowledgeHub: React.FC = () => {
  const items = [
    {
      key: 'base',
      label: <span><BookOutlined /> 知识库</span>,
      children: <KnowledgeBase />,
    },
    {
      key: 'graph',
      label: <span><ApartmentOutlined /> 知识图谱</span>,
      children: <KnowledgeGraph />,
    },
    {
      key: 'documents',
      label: <span><FileTextOutlined /> 文档管理</span>,
      children: <DocumentManager />,
    },
  ];

  return (
    <Card title="知识中心" style={{ height: '100%' }}>
      <Tabs items={items} />
    </Card>
  );
};

export default KnowledgeHub;
```

- [ ] **Step 2: 提取Knowledge页面的知识库功能到KnowledgeBase组件**

- [ ] **Step 3: 提取KnowledgeCenter页面的图谱功能到KnowledgeGraph组件**

- [ ] **Step 4: 创建DocumentManager组件整合文档管理**

- [ ] **Step 5: 更新路由配置**

- [ ] **Step 6: 测试知识中心功能**

- [ ] **Step 7: Commit**

```bash
git add frontend/src/pages/KnowledgeHub.tsx frontend/src/components/knowledge/
git rm frontend/src/pages/Knowledge.tsx frontend/src/pages/KnowledgeCenter.tsx
git commit -m "feat: merge knowledge pages into unified KnowledgeHub"
```

### Task 1.3: 合并审计相关页面

**Files:**
- Create: `frontend/src/pages/AuditWorkspace.tsx`
- Create: `frontend/src/components/audit/AuditProjects.tsx`
- Create: `frontend/src/components/audit/WorkingPapers.tsx`
- Create: `frontend/src/components/audit/Forensics.tsx`
- Create: `frontend/src/components/audit/DataCollection.tsx`
- Delete: `frontend/src/pages/Audit.tsx`
- Delete: `frontend/src/pages/WorkingPaper.tsx`
- Delete: `frontend/src/pages/Forensics.tsx`
- Delete: `frontend/src/pages/DataCollection.tsx`

- [ ] **Step 1: 创建AuditWorkspace统一审计工作区**

```tsx
// frontend/src/pages/AuditWorkspace.tsx
import React from 'react';
import { Tabs, Card } from 'antd';
import {
  AuditOutlined,
  FileTextOutlined,
  SearchOutlined,
  DatabaseOutlined,
} from '@ant-design/icons';
import AuditProjects from '../components/audit/AuditProjects';
import WorkingPapers from '../components/audit/WorkingPapers';
import Forensics from '../components/audit/Forensics';
import DataCollection from '../components/audit/DataCollection';

const AuditWorkspace: React.FC = () => {
  const items = [
    {
      key: 'projects',
      label: <span><AuditOutlined /> 审计项目</span>,
      children: <AuditProjects />,
    },
    {
      key: 'papers',
      label: <span><FileTextOutlined /> 审计底稿</span>,
      children: <WorkingPapers />,
    },
    {
      key: 'forensics',
      label: <span><SearchOutlined /> 取证分析</span>,
      children: <Forensics />,
    },
    {
      key: 'data',
      label: <span><DatabaseOutlined /> 数据采集</span>,
      children: <DataCollection />,
    },
  ];

  return (
    <Card title="审计工作区" style={{ height: '100%' }}>
      <Tabs items={items} />
    </Card>
  );
};

export default AuditWorkspace;
```

- [ ] **Step 2: 提取Audit页面功能到AuditProjects组件**

- [ ] **Step 3: 提取WorkingPaper页面功能到WorkingPapers组件**

- [ ] **Step 4: 提取Forensics页面功能到Forensics组件**

- [ ] **Step 5: 提取DataCollection页面功能到DataCollection组件**

- [ ] **Step 6: 更新路由配置，移除旧页面路由**

- [ ] **Step 7: Commit**

```bash
git add frontend/src/pages/AuditWorkspace.tsx frontend/src/components/audit/
git rm frontend/src/pages/Audit.tsx frontend/src/pages/WorkingPaper.tsx frontend/src/pages/Forensics.tsx frontend/src/pages/DataCollection.tsx
git commit -m "feat: merge audit pages into unified AuditWorkspace"
```

---

## Chunk 2: 后端服务整合

### Task 2.1: 实现依赖注入容器

**Files:**
- Modify: `app/core/container.py`
- Create: `app/core/registry.py`
- Create: `app/services/interfaces/base.py`

- [ ] **Step 1: 增强container.py支持服务生命周期管理**

- [ ] **Step 2: 创建服务注册表registry.py**

- [ ] **Step 3: 定义服务接口基类**

- [ ] **Step 4: 编写容器单元测试**

- [ ] **Step 5: Commit**

### Task 2.2: 创建UnifiedLLMService

**Files:**
- Create: `app/services/unified_llm_service.py`
- Modify: `app/services/llm_service.py`

- [ ] **Step 1: 设计UnifiedLLMService接口**

```python
# app/services/unified_llm_service.py
from typing import List, Dict, Any, Optional
from app.services.interfaces.llm_service import LLMServiceInterface

class UnifiedLLMService(LLMServiceInterface):
    """统一LLM服务，管理多个模型提供商"""
    
    def __init__(self):
        self.providers = {}
        self.default_provider = None
    
    def register_provider(self, name: str, provider: LLMServiceInterface):
        """注册LLM提供商"""
        self.providers[name] = provider
    
    def set_default(self, name: str):
        """设置默认提供商"""
        self.default_provider = name
    
    async def chat(self, messages: List[Dict], provider: Optional[str] = None, **kwargs) -> str:
        """统一对话接口"""
        provider_name = provider or self.default_provider
        if provider_name not in self.providers:
            raise ValueError(f"Provider {provider_name} not registered")
        return await self.providers[provider_name].chat(messages, **kwargs)
    
    async def stream_chat(self, messages: List[Dict], provider: Optional[str] = None, **kwargs):
        """统一流式对话接口"""
        provider_name = provider or self.default_provider
        if provider_name not in self.providers:
            raise ValueError(f"Provider {provider_name} not registered")
        return await self.providers[provider_name].stream_chat(messages, **kwargs)
```

- [ ] **Step 2: 整合OpenAI、Qwen、AuditWen提供商**

- [ ] **Step 3: 实现模型健康检查和自动切换**

- [ ] **Step 4: 编写UnifiedLLMService单元测试**

- [ ] **Step 5: Commit**

### Task 2.3: 创建UnifiedKnowledgeService

**Files:**
- Create: `app/services/unified_knowledge_service.py`
- Modify: `app/services/knowledge_base.py`
- Modify: `app/services/knowledge_graph.py`

- [ ] **Step 1: 设计UnifiedKnowledgeService接口**

```python
# app/services/unified_knowledge_service.py
from typing import List, Dict, Any, Optional

class UnifiedKnowledgeService:
    """统一知识服务，整合知识库、知识图谱和RAG"""
    
    def __init__(self, knowledge_base, knowledge_graph, vector_store):
        self.knowledge_base = knowledge_base
        self.knowledge_graph = knowledge_graph
        self.vector_store = vector_store
    
    async def search(self, query: str, search_type: str = "hybrid", **kwargs) -> List[Dict]:
        """统一搜索接口"""
        if search_type == "vector":
            return await self._vector_search(query, **kwargs)
        elif search_type == "graph":
            return await self._graph_search(query, **kwargs)
        elif search_type == "hybrid":
            return await self._hybrid_search(query, **kwargs)
    
    async def _vector_search(self, query: str, top_k: int = 10) -> List[Dict]:
        """向量检索"""
        embedding = await self.vector_store.embed(query)
        results = await self.vector_store.search(embedding, top_k)
        return results
    
    async def _graph_search(self, query: str) -> List[Dict]:
        """知识图谱检索"""
        entities = await self.knowledge_graph.extract_entities(query)
        results = await self.knowledge_graph.query_related(entities)
        return results
    
    async def _hybrid_search(self, query: str, top_k: int = 10) -> List[Dict]:
        """混合检索：向量+图谱"""
        vector_results = await self._vector_search(query, top_k)
        graph_results = await self._graph_search(query)
        return self._merge_results(vector_results, graph_results)
    
    def _merge_results(self, vector_results: List[Dict], graph_results: List[Dict]) -> List[Dict]:
        """合并并排序结果"""
        # 实现结果融合逻辑
        pass
```

- [ ] **Step 2: 整合现有knowledge_base.py和knowledge_graph.py**

- [ ] **Step 3: 实现GraphRAG增强检索**

- [ ] **Step 4: 编写UnifiedKnowledgeService单元测试**

- [ ] **Step 5: Commit**

### Task 2.4: 创建UnifiedAuditService

**Files:**
- Create: `app/services/unified_audit_service.py`
- Modify: `app/services/enhanced_audit_analyzer.py`

- [ ] **Step 1: 设计UnifiedAuditService接口**

```python
# app/services/unified_audit_service.py
from typing import List, Dict, Any, Optional

class UnifiedAuditService:
    """统一审计服务，整合审计分析、文档处理、报告生成"""
    
    def __init__(self, llm_service, knowledge_service, analyzer):
        self.llm = llm_service
        self.knowledge = knowledge_service
        self.analyzer = analyzer
    
    async def analyze_document(self, document: Dict, audit_type: str = "comprehensive") -> Dict:
        """分析审计文档"""
        # 1. 文档预处理
        preprocessed = await self._preprocess(document)
        
        # 2. 知识检索
        relevant_knowledge = await self.knowledge.search(
            preprocessed["summary"],
            search_type="hybrid"
        )
        
        # 3. AI分析
        analysis = await self.analyzer.analyze(
            preprocessed,
            relevant_knowledge,
            audit_type
        )
        
        # 4. 生成审计发现
        findings = await self._generate_findings(analysis)
        
        return {
            "document_id": document["id"],
            "findings": findings,
            "confidence": analysis["confidence"],
            "evidence": relevant_knowledge
        }
    
    async def generate_report(self, project_id: str, report_type: str = "standard") -> Dict:
        """生成审计报告"""
        # 获取项目数据
        project_data = await self._get_project_data(project_id)
        
        # 生成报告
        report = await self.llm.chat([
            {"role": "system", "content": "你是审计报告生成专家"},
            {"role": "user", "content": f"根据以下审计发现生成{report_type}报告：{project_data}"}
        ])
        
        return {"report": report, "project_id": project_id}
    
    async def _preprocess(self, document: Dict) -> Dict:
        """文档预处理"""
        pass
    
    async def _generate_findings(self, analysis: Dict) -> List[Dict]:
        """生成审计发现"""
        pass
    
    async def _get_project_data(self, project_id: str) -> Dict:
        """获取项目数据"""
        pass
```

- [ ] **Step 2: 整合enhanced_audit_analyzer.py**

- [ ] **Step 3: 实现审计提示模板系统**

- [ ] **Step 4: 编写UnifiedAuditService单元测试**

- [ ] **Step 5: Commit**

### Task 2.5: 统一API网关

**Files:**
- Create: `app/api/unified_router.py`
- Modify: `app/api/router.py`

- [ ] **Step 1: 设计统一API路由结构**

```python
# app/api/unified_router.py
from fastapi import APIRouter, Depends
from app.services.unified_llm_service import UnifiedLLMService
from app.services.unified_knowledge_service import UnifiedKnowledgeService
from app.services.unified_audit_service import UnifiedAuditService

router = APIRouter(prefix="/api/v2", tags=["统一服务"])

@router.post("/chat")
async def chat(request: ChatRequest, llm: UnifiedLLMService = Depends()):
    """统一对话接口"""
    response = await llm.chat(request.messages, provider=request.provider)
    return {"response": response}

@router.post("/knowledge/search")
async def search_knowledge(request: SearchRequest, knowledge: UnifiedKnowledgeService = Depends()):
    """统一知识检索"""
    results = await knowledge.search(request.query, request.search_type)
    return {"results": results}

@router.post("/audit/analyze")
async def analyze_document(request: AnalyzeRequest, audit: UnifiedAuditService = Depends()):
    """统一审计分析"""
    result = await audit.analyze_document(request.document, request.audit_type)
    return result

@router.post("/audit/report")
async def generate_report(request: ReportRequest, audit: UnifiedAuditService = Depends()):
    """统一报告生成"""
    report = await audit.generate_report(request.project_id, request.report_type)
    return report
```

- [ ] **Step 2: 更新router.py注册统一路由**

- [ ] **Step 3: 添加请求/响应模型**

- [ ] **Step 4: 编写API集成测试**

- [ ] **Step 5: Commit**

---

## Chunk 3: AI能力增强

### Task 3.1: 实现GraphRAG增强检索

**Files:**
- Create: `app/services/graph_rag_service.py`
- Create: `app/services/graph_builder.py`

- [ ] **Step 1: 设计GraphRAG服务**

```python
# app/services/graph_rag_service.py
from typing import List, Dict, Any

class GraphRAGService:
    """GraphRAG增强检索服务"""
    
    def __init__(self, llm_service, knowledge_graph, vector_store):
        self.llm = llm_service
        self.graph = knowledge_graph
        self.vector_store = vector_store
    
    async def retrieve_and_generate(self, query: str) -> Dict[str, Any]:
        """检索增强生成"""
        # 1. 构建查询图谱
        query_graph = await self._build_query_graph(query)
        
        # 2. 图谱检索
        graph_context = await self._graph_retrieve(query_graph)
        
        # 3. 向量检索
        vector_context = await self._vector_retrieve(query)
        
        # 4. 融合上下文
        fused_context = self._fuse_context(graph_context, vector_context)
        
        # 5. 生成回答
        response = await self.llm.chat([
            {"role": "system", "content": "基于以下审计知识回答问题"},
            {"role": "user", "content": f"问题：{query}\n\n知识：{fused_context}"}
        ])
        
        return {
            "answer": response,
            "sources": fused_context["sources"],
            "confidence": fused_context["confidence"]
        }
    
    async def _build_query_graph(self, query: str) -> Dict:
        """从查询中构建图谱"""
        # 使用LLM提取实体和关系
        extraction = await self.llm.chat([
            {"role": "system", "content": "从审计查询中提取实体和关系"},
            {"role": "user", "content": query}
        ])
        return self._parse_extraction(extraction)
    
    async def _graph_retrieve(self, query_graph: Dict) -> Dict:
        """图谱检索"""
        entities = query_graph.get("entities", [])
        relations = query_graph.get("relations", [])
        
        # 查询相关实体和关系
        results = await self.graph.query_related(entities, relations)
        
        return {
            "entities": results["entities"],
            "relations": results["relations"],
            "paths": results.get("paths", [])
        }
    
    async def _vector_retrieve(self, query: str) -> Dict:
        """向量检索"""
        embedding = await self.vector_store.embed(query)
        results = await self.vector_store.search(embedding, top_k=5)
        
        return {
            "documents": results,
            "scores": [r["score"] for r in results]
        }
    
    def _fuse_context(self, graph_context: Dict, vector_context: Dict) -> Dict:
        """融合图谱和向量上下文"""
        sources = []
        
        # 添加图谱来源
        for entity in graph_context["entities"]:
            sources.append({
                "type": "graph",
                "id": entity["id"],
                "name": entity["name"],
                "relevance": entity.get("confidence", 1.0)
            })
        
        # 添加文档来源
        for doc in vector_context["documents"]:
            sources.append({
                "type": "document",
                "id": doc["id"],
                "content": doc["content"][:200],
                "relevance": doc["score"]
            })
        
        # 计算整体置信度
        confidence = self._calculate_confidence(sources)
        
        return {
            "sources": sources,
            "confidence": confidence,
            "formatted": self._format_for_llm(graph_context, vector_context)
        }
    
    def _calculate_confidence(self, sources: List[Dict]) -> float:
        """计算检索置信度"""
        if not sources:
            return 0.0
        return sum(s["relevance"] for s in sources) / len(sources)
    
    def _format_for_llm(self, graph_context: Dict, vector_context: Dict) -> str:
        """格式化上下文供LLM使用"""
        parts = []
        
        # 图谱知识
        if graph_context["entities"]:
            parts.append("知识图谱信息：")
            for entity in graph_context["entities"][:5]:
                parts.append(f"- {entity['name']}: {entity.get('description', '')}")
        
        # 文档知识
        if vector_context["documents"]:
            parts.append("\n相关文档：")
            for doc in vector_context["documents"][:3]:
                parts.append(f"- {doc['content'][:100]}...")
        
        return "\n".join(parts)
    
    def _parse_extraction(self, extraction: str) -> Dict:
        """解析LLM提取结果"""
        # 实现解析逻辑
        pass
```

- [ ] **Step 2: 实现图谱构建器graph_builder.py**

- [ ] **Step 3: 集成到UnifiedKnowledgeService**

- [ ] **Step 4: 编写GraphRAG单元测试**

- [ ] **Step 5: Commit**

### Task 3.2: 实现多模型集成审计分析

**Files:**
- Create: `app/services/ensemble_analyzer.py`

- [ ] **Step 1: 设计多模型集成分析器**

```python
# app/services/ensemble_analyzer.py
from typing import List, Dict, Any
import asyncio

class EnsembleAnalyzer:
    """多模型集成审计分析器"""
    
    def __init__(self, llm_service):
        self.llm = llm_service
        self.models = {
            "auditwen": {"weight": 0.4, "specialty": "审计专业分析"},
            "qwen": {"weight": 0.3, "specialty": "通用推理"},
            "gpt4": {"weight": 0.3, "specialty": "复杂分析"}
        }
    
    async def analyze(self, document: Dict, audit_type: str) -> Dict[str, Any]:
        """多模型集成分析"""
        # 并行调用多个模型
        tasks = []
        for model_name, config in self.models.items():
            task = self._analyze_with_model(model_name, document, audit_type)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 融合结果
        fused_result = self._fuse_results(results)
        
        return fused_result
    
    async def _analyze_with_model(self, model_name: str, document: Dict, audit_type: str) -> Dict:
        """使用特定模型分析"""
        prompt = self._build_prompt(model_name, document, audit_type)
        
        response = await self.llm.chat(
            [{"role": "user", "content": prompt}],
            provider=model_name
        )
        
        return {
            "model": model_name,
            "analysis": response,
            "weight": self.models[model_name]["weight"]
        }
    
    def _build_prompt(self, model_name: str, document: Dict, audit_type: str) -> str:
        """构建模型特定的提示"""
        specialty = self.models[model_name]["specialty"]
        
        return f"""
作为{specialty}专家，请分析以下审计文档：

文档内容：
{document.get('content', '')}

审计类型：{audit_type}

请提供：
1. 发现的问题列表
2. 每个问题的严重程度
3. 相关法规依据
4. 审计建议
"""
    
    def _fuse_results(self, results: List[Dict]) -> Dict:
        """融合多模型结果"""
        valid_results = [r for r in results if not isinstance(r, Exception)]
        
        if not valid_results:
            return {"error": "所有模型分析失败"}
        
        # 收集所有发现
        all_findings = []
        for result in valid_results:
            findings = self._parse_findings(result["analysis"])
            for finding in findings:
                finding["source_model"] = result["model"]
                finding["weight"] = result["weight"]
                all_findings.append(finding)
        
        # 按问题类型分组并加权
        merged_findings = self._merge_findings(all_findings)
        
        # 计算整体置信度
        confidence = self._calculate_confidence(valid_results)
        
        return {
            "findings": merged_findings,
            "confidence": confidence,
            "model_contributions": [r["model"] for r in valid_results]
        }
    
    def _parse_findings(self, analysis: str) -> List[Dict]:
        """解析分析结果"""
        # 实现解析逻辑
        pass
    
    def _merge_findings(self, findings: List[Dict]) -> List[Dict]:
        """合并加权发现"""
        # 实现合并逻辑
        pass
    
    def _calculate_confidence(self, results: List[Dict]) -> float:
        """计算置信度"""
        weights = [r["weight"] for r in results]
        return sum(weights) / len(weights) if weights else 0.0
```

- [ ] **Step 2: 实现结果解析和融合逻辑**

- [ ] **Step 3: 集成到UnifiedAuditService**

- [ ] **Step 4: 编写集成测试**

- [ ] **Step 5: Commit**

### Task 3.3: 实现审计提示模板系统

**Files:**
- Create: `app/services/prompt_template_service.py`
- Create: `app/data/prompt_templates.json`

- [ ] **Step 1: 设计提示模板服务**

```python
# app/services/prompt_template_service.py
from typing import Dict, Any, Optional
import json
from pathlib import Path

class PromptTemplateService:
    """审计提示模板服务"""
    
    def __init__(self, templates_path: str = "app/data/prompt_templates.json"):
        self.templates_path = Path(templates_path)
        self.templates = self._load_templates()
    
    def _load_templates(self) -> Dict:
        """加载模板"""
        if self.templates_path.exists():
            with open(self.templates_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def get_template(self, template_id: str) -> Optional[Dict]:
        """获取模板"""
        return self.templates.get(template_id)
    
    def render(self, template_id: str, variables: Dict[str, Any]) -> str:
        """渲染模板"""
        template = self.get_template(template_id)
        if not template:
            raise ValueError(f"Template {template_id} not found")
        
        prompt = template["prompt"]
        for key, value in variables.items():
            prompt = prompt.replace(f"{{{{{key}}}}}", str(value))
        
        return prompt
    
    def list_templates(self, category: Optional[str] = None) -> List[Dict]:
        """列出模板"""
        templates = []
        for tid, template in self.templates.items():
            if category and template.get("category") != category:
                continue
            templates.append({
                "id": tid,
                "name": template["name"],
                "category": template.get("category"),
                "description": template.get("description")
            })
        return templates
    
    def add_template(self, template_id: str, template: Dict):
        """添加模板"""
        self.templates[template_id] = template
        self._save_templates()
    
    def _save_templates(self):
        """保存模板"""
        with open(self.templates_path, 'w', encoding='utf-8') as f:
            json.dump(self.templates, f, ensure_ascii=False, indent=2)
```

- [ ] **Step 2: 创建审计提示模板JSON文件**

```json
{
  "document_analysis": {
    "name": "文档分析",
    "category": "analysis",
    "description": "分析审计文档并识别问题",
    "prompt": "作为审计专家，请分析以下{{document_type}}文档：\n\n{{content}}\n\n请识别：\n1. 潜在的审计问题\n2. 违规风险\n3. 建议的审计程序\n\n请用专业审计术语回答。"
  },
  "issue_classification": {
    "name": "问题分类",
    "category": "classification",
    "description": "对审计发现进行分类",
    "prompt": "请将以下审计发现分类：\n\n{{findings}}\n\n分类维度：\n- 问题类型（财务、合规、绩效等）\n- 严重程度（高、中、低）\n- 相关法规"
  },
  "report_generation": {
    "name": "报告生成",
    "category": "report",
    "description": "生成审计报告",
    "prompt": "请根据以下审计发现生成{{report_type}}报告：\n\n项目：{{project_name}}\n发现：{{findings}}\n\n报告应包括：\n1. 审计概述\n2. 主要发现\n3. 风险评估\n4. 审计建议\n5. 整改要求"
  },
  "knowledge_query": {
    "name": "知识查询",
    "category": "knowledge",
    "description": "查询审计知识",
    "prompt": "基于以下审计知识回答问题：\n\n{{knowledge}}\n\n问题：{{question}}\n\n请提供准确、专业的回答，并引用相关法规依据。"
  }
}
```

- [ ] **Step 3: 集成到LLM服务和审计服务**

- [ ] **Step 4: 编写模板服务单元测试**

- [ ] **Step 5: Commit**

---

## Chunk 4: 用户体验优化

### Task 4.1: 实现统一仪表盘

**Files:**
- Modify: `frontend/src/pages/Dashboard.tsx`
- Create: `frontend/src/components/dashboard/AuditOverview.tsx`
- Create: `frontend/src/components/dashboard/KnowledgeStats.tsx`
- Create: `frontend/src/components/dashboard/AIInsights.tsx`

- [ ] **Step 1: 重新设计Dashboard布局**

- [ ] **Step 2: 创建审计概览组件**

- [ ] **Step 3: 创建知识统计组件**

- [ ] **Step 4: 创建AI洞察组件**

- [ ] **Step 5: 实现实时数据更新**

- [ ] **Step 6: Commit**

### Task 4.2: 优化AI助手交互

**Files:**
- Modify: `frontend/src/components/layout/RightAIPanel.tsx`
- Create: `frontend/src/services/aiService.ts`

- [ ] **Step 1: 实现流式响应显示**

- [ ] **Step 2: 添加上下文感知功能**

- [ ] **Step 3: 实现快捷问题建议**

- [ ] **Step 4: 添加引用来源展示**

- [ ] **Step 5: Commit**

### Task 4.3: 实现审计流程向导

**Files:**
- Create: `frontend/src/components/audit/AuditWizard.tsx`
- Create: `frontend/src/components/audit/StepIndicator.tsx`

- [ ] **Step 1: 设计审计流程步骤**

- [ ] **Step 2: 创建向导组件**

- [ ] **Step 3: 实现步骤导航和验证**

- [ ] **Step 4: 集成AI辅助功能**

- [ ] **Step 5: Commit**

---

## Chunk 5: 测试和验证

### Task 5.1: 编写端到端测试

**Files:**
- Create: `tests/e2e/test_unified_workspace.py`
- Create: `tests/e2e/test_ai_integration.py`

- [ ] **Step 1: 编写前端统一工作区测试**

- [ ] **Step 2: 编写AI服务集成测试**

- [ ] **Step 3: 编写审计流程端到端测试**

- [ ] **Step 4: 运行所有测试并修复问题**

- [ ] **Step 5: Commit**

### Task 5.2: 性能优化和监控

**Files:**
- Create: `app/middleware/performance.py`
- Create: `frontend/src/utils/performance.ts`

- [ ] **Step 1: 添加API性能监控**

- [ ] **Step 2: 优化前端加载性能**

- [ ] **Step 3: 实现缓存策略**

- [ ] **Step 4: 添加错误追踪**

- [ ] **Step 5: Commit**

### Task 5.3: 文档更新

**Files:**
- Modify: `README.md`
- Create: `docs/ARCHITECTURE_V2.md`
- Create: `docs/API_V2.md`

- [ ] **Step 1: 更新README反映新架构**

- [ ] **Step 2: 编写架构文档**

- [ ] **Step 3: 编写API文档**

- [ ] **Step 4: 编写用户指南**

- [ ] **Step 5: Commit**

---

## 实施顺序建议

### 第一阶段：前端统一（1-2周）
1. Task 1.1: 创建统一布局组件
2. Task 1.2: 合并知识管理页面
3. Task 1.3: 合并审计相关页面

### 第二阶段：后端整合（2-3周）
1. Task 2.1: 实现依赖注入容器
2. Task 2.2: 创建UnifiedLLMService
3. Task 2.3: 创建UnifiedKnowledgeService
4. Task 2.4: 创建UnifiedAuditService
5. Task 2.5: 统一API网关

### 第三阶段：AI增强（2周）
1. Task 3.1: 实现GraphRAG增强检索
2. Task 3.2: 实现多模型集成审计分析
3. Task 3.3: 实现审计提示模板系统

### 第四阶段：体验优化（1周）
1. Task 4.1: 实现统一仪表盘
2. Task 4.2: 优化AI助手交互
3. Task 4.3: 实现审计流程向导

### 第五阶段：测试验证（1周）
1. Task 5.1: 编写端到端测试
2. Task 5.2: 性能优化和监控
3. Task 5.3: 文档更新

---

## 成功标准

1. **前端统一**: 12个页面合并为5个核心模块，用户无需切换页面即可完成审计工作流
2. **后端整合**: 4个统一服务覆盖所有AI和数据功能，API调用简化50%
3. **AI增强**: GraphRAG检索准确率提升30%，多模型集成分析覆盖率100%
4. **用户体验**: 审计任务完成时间减少40%，用户满意度提升
5. **系统稳定性**: 测试覆盖率>80%，无P0/P1级别bug
