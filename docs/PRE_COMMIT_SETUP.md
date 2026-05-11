# Pre-commit Hooks 设置指南

## 快速开始

### 1. 安装pre-commit

```bash
pip install pre-commit
```

### 2. 安装Git hooks

```bash
pre-commit install
pre-commit install --hook-type commit-msg  # 安装commit消息检查
```

### 3. 验证安装

```bash
# 手动运行所有hooks
pre-commit run --all-files

# 仅运行特定hook
pre-commit run black --all-files
```

## Hooks说明

### 代码质量检查
- **black**: Python代码格式化(行长度100)
- **isort**: import语句排序
- **ruff**: 快速Python linter
- **mypy**: 静态类型检查

### 安全检查
- **bandit**: Python安全漏洞扫描
- **detect-private-key**: 检测提交的私钥

### 格式检查
- **end-of-file-fixer**: 确保文件末尾有空行
- **trailing-whitespace**: 移除尾部空格
- **check-yaml/json/toml**: 验证配置文件语法

### 其他
- **check-added-large-files**: 阻止提交大文件(>500KB)
- **conventional-pre-commit**: Commit消息规范检查

## 常见问题

### Q1: 如何跳过某个hook?

```bash
# 临时跳过
git commit -m "message" --no-verify

# 或跳过特定hook
SKIP=black git commit -m "message"
```

### Q2: Hook失败了怎么办?

1. 查看错误信息
2. 修复问题
3. 重新`git add`修改的文件
4. 再次`git commit`

### Q3: 如何更新hooks?

```bash
pre-commit autoupdate
```

### Q4: 如何卸载?

```bash
pre-commit uninstall
pre-commit uninstall --hook-type commit-msg
```

## CI集成

Pre-commit hooks已在`.github/workflows/main-ci.yml`中配置，每次push和PR时自动运行。

## 推荐VS Code设置

在`.vscode/settings.json`中添加:

```json
{
  "editor.formatOnSave": true,
  "[python]": {
    "editor.defaultFormatter": "ms-python.black-formatter",
    "editor.codeActionsOnSave": {
      "source.organizeImports": "explicit"
    }
  },
  "python.linting.enabled": true,
  "python.linting.ruffEnabled": true,
  "python.typeChecking.mypyEnabled": true
}
```

## 首次运行

安装后首次运行可能需要几分钟下载依赖:

```bash
pre-commit run --all-files
```

预期输出:
```
black....................................................................Passed
isort....................................................................Passed
ruff.....................................................................Passed
mypy.....................................................................Passed
bandit...................................................................Passed
check yaml...............................................................Passed
check json...............................................................Passed
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
```

---

**注意**: 强烈建议所有开发者都安装pre-commit hooks，以确保代码质量和安全性。
