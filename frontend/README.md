# 审计系统前端 (v5.0)

现代化审计系统前端，基于 React + TypeScript + Ant Design 构建。

## 技术栈

- **框架**: React 18
- **语言**: TypeScript
- **UI组件库**: Ant Design 5
- **状态管理**: Zustand
- **路由**: React Router 6
- **HTTP客户端**: Axios
- **构建工具**: Vite

## 功能特性

- 响应式布局，支持桌面端和移动端
- 深色侧边栏导航
- 知识库管理（CRUD）
- 审计项目和问题管理
- 审计文书生成
- 银行流水分析
- 用户认证和权限管理
- 系统设置

## 快速开始

### 安装依赖

```bash
cd frontend
npm install
```

### 开发模式

```bash
npm run dev
```

访问 http://localhost:3000

### 生产构建

```bash
npm run build
```

构建产物输出到 `dist` 目录

## 项目结构

```
frontend/
├── src/
│   ├── components/     # 公共组件
│   │   └── layout/     # 布局组件
│   ├── pages/         # 页面组件
│   │   ├── Dashboard.tsx
│   │   ├── Knowledge.tsx
│   │   ├── Audit.tsx
│   │   ├── Documents.tsx
│   │   ├── BankFlow.tsx
│   │   ├── Settings.tsx
│   │   └── Login.tsx
│   ├── services/      # API服务
│   │   └── api.ts
│   ├── store/         # 状态管理
│   │   ├── authStore.ts
│   │   └── appStore.ts
│   ├── App.tsx
│   ├── main.tsx
│   └── index.css
├── index.html
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## 与后端集成

前端默认代理到 `http://localhost:8000`，如需修改请编辑 `vite.config.ts`。

确保后端API遵循以下规范：
- 登录: `POST /auth/login`
- 注册: `POST /auth/register`
- 知识库: `/api/knowledge/*`
- 审计: `/api/audit/*`
- 文书: `/api/document/*`
- 银行流水: `/api/bank-flow/*`

## 后续增强

- [ ] 添加单元测试
- [ ] 添加E2E测试
- [ ] 引入React Query
- [ ] 添加国际化
- [ ] PWA支持
