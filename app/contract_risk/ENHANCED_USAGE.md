# 增强版合同风险分析功能使用指南

## 新增功能

### 1. 多文档同时上传分析

支持一次上传多个合同文件，并发分析，大幅提升效率。

```python
import requests

# 批量上传多个合同文件
url = "http://localhost:8000/api/contract-risk/analyze-multiple"
files = [
    ("files", open("contract1.pdf", "rb")),
    ("files", open("contract2.pdf", "rb")),
    ("files", open("contract3.docx", "rb"))
]

params = {
    "enable_ocr": True,
    "enable_ai": True,
    "enable_web_search": True,
    "max_concurrent": 3  # 最大并发数
}

response = requests.post(url, files=files, params=params)
result = response.json()

print(f"分析完成: {result['analyzed_contracts']}/{result['total_contracts']}")
print(f"平均风险评分: {result['average_risk_score']}")
```

### 2. OCR识别支持

支持图片和扫描件PDF的OCR识别。

**支持的图片格式：**
- JPG/JPEG
- PNG
- BMP

**使用示例：**

```python
# 上传扫描件图片
url = "http://localhost:8000/api/contract-risk/analyze-single-enhanced"
files = {"contract_file": open("scanned_contract.jpg", "rb")}
data = {
    "contract_name": "扫描合同",
    "contract_type": "采购合同",
    "enable_ocr": True  # 启用OCR
}

response = requests.post(url, files=files, data=data)
```

### 3. AI辅助分析

集成AI助手，提供深度语义理解和风险识别。

**AI分析能力：**
- 深度语义理解
- 智能风险识别
- 自动生成建议
- 法律依据匹配

**使用示例：**

```python
data = {
    "contract_name": "采购合同",
    "enable_ai": True  # 启用AI分析
}

response = requests.post(url, files=files, data=data)
result = response.json()

# AI分析结果会合并到风险指标中
for indicator in result['risk_indicators']:
    if indicator['indicator_id'].startswith('AI_'):
        print(f"AI发现: {indicator['description']}")
```

### 4. 网络搜索辅助

自动搜索相关法律依据和案例。

**搜索内容：**
- 相关法律法规
- 司法解释
- 典型案例
- 合同范本

**使用示例：**

```python
data = {
    "contract_name": "采购合同",
    "enable_web_search": True  # 启用网络搜索
}

response = requests.post(url, files=files, data=data)

# 法律依据会自动补充
for indicator in result['risk_indicators']:
    print(f"法律依据: {indicator['legal_basis']}")
```

### 5. 实时进度跟踪

支持实时查看分析进度（SSE流式响应）。

**JavaScript示例：**

```javascript
// 创建EventSource连接
const eventSource = new EventSource(
  '/api/contract-risk/analyze-with-progress?files=...'
);

eventSource.onmessage = function(event) {
  const data = JSON.parse(event.data);

  if (data.status === 'completed') {
    console.log('分析完成:', data);
    eventSource.close();
  } else {
    // 更新进度
    console.log(`进度: ${data.percentage}%`);
    console.log(`当前文件: ${data.current_file}`);
  }
};

eventSource.onerror = function(error) {
  console.error('连接错误:', error);
  eventSource.close();
};
```

**Python示例：**

```python
import sseclient

url = "http://localhost:8000/api/contract-risk/analyze-with-progress"
response = requests.post(url, files=files, stream=True)
client = sseclient.SSEClient(response)

for event in client.events():
    data = json.loads(event.data)

    if data.get('status') == 'completed':
        print("分析完成")
        break
    else:
        print(f"进度: {data['percentage']:.1f}%")
```

## API接口列表

### 批量分析接口

| 接口 | 方法 | 说明 |
|-----|------|------|
| `/api/contract-risk/analyze-multiple` | POST | 批量分析多个合同 |
| `/api/contract-risk/analyze-with-progress` | POST | 带进度的批量分析（SSE） |
| `/api/contract-risk/task/{task_id}/status` | GET | 获取任务状态 |
| `/api/contract-risk/task/{task_id}/result` | GET | 获取任务结果 |

### 单个分析接口

| 接口 | 方法 | 说明 |
|-----|------|------|
| `/api/contract-risk/analyze-single-enhanced` | POST | 单个合同分析（增强版） |

### 系统接口

| 接口 | 方法 | 说明 |
|-----|------|------|
| `/api/contract-risk/capabilities` | GET | 获取系统能力 |

## 完整示例

### 示例1：批量分析多个合同

```python
import requests
import json

# 准备文件
files = [
    ("files", ("合同1.pdf", open("contract1.pdf", "rb"), "application/pdf")),
    ("files", ("合同2.pdf", open("contract2.pdf", "rb"), "application/pdf")),
    ("files", ("合同3.docx", open("contract3.docx", "rb"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
]

# 分析参数
params = {
    "enable_ocr": True,
    "enable_ai": True,
    "enable_web_search": True,
    "enable_semantic": True,
    "max_concurrent": 3
}

# 发送请求
url = "http://localhost:8000/api/contract-risk/analyze-multiple"
response = requests.post(url, files=files, params=params)
result = response.json()

# 处理结果
print(f"批量分析结果:")
print(f"  总数: {result['total_contracts']}")
print(f"  成功: {result['analyzed_contracts']}")
print(f"  失败: {result['failed_contracts']}")
print(f"  耗时: {result['analysis_time']:.2f}秒")
print(f"  平均风险评分: {result['average_risk_score']:.2f}")

# 查看每个合同的结果
for report in result['reports']:
    print(f"\n合同: {report['contract_name']}")
    print(f"  风险等级: {report['risk_level']}")
    print(f"  风险评分: {report['risk_score']:.2f}")
    print(f"  风险数量: {report['total_risks']}")
```

### 示例2：分析扫描件合同

```python
# 上传扫描件图片
files = {"contract_file": open("scanned.jpg", "rb")}
data = {
    "contract_name": "扫描合同",
    "contract_type": "采购合同",
    "enable_ocr": True,
    "enable_ai": True,
    "enable_web_search": True
}

url = "http://localhost:8000/api/contract-risk/analyze-single-enhanced"
response = requests.post(url, files=files, data=data)
result = response.json()

print(f"OCR识别 + AI分析结果:")
print(f"  风险等级: {result['risk_level']}")
print(f"  关键发现: {result['key_findings']}")
```

### 示例3：实时进度跟踪

```html
<!DOCTYPE html>
<html>
<head>
    <title>合同分析进度</title>
</head>
<body>
    <div id="progress">准备中...</div>
    <div id="result"></div>

    <script>
        // 上传文件并获取进度
        const formData = new FormData();
        formData.append('files', file1);
        formData.append('files', file2);

        fetch('/api/contract-risk/analyze-with-progress', {
            method: 'POST',
            body: formData
        })
        .then(response => {
            const reader = response.body.getReader();
            const decoder = new TextDecoder();

            function read() {
                reader.read().then(({ done, value }) => {
                    if (done) return;

                    const text = decoder.decode(value);
                    const lines = text.split('\n');

                    for (const line of lines) {
                        if (line.startsWith('data: ')) {
                            const data = JSON.parse(line.substring(6));

                            if (data.status === 'completed') {
                                document.getElementById('progress').textContent = '分析完成!';
                                document.getElementById('result').textContent =
                                    JSON.stringify(data, null, 2);
                            } else {
                                const percent = data.percentage.toFixed(1);
                                document.getElementById('progress').textContent =
                                    `进度: ${percent}% - ${data.current_file}`;
                            }
                        }
                    }

                    read();
                });
            }

            read();
        });
    </script>
</body>
</html>
```

## 性能优化建议

### 1. 并发控制

根据服务器性能调整并发数：

```python
# 低配服务器
max_concurrent = 2

# 中配服务器
max_concurrent = 3-5

# 高配服务器
max_concurrent = 8-10
```

### 2. 功能开关

根据需求启用功能：

```python
# 快速分析（仅规则引擎）
params = {
    "enable_ocr": False,
    "enable_ai": False,
    "enable_web_search": False,
    "enable_semantic": True
}

# 标准分析（规则+语义）
params = {
    "enable_ocr": True,
    "enable_ai": False,
    "enable_web_search": False,
    "enable_semantic": True
}

# 深度分析（全部功能）
params = {
    "enable_ocr": True,
    "enable_ai": True,
    "enable_web_search": True,
    "enable_semantic": True
}
```

### 3. 文件大小限制

- 单个文件最大：100MB
- 批量上传最多：50个文件
- 建议单个文件：< 10MB

## 系统能力查询

```python
# 查询系统能力
url = "http://localhost:8000/api/contract-risk/capabilities"
response = requests.get(url)
capabilities = response.json()

print("支持的格式:", capabilities['supported_formats'])
print("功能支持:", capabilities['features'])
print("系统限制:", capabilities['limits'])
```

## 注意事项

1. **OCR识别**：需要安装Tesseract OCR引擎
2. **AI分析**：需要配置AI服务
3. **网络搜索**：需要网络连接
4. **并发限制**：建议不超过10个并发
5. **文件清理**：分析完成后自动清理临时文件

## 故障排查

### OCR识别失败

```
检查项：
1. Tesseract是否安装
2. 语言包是否安装（chi_sim, eng）
3. 图片质量是否清晰
4. 图片格式是否支持
```

### AI分析失败

```
检查项：
1. AI服务是否配置
2. API密钥是否有效
3. 网络连接是否正常
4. 文本长度是否超限
```

### 网络搜索失败

```
检查项：
1. 网络连接是否正常
2. 搜索服务是否配置
3. 查询是否合法
```

## 更多信息

- 基础功能使用：`USAGE.md`
- 开发文档：`README.md`
- 测试用例：`tests/test_enhanced_analyzer.py`
