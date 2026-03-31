# 备份数据访问工具

## 简介

本工具用于打开并访问已还原的备份数据，支持主流ERP系统和工程项目管理软件的备份数据操作。

## 功能特性

- 提供命令行接口和图形界面
- 支持验证备份文件的完整性和格式正确性
- 提供备份数据的预览功能，查看数据结构和内容
- 支持将备份数据导入到系统中
- 具备错误处理能力，识别并提示无效的备份文件或损坏的数据
- 与现有备份还原系统兼容
- 符合数据安全和访问控制要求

## 支持的系统

- ERP系统：SAP、Oracle ERP、Microsoft Dynamics
- 工程项目管理软件：Primavera P6、Microsoft Project、Autodesk BIM 360

## 安装依赖

```bash
# 确保已安装Python 3.6+
# 安装必要的依赖
pip install -r requirements.txt
```

## 命令行工具使用

### 基本语法

```bash
python backup_access_tool.py <命令> [参数]
```

### 可用命令

1. **验证备份文件**
   ```bash
   python backup_access_tool.py validate <备份文件路径>
   ```

2. **预览备份数据**
   ```bash
   python backup_access_tool.py preview <备份文件路径>
   ```

3. **导入备份数据**
   ```bash
   python backup_access_tool.py import <备份文件路径> [--system <系统名称>]
   ```

4. **列出支持的系统**
   ```bash
   python backup_access_tool.py list-systems
   ```

### 示例

```bash
# 验证备份文件
python backup_access_tool.py validate ./backup/sap_backup.json

# 预览备份数据
python backup_access_tool.py preview ./backup/oracle_backup.json

# 导入备份数据
python backup_access_tool.py import ./backup/microsoft_project_backup.json

# 列出支持的系统
python backup_access_tool.py list-systems
```

## 图形界面使用

### 启动GUI

```bash
python backup_access_gui.py
```

### 操作步骤

1. 点击"浏览"按钮选择备份文件
2. 点击"验证备份文件"按钮验证文件完整性
3. 点击"预览备份数据"按钮查看数据结构
4. 点击"导入备份数据"按钮导入数据到系统
5. 点击"列出支持的系统"按钮查看所有支持的系统

## 错误处理

工具会自动检测并提示以下错误：
- 备份文件不存在
- 备份文件不是有效的JSON格式
- 备份文件缺少必要字段
- 不支持的系统类型
- 数据验证失败
- 数据导入失败

## 日志记录

所有操作都会被记录到系统日志中，包括：
- 操作类型
- 操作结果
- 错误信息
- 操作时间

## 安全注意事项

- 请确保只导入来自可信来源的备份文件
- 导入操作会覆盖现有数据，请谨慎操作
- 建议在导入前先进行备份
- 工具需要管理员权限才能执行导入操作

## 故障排除

### 常见问题

1. **无法找到模块错误**
   - 确保在项目根目录下运行工具
   - 确保Python环境变量配置正确

2. **权限错误**
   - 确保以管理员权限运行工具
   - 确保备份文件有读取权限

3. **导入失败**
   - 检查备份文件格式是否正确
   - 检查系统是否支持该类型的备份文件
   - 查看日志获取详细错误信息

## 联系支持

如果遇到问题，请查看系统日志或联系技术支持。
