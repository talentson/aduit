import os
import sys
import subprocess

# 依赖列表
deps = [
    'fastapi==0.109.0',
    'uvicorn==0.27.0',
    'python-multipart==0.0.6',
    'pandas==2.2.0',
    'openpyxl==3.1.2',
    'python-docx==1.1.0',
    'pypdf==3.17.4',
    'pydantic==2.5.3',
    'jinja2==3.1.3',
    'requests==2.31.0',
    'beautifulsoup4==4.12.3',
    'lxml==5.1.0'
]

print('开始安装依赖...')

for dep in deps:
    print(f'安装: {dep}')
    try:
        # 尝试使用pip安装
        result = subprocess.run(
            [sys.executable, '-m', 'pip', 'install', dep],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print(f'✓ 安装成功: {dep}')
        else:
            print(f'✗ 安装失败: {dep}')
            print(f'错误信息: {result.stderr}')
    except Exception as e:
        print(f'✗ 安装失败: {dep}')
        print(f'错误: {e}')

print('\n依赖安装完成！')