import os
import sys
import subprocess

# 尝试安装fastapi和uvicorn
print('尝试安装FastAPI和Uvicorn...')

# 尝试不同的pip命令方式
try:
    # 方式1: 使用python -m pip
    print('尝试方式1: python -m pip install fastapi uvicorn')
    result = subprocess.run(
        [sys.executable, '-m', 'pip', 'install', 'fastapi', 'uvicorn'],
        capture_output=True,
        text=True,
        timeout=60
    )
    if result.returncode == 0:
        print('✓ 安装成功！')
    else:
        print('✗ 安装失败:', result.stderr[:200])
        
    # 方式2: 直接使用pip
    print('\n尝试方式2: pip install fastapi uvicorn')
    result = subprocess.run(
        ['pip', 'install', 'fastapi', 'uvicorn'],
        capture_output=True,
        text=True,
        timeout=60
    )
    if result.returncode == 0:
        print('✓ 安装成功！')
    else:
        print('✗ 安装失败:', result.stderr[:200])
        
    # 方式3: 使用--no-cache-dir选项
    print('\n尝试方式3: python -m pip install --no-cache-dir fastapi uvicorn')
    result = subprocess.run(
        [sys.executable, '-m', 'pip', 'install', '--no-cache-dir', 'fastapi', 'uvicorn'],
        capture_output=True,
        text=True,
        timeout=60
    )
    if result.returncode == 0:
        print('✓ 安装成功！')
    else:
        print('✗ 安装失败:', result.stderr[:200])
        
except Exception as e:
    print('✗ 安装过程出错:', str(e))

print('\n安装完成！')
