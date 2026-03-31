import React from 'react';
import { Tabs, Card } from 'antd';
import { BookOutlined, ApartmentOutlined, FileTextOutlined } from '@ant-design/icons';
import Knowledge from './Knowledge';
import KnowledgeCenter from './KnowledgeCenter';
import Documents from './Documents';

const items = [
  {
    key: 'base',
    label: (
      <span>
        <BookOutlined /> 知识库
      </span>
    ),
    children: <Knowledge />,
  },
  {
    key: 'graph',
    label: (
      <span>
        <ApartmentOutlined /> 知识图谱
      </span>
    ),
    children: <KnowledgeCenter />,
  },
  {
    key: 'documents',
    label: (
      <span>
        <FileTextOutlined /> 文档管理
      </span>
    ),
    children: <Documents />,
  },
];

const KnowledgeHub: React.FC = () => {
  return (
    <Card title="知识中心" style={{ height: '100%' }}>
      <Tabs items={items} />
    </Card>
  );
};

export default KnowledgeHub;
