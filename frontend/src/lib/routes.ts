export interface MenuItem {
  key: string
  label: string
  path?: string
  children?: MenuItem[]
}

export const ROUTES = {
  LOGIN: '/login',
  REGISTER: '/register',
  DASHBOARD: '/dashboard',
  WORKBENCH: '/audit/workbench',
  PROJECTS: '/audit/projects',
  FORENSICS: '/audit/forensics',
  WORKING_PAPER: '/audit/working-paper',
  SYNC_STATUS: '/audit/sync-status',
  DATA_COLLECTION: '/audit/data-collection',
  KNOWLEDGE: '/knowledge/base',
  KNOWLEDGE_GRAPH: '/knowledge/graph',
  DOCUMENTS: '/documents',
  BANK_FLOW: '/bank-flow',
  BID_COLLUSION: '/bid-review/collusion',
  BID_COMPLIANCE: '/bid-review/compliance',
  BID_FULL_REVIEW: '/bid-review/full-review',
  BID_REPORTS: '/bid-review/reports',
  CASES: '/cases',
  RULES: '/rules',
  DATA_SYNC: '/data-sync',
  SETTINGS: '/settings',
  ANALYSIS: '/ai-assistant',
} as const

export const DEFAULT_LANDING = ROUTES.WORKBENCH

export const SIDEBAR_MENU: MenuItem[] = [
  {
    key: 'workbench',
    label: '审计工作台',
    path: ROUTES.WORKBENCH,
  },
  {
    key: 'dashboard',
    label: '仪表盘',
    path: ROUTES.DASHBOARD,
  },
  {
    key: 'audit-work',
    label: '审计分析',
    children: [
      {
        key: 'projects',
        label: '审计项目',
        path: ROUTES.PROJECTS,
      },
      {
        key: 'forensics',
        label: '取证单管理',
        path: ROUTES.FORENSICS,
      },
      {
        key: 'working-paper',
        label: '工作底稿',
        path: ROUTES.WORKING_PAPER,
      },
      {
        key: 'data-collection',
        label: '数据采集',
        path: ROUTES.DATA_COLLECTION,
      },
      {
        key: 'sync-status',
        label: '同步状态',
        path: ROUTES.SYNC_STATUS,
      },
    ],
  },
  {
    key: 'knowledge-mgmt',
    label: '知识库',
    children: [
      {
        key: 'knowledge',
        label: '知识库管理',
        path: ROUTES.KNOWLEDGE,
      },
      {
        key: 'knowledge-graph',
        label: '知识图谱',
        path: ROUTES.KNOWLEDGE_GRAPH,
      },
    ],
  },
  {
    key: 'documents',
    label: '文档管理',
    path: ROUTES.DOCUMENTS,
  },
  {
    key: 'analysis',
    label: '智能分析',
    path: ROUTES.ANALYSIS,
  },
  {
    key: 'bid-review',
    label: '招投标审查',
    children: [
      {
        key: 'bid-collusion',
        label: '围标串标识别',
        path: ROUTES.BID_COLLUSION,
      },
      {
        key: 'bid-compliance',
        label: '合规性审查',
        path: ROUTES.BID_COMPLIANCE,
      },
      {
        key: 'bid-full-review',
        label: '全面审查',
        path: ROUTES.BID_FULL_REVIEW,
      },
      {
        key: 'bid-reports',
        label: '审查报告',
        path: ROUTES.BID_REPORTS,
      },
    ],
  },
  {
    key: 'bank-flow',
    label: '银行流水',
    path: ROUTES.BANK_FLOW,
  },
  {
    key: 'cases',
    label: '案例库',
    path: ROUTES.CASES,
  },
  {
    key: 'rule-engine',
    label: '规则引擎',
    path: ROUTES.RULES,
  },
  {
    key: 'data-sync',
    label: '数据同步',
    path: ROUTES.DATA_SYNC,
  },
  {
    key: 'settings',
    label: '系统设置',
    path: ROUTES.SETTINGS,
  },
]
