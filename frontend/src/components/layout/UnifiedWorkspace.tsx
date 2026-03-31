import React, { useState } from 'react';
import { Layout } from 'antd';
import UnifiedSidebar from './UnifiedSidebar';
import AIPanel from './AIPanel';
import Dashboard from '../../pages/Dashboard';
import KnowledgeHub from '../../pages/KnowledgeHub';
import AuditWorkspace from '../../pages/AuditWorkspace';
import AIAssistantMain from '../../pages/AIAssistantMain';
import Settings from '../../pages/Settings';

const { Content } = Layout;

const moduleComponents: Record<string, React.FC> = {
  dashboard: Dashboard,
  knowledge: KnowledgeHub,
  audit: AuditWorkspace,
  'ai-assistant': AIAssistantMain,
  settings: Settings,
};

const UnifiedWorkspace: React.FC = () => {
  const [activeModule, setActiveModule] = useState('dashboard');
  const [aiPanelVisible, setAiPanelVisible] = useState(false);

  const ModuleComponent = moduleComponents[activeModule] || Dashboard;

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <UnifiedSidebar activeModule={activeModule} onModuleChange={setActiveModule} />
      
      <Layout style={{ marginLeft: 200, marginRight: aiPanelVisible ? 350 : 0, transition: 'margin-right 0.2s' }}>
        <Content
          style={{
            padding: 24,
            margin: 0,
            minHeight: 280,
            background: '#fff',
            overflow: 'auto',
          }}
        >
          <ModuleComponent />
        </Content>
      </Layout>

      <AIPanel visible={aiPanelVisible} onToggle={() => setAiPanelVisible(!aiPanelVisible)} />
    </Layout>
  );
};

export default UnifiedWorkspace;
