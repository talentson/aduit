import React from 'react';
import { Tabs, Card } from 'antd';
import {
  AuditOutlined,
  FileTextOutlined,
  ExperimentOutlined,
  DatabaseOutlined,
} from '@ant-design/icons';
import Audit from './Audit';
import WorkingPaper from './WorkingPaper';
import Forensics from './Forensics';
import DataCollection from './DataCollection';

const items = [
  {
    key: 'projects',
    label: (
      <span>
        <AuditOutlined /> 审计项目
      </span>
    ),
    children: <Audit />,
  },
  {
    key: 'papers',
    label: (
      <span>
        <FileTextOutlined /> 审计底稿
      </span>
    ),
    children: <WorkingPaper />,
  },
  {
    key: 'forensics',
    label: (
      <span>
        <ExperimentOutlined /> 取证分析
      </span>
    ),
    children: <Forensics />,
  },
  {
    key: 'data',
    label: (
      <span>
        <DatabaseOutlined /> 数据采集
      </span>
    ),
    children: <DataCollection />,
  },
];

const AuditWorkspace: React.FC = () => {
  return (
    <Card title="审计工作区" style={{ height: '100%' }}>
      <Tabs items={items} />
    </Card>
  );
};

export default AuditWorkspace;
