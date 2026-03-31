# 贡献指南

感谢您对审计工作平台项目的关注与贡献！本指南将帮助您了解如何参与项目贡献。

## 目录

- [行为准则](#行为准则)
- [快速开始](#快速开始)
- [开发环境设置](#开发环境设置)
- [贡献流程](#贡献流程)
- [代码规范](#代码规范)
- [知识库贡献](#知识库贡献)
- [提交信息规范](#提交信息规范)
- [问题反馈](#问题反馈)

## 行为准则

我们期望所有贡献者遵守以下行为准则：
- 使用包容性语言
- 尊重不同的观点和经验
- 专注于对社区最有利的事情
- 对其他社区成员保持善意

## 快速开始

1. Fork 本仓库
2. 克隆您的 Fork：`git clone https://github.com/YOUR_USERNAME/audit_system.git`
3. 创建功能分支：`git checkout -b feature/your-feature-name`
4. 进行开发并提交更改
5. 推送到您的 Fork：`git push origin feature/your-feature-name`
6. 创建 Pull Request

## 开发环境设置

### 前置要求

- Python 3.12+
- Node.js 18+ (用于前端开发)
- Git

### 安装依赖

```bash
# 克隆仓库
git clone https://github.com/audit-system/audit_system.git
cd audit_system

# 安装 Python 依赖
pip install -r requirements.txt

# 安装开发依赖
pip install -r requirements.txt[dev]

# 安装 pre-commit 钩子
pre-commit install
```

### 环境配置

```bash
cp .env.example .env
# 编辑 .env 文件配置必要的环境变量
```

### 运行测试

```bash
# 运行所有测试
pytest

# 运行带覆盖率报告的测试
pytest --cov=app --cov-report=html

# 运行特定模块的测试
pytest tests/test_api.py -v
```

## 贡献流程

### 1. 创建 Issue

在开始任何工作之前，请先创建或选择一个 Issue 并标记为您要处理的任务。

### 2. 创建分支

请使用以下分支命名约定：
- `feature/` - 新功能开发
- `fix/` - Bug 修复
- `docs/` - 文档更新
- `refactor/` - 代码重构
- `test/` - 测试相关
- `knowledge/` - 知识库更新

示例：
```bash
git checkout -b feature/add-new-audit-rule
git checkout -b fix/upload-security-issue
git checkout -b knowledge/update-tax-regulations
```

### 3. 开发

- 编写代码并确保通过所有测试
- 遵循项目的代码规范
- 更新相关文档

### 4. 提交

请遵循 [提交信息规范](#提交信息规范)

### 5. 创建 Pull Request

- 使用清晰的标题和描述
- 关联相关 Issue
- 等待代码审查

## 代码规范

### Python

- 遵循 PEP 8
- 使用 `black` 格式化代码
- 使用 `isort` 整理导入
- 使用 `flake8` 检查代码质量
- 所有公共函数和类必须包含 Docstring

### JavaScript/TypeScript

- 使用 ESLint 进行代码检查
- 使用 Prettier 格式化代码
- 使用 JSDoc 风格的注释

### 前端 (HTML/CSS)

- 遵循项目的 CSS 架构
- 使用语义化 HTML 标签
- 确保响应式设计兼容性

## 知识库贡献

知识库是本项目的核心资产，包括：

### 目录结构

```
app/data/
├── knowledge_index.json      # 知识索引
├── audit_rules.json          # 审计规则
└── ...

审计法规/                      # 法规文档
审计模板/                      # 模板文档
```

### 添加新法规

1. 在 `app/data/knowledge_index.json` 中添加法规条目
2. 如有需要，在 `审计法规/` 目录添加详细文档
3. 确保字段完整：`id`, `name`, `version`, `category`, `content`, `key_points`, `related_issues`

### 添加新审计规则

1. 在 `app/data/audit_rules.json` 中添加规则
2. 确保字段完整：`id`, `category`, `severity`, `keywords`, `description`, `regulations`, `handling`, `suggestion`

### 添加典型案例

1. 在知识库中添加案例条目
2. 确保包含：`id`, `title`, `category`, `case_type`, `summary`, `key_facts`, `legal_basis`, `handling_result`, `lessons`

## 提交信息规范

请使用清晰的提交信息，格式如下：

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Type 类型

- `feat`: 新功能
- `fix`: Bug 修复
- `docs`: 文档更改
- `style`: 代码格式（不影响功能）
- `refactor`: 重构
- `test`: 测试相关
- `chore`: 构建过程或辅助工具的变动
- `knowledge`: 知识库更新

### 示例

```
feat(audit): 添加新的税务审计规则

添加针对增值税专用发票的审计规则，包括：
- 发票真实性验证
- 税率准确性检查
- 三流合一验证

Closes #123
```

```
fix(security): 修复文件上传路径遍历漏洞

- 添加路径规范化验证
- 限制上传文件类型
- 增加文件内容检查

Security: CVE-2024-XXXX
```

```
knowledge: 更新审计法规库至2026年最新版本

- 新增《审计数据分析条例》
- 更新《政府采购法》相关条款
- 修正过时的法规引用
```

## 问题反馈

### Bug 报告

请使用 GitHub Issues 并提供以下信息：
- 清晰的问题描述
- 复现步骤
- 预期行为 vs 实际行为
- 环境信息（Python 版本、操作系统等）
- 相关日志和截图

### 功能建议

我们欢迎功能建议！请在 GitHub Discussions 中详细描述：
- 您的使用场景
- 期望的功能
- 可能的实现建议

## 许可证

通过贡献代码，您同意将您的作品按照 [MIT 许可证](LICENSE) 发布。

## 联系方式

- GitHub Issues: https://github.com/audit-system/audit_system/issues
- 邮箱: support@auditsystem.com

感谢您的贡献！