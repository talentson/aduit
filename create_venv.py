import os
import sys
import subprocess
import venv

"""
创建虚拟环境并安装依赖的脚本
"""

def create_virtual_environment():
    """创建虚拟环境"""
    venv_dir = os.path.join(os.path.dirname(__file__), "venv")
    
    if not os.path.exists(venv_dir):
        print("创建虚拟环境...")
        venv.create(venv_dir, with_pip=True)
        print("虚拟环境创建成功！")
    else:
        print("虚拟环境已存在")
    
    return venv_dir

def get_pip_path(venv_dir):
    """获取pip路径"""
    if sys.platform == "win32":
        return os.path.join(venv_dir, "Scripts", "pip.exe")
    else:
        return os.path.join(venv_dir, "bin", "pip")

def install_dependencies(venv_dir):
    """安装依赖"""
    pip_path = get_pip_path(venv_dir)
    packages = [
        "fastapi",
        "uvicorn",
        "pandas",
        "python-docx",
        "PyPDF2",
        "xlrd"
    ]
    
    print("安装依赖...")
    for package in packages:
        print(f"安装 {package}...")
        try:
            result = subprocess.run(
                [pip_path, "install", package, "--no-input"],
                capture_output=True,
                text=True,
                timeout=120
            )
            if result.returncode == 0:
                print(f"✓ {package} 安装成功")
            else:
                print(f"✗ {package} 安装失败:")
                print(result.stderr)
        except Exception as e:
            print(f"✗ 安装 {package} 时出错: {e}")

def main():
    print("=== 审计系统环境配置 ===")
    print(f"当前Python版本: {sys.version}")
    print(f"当前目录: {os.getcwd()}")
    
    try:
        venv_dir = create_virtual_environment()
        install_dependencies(venv_dir)
        
        print("\n=== 配置完成 ===")
        print(f"虚拟环境路径: {venv_dir}")
        print("\n启动服务命令:")
        if sys.platform == "win32":
            print(f"{venv_dir}\\Scripts\\python.exe main.py")
        else:
            print(f"{venv_dir}/bin/python main.py")
        
        print("\n或者使用启动脚本:")
        print("1. 运行 start_server.bat (Windows)")
        print("2. 运行 python main.py (直接启动)")
        
    except Exception as e:
        print(f"配置过程中出错: {e}")
        print("\n如果遇到pip安装问题，请尝试以下方法:")
        print("1. 检查网络连接")
        print("2. 尝试使用 --user 标志: pip install --user fastapi uvicorn")
        print("3. 手动下载依赖包进行安装")
        print("4. 使用演示模式: 运行 launch_demo.bat")

if __name__ == "__main__":
    main()