# ADR-005: 选择 React + TypeScript 作为前端技术栈

**Status**: Accepted  
**Date**: 2026-06-23  
**Authors**: 审计系统架构组

## Context

需要选择一个现代前端框架来构建审计平台用户界面。候选方案包括 Vue、React、Angular 等。核心考量因素包括生态系统、类型安全、组件化能力、社区活跃度以及团队协作效率。

## Decision

选择 **React + TypeScript** 作为前端技术栈，主要理由：

- **生态丰富**：拥有最大的前端生态系统，组件库（Ant Design、MUI 等）、状态管理（Redux、Zustand）、路由（React Router）等工具成熟
- **类型安全**：TypeScript 提供静态类型检查，减少运行时错误，提升代码可维护性
- **组件化**：函数组件 + Hooks 模式，逻辑复用简洁高效
- **社区活跃**：全球最大前端社区，文档完善，问题可快速获得解答

## Consequences

### Positive

- 开发体验好，VS Code 智能提示完善
- TypeScript 类型系统与后端 Pydantic 模型形成端到端类型安全
- 组件复用率高，利于大型项目维护
- 招聘市场人才储备充足

### Negative

- 学习成本较高，JSX、Hooks、TypeScript 对新手有一定门槛
- 构建工具链配置复杂（Vite/Webpack + ESLint + Prettier）
- 状态管理方案选型需谨慎，不当使用会导致性能问题

## References

- React 官方文档: https://react.dev/
- TypeScript 官方文档: https://www.typescriptlang.org/
- 前端项目目录: `frontend/`