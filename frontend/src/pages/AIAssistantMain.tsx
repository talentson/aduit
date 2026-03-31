import React from 'react';
import { Card } from 'antd';
import AIAssistant from './AIAssistant';

const AIAssistantMain: React.FC = () => {
  return (
    <Card title="AI审计助手" style={{ height: '100%' }}>
      <AIAssistant />
    </Card>
  );
};

export default AIAssistantMain;
