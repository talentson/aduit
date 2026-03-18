# 审计问题智能分析系统

## 项目简介

审计问题智能分析系统是一个基于AI技术的审计辅助工具，旨在帮助审计人员快速识别审计问题、管理知识库、生成审计文书，提高审计工作效率和质量。

### 主要功能

- **审计分析**：自动分析审计资料，识别潜在问题，支持图片OCR识别
- **知识库管理**：法规库、问题库、案例库的查询和管理
- **知识导入**：支持本地文件和网页内容导入
- **AI助手**：智能问答和审计团队管理，集成多种大模型
- **全网搜索**：搜索审计相关资料
- **文书生成**：自动生成各类审计文书，支持多种模板

## 快速开始

### 启动方式

本系统提供三种启动模式：

1. **完整模式**：需要Python环境和依赖，提供全部功能
2. **演示模式**：直接打开HTML界面，使用模拟数据
3. **简易服务器模式**：使用Python标准库启动HTTP服务器

### 1. 演示模式（推荐）

```bash
# 直接运行演示模式
launch_demo.bat
```

### 2. 简易服务器模式

```bash
# 启动简易服务器
python simple_server.py

# 浏览器访问
http://localhost:8000/demo.html
```

### 3. 完整模式（需要安装依赖）

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python main.py

# 浏览器访问
http://localhost:8000
```

## 综合启动脚本

系统提供了综合启动脚本，包含所有启动选项：

```bash
# 运行启动脚本
run_system.bat
```

## 环境配置

### 系统要求

- Python 3.8+（完整模式需要）
- 现代浏览器（Chrome、Firefox、Edge等）
- Tesseract-OCR（OCR功能需要，可选）

### 依赖包

完整模式需要安装以下依赖：

```bash
fastapi==0.109.0
uvicorn==0.27.0
python-multipart==0.0.6
pandas==2.2.0
openpyxl==3.1.2
python-docx==1.1.0
pypdf==3.17.4
pydantic==2.5.3
jinja2==3.1.3
requests==2.31.0
beautifulsoup4==4.12.3
lxml==5.1.0

# OCR支持
pytesseract==0.3.10
Pillow==10.2.0

# 性能优化
aiofiles==23.2.1
python-magic-bin==0.4.14;sys_platform=='win32'

# 大模型支持
sentence-transformers==2.2.2
faiss-cpu==1.7.4
openai==1.12.0
numpy==1.26.4
```

### 自动配置

运行环境配置脚本：

```bash
python create_venv.py
```

## 功能使用说明

### 1. 审计分析

1. 填写审计项目信息（项目名称、被审计单位、审计期间）
2. 上传审计资料（支持Excel、Word、PDF、TXT、图片等格式）
3. 点击"开始分析"按钮
4. 查看分析结果，包括问题分类、严重程度和处理建议
5. 查看AI综合分析报告
6. 生成审计文书（审计通知书、实施方案等）

### 2. 知识库管理

1. 在知识库标签页中输入关键词
2. 选择知识库类型（全部、问题库、法规库、案例库）
3. 点击"搜索"按钮查看结果
4. 浏览相关法规、问题和案例

### 3. 知识导入

1. **本地文件导入**：选择文件夹，扫描并导入文件
2. **网页内容导入**：输入网页URL，抓取并导入内容
3. 查看已导入的知识条目

### 4. AI助手

1. 查看审计团队结构
2. 添加审计成员
3. 在聊天框中输入问题，获取AI回答
4. 查看对话历史

### 5. 全网搜索

1. 输入搜索关键词
2. 点击"搜索"按钮
3. 查看相关审计资料搜索结果

## 项目结构

```
audit_system/
├── app/                 # 应用主目录
│   ├── api/             # API路由
│   ├── core/            # 核心配置
│   ├── schemas/         # 数据模型
│   ├── services/        # 业务逻辑
│   ├── templates/       # HTML模板
│   └── __init__.py
├── uploads/             # 上传文件目录
├── outputs/             # 输出文件目录
├── logs/                # 日志目录
├── main.py              # 主入口
├── demo.html            # 演示界面
├── requirements.txt     # 依赖配置
├── run_system.bat       # 综合启动脚本
├── launch_demo.bat      # 演示模式启动
├── simple_server.py     # 简易服务器
├── create_venv.py       # 环境配置脚本
└── README.md            # 项目文档
```

## 技术栈

- **前端**：HTML5、CSS3、JavaScript
- **后端**：Python、FastAPI、Uvicorn
- **数据处理**：Pandas、python-docx、PyPDF2、Pillow
- **AI能力**：OpenAI、Ollama（本地大模型）
- **服务器**：Python标准库HTTP服务器

## 支持的文件格式

- **文档格式**：.xlsx, .xls, .docx, .doc, .pdf, .txt, .md, .csv
- **图片格式**：.jpg, .jpeg, .png, .bmp, .tiff, .tif, .gif, .webp

## 大文件上传支持

### 文件大小限制
- 单个文件最大支持：1GB
- 单次最多上传：50个文件

### 大文件上传功能
- **流式上传**：采用流式上传方式，避免内存溢出
- **断点续传**：支持文件分块上传，网络中断后可续传
- **上传进度条**：实时显示上传进度，提升用户体验
- **异常处理**：完善的错误处理机制，确保上传稳定性

### 大文件分析支持
- **性能优化**：针对大文件解析进行了性能优化
- **内存管理**：分块处理大文件，避免内存溢出
- **超时控制**：设置合理的处理超时时间
- **AI分析优化**：限制文本长度，提高分析效率

### 断点续传API

1. **初始化分块上传**
   - 接口：`POST /upload/chunk/init`
   - 参数：filename, total_size, chunk_size
   - 返回：upload_id, total_chunks, chunk_size

2. **上传文件块**
   - 接口：`POST /upload/chunk`
   - 参数：upload_id, chunk_index, file
   - 返回：chunk_index, progress, uploaded_chunks, total_chunks

3. **合并文件块**
   - 接口：`POST /upload/chunk/merge`
   - 参数：upload_id
   - 返回：filename, path, size

4. **获取上传状态**
   - 接口：`GET /upload/chunk/status/{upload_id}`
   - 返回：status, progress, uploaded_chunks, total_chunks

5. **取消上传**
   - 接口：`POST /upload/chunk/cancel`
   - 参数：upload_id
   - 返回：success, message

## 支持的审计文书模板

1. **审计报告**：完整的审计报告
2. **审计通知书**：审计前的通知文件
3. **审计实施方案**：详细的审计实施计划
4. **审计工作方案**：整体审计工作规划
5. **审计取证单**：审计证据收集记录
6. **审计工作底稿**：审计工作记录
7. **审计决定书**：审计处理决定
8. **审计移送处理书**：需要移送其他部门处理的事项

## 大模型支持

系统支持多种大模型：

- **OpenAI**：GPT-4o、GPT-4o-mini
- **DeepSeek**：deepseek-chat、deepseek-coder
- **月之暗面 (Moonshot)**：Kimi (moonshot-v1)
- **百度文心一言**：ernie-bot
- **阿里通义千问**：qwen-turbo、qwen-plus
- **Ollama**：Llama 3、Phi 3、Gemma (本地部署)

### 环境变量配置

```bash
# OpenAI
OPENAI_API_KEY=sk-...

# DeepSeek
DEEPSEEK_API_KEY=sk-...

# 月之暗面 (Moonshot/Kimi)
MOONSHOT_API_KEY=sk-...

# 百度文心一言
BAIDU_API_KEY=your_api_key
BAIDU_SECRET_KEY=your_secret_key

# 阿里通义千问
ALIBABA_API_KEY=sk-...
```

## V1.0.0 新增功能

### 2026-02-28 更新

- **AI智能分析**：上传文档自动识别审计问题，输出定性依据和处理处罚依据
- **审计证据提取**：从文档/表格自动提取核心财务数据、交易记录、合同信息
- **一键生成底稿**：自动生成5类审计工作底稿
- **一键生成报告**：自动生成完整审计报告
- **AI文书对话**：通过对话方式辅助编写审计文书
- **多模型支持**：支持 DeepSeek、月之暗面、百度、阿里等大模型

## 注意事项

1. 演示模式使用模拟数据，部分功能需要完整模式才能使用
2. 完整模式需要安装Python环境和依赖包
3. 上传的文件会保存在`uploads`目录
4. 生成的文书会保存在`outputs`目录
5. 简易服务器模式使用Python标准库，无需安装额外依赖
6. OCR功能需要安装Tesseract-OCR和pytesseract

## 故障排除

### 常见问题

1. **无法启动服务**
   - 检查Python是否安装
   - 检查依赖是否正确安装
   - 尝试使用演示模式或简易服务器模式

2. **文件上传失败**
   - 检查文件格式是否支持
   - 检查文件大小是否过大（最大10MB）
   - 检查网络连接

3. **分析结果不准确**
   - 演示模式使用模拟数据
   - 完整模式需要足够的审计资料
   - 检查OCR功能是否正确安装

4. **大模型分析失败**
   - 检查网络连接
   - 检查API密钥是否正确配置
   - 尝试使用本地Ollama模型

### 联系方式

如有问题或建议，请联系系统管理员。

---

**版本**：1.0.0
**更新日期**：2026-02-28
**开发团队**：审计智能分析项目组