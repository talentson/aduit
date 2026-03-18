import subprocess
import sys

def install_package(package):
    print(f"安装 {package}...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", package, "--no-input"],
            capture_output=True,
            text=True,
            timeout=60
        )
        if result.returncode == 0:
            print(f"✓ {package} 安装成功")
            return True
        else:
            print(f"✗ {package} 安装失败:")
            print(result.stderr)
            return False
    except Exception as e:
        print(f"✗ 安装 {package} 时出错: {e}")
        return False

print("开始安装依赖...")
print(f"使用Python: {sys.executable}")

# 安装核心依赖
packages = [
    "fastapi",
    "uvicorn",
    "pandas",
    "python-docx",
    "PyPDF2",
    "xlrd"
]

for package in packages:
    install_package(package)

print("\n依赖安装完成！")
print("运行: python main.py 启动服务")