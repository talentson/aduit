import os
import sys
import subprocess
import tempfile

def fix_pip_config():
    """修复pip配置问题"""
    print("尝试修复pip配置问题...")
    
    # 方法1: 创建pip配置目录
    pip_config_dir = os.path.expanduser("~/.pip")
    pip_config_file = os.path.join(pip_config_dir, "pip.ini")
    
    if not os.path.exists(pip_config_dir):
        os.makedirs(pip_config_dir)
        print(f"创建pip配置目录: {pip_config_dir}")
    
    # 创建空的pip配置文件
    if not os.path.exists(pip_config_file):
        with open(pip_config_file, 'w') as f:
            f.write("[global]\n")
            f.write("timeout = 60\n")
            f.write("index-url = https://pypi.org/simple\n")
        print(f"创建pip配置文件: {pip_config_file}")
    
    # 方法2: 设置环境变量
    os.environ['PIP_CONFIG_FILE'] = pip_config_file
    print(f"设置环境变量 PIP_CONFIG_FILE: {pip_config_file}")
    
    # 方法3: 创建虚拟环境
    print("\n尝试创建虚拟环境...")
    venv_dir = os.path.join(os.path.dirname(__file__), "venv")
    
    if not os.path.exists(venv_dir):
        try:
            import venv
            venv.create(venv_dir, with_pip=False)
            print(f"创建虚拟环境: {venv_dir}")
        except Exception as e:
            print(f"创建虚拟环境失败: {e}")
    
    return pip_config_file

def install_with_subprocess():
    """使用subprocess安装依赖"""
    print("\n尝试使用subprocess安装依赖...")
    
    packages = [
        "fastapi",
        "uvicorn", 
        "pandas",
        "python-multipart",
        "openpyxl",
        "python-docx",
        "pypdf",
        "pydantic",
        "jinja2",
        "requests",
        "beautifulsoup4",
        "lxml"
    ]
    
    for package in packages:
        print(f"\n安装 {package}...")
        try:
            # 使用环境变量绕过配置文件
            env = os.environ.copy()
            env['PIP_CONFIG_FILE'] = os.path.expanduser("~/.pip/pip.ini")
            
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package, "--no-input", "--no-cache-dir"],
                capture_output=True,
                text=True,
                timeout=120,
                env=env
            )
            
            if result.returncode == 0:
                print(f"✓ {package} 安装成功")
            else:
                print(f"✗ {package} 安装失败:")
                print(result.stderr[-500:] if len(result.stderr) > 500 else result.stderr)
        except Exception as e:
            print(f"✗ 安装 {package} 时出错: {e}")

def main():
    print("=== pip配置修复工具 ===")
    print(f"Python版本: {sys.version}")
    print(f"Python路径: {sys.executable}")
    
    # 修复pip配置
    pip_config_file = fix_pip_config()
    
    # 尝试安装依赖
    install_with_subprocess()
    
    print("\n=== 修复完成 ===")
    print(f"pip配置文件: {pip_config_file}")
    print("\n如果仍有问题，请尝试:")
    print("1. 以管理员身份运行此脚本")
    print("2. 手动下载wheel文件进行安装")
    print("3. 使用演示模式运行系统")

if __name__ == "__main__":
    main()
