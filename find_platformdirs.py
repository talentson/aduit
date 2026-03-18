import os
import sys
import site

def find_platformdirs():
    """查找platformdirs文件"""
    print("查找platformdirs文件...")
    
    # 获取所有site-packages路径
    site_paths = site.getsitepackages()
    print(f"site-packages路径: {site_paths}")
    
    # 搜索platformdirs
    for site_path in site_paths:
        # 尝试多种可能的路径
        possible_paths = [
            os.path.join(site_path, "pip", "_vendor", "platformdirs", "windows.py"),
            os.path.join(site_path, "pip", "_vendor", "platformdirs", "Windows.py"),
            os.path.join(site_path, "platformdirs", "windows.py"),
            os.path.join(site_path, "platformdirs", "Windows.py"),
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                print(f"找到platformdirs: {path}")
                return path
    
    # 在Python安装目录中搜索
    python_dir = os.path.dirname(sys.executable)
    lib_dir = os.path.join(python_dir, "Lib", "site-packages")
    
    possible_paths = [
        os.path.join(lib_dir, "pip", "_vendor", "platformdirs", "windows.py"),
        os.path.join(lib_dir, "platformdirs", "windows.py"),
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            print(f"找到platformdirs: {path}")
            return path
    
    print("未找到platformdirs文件")
    return None

def list_pip_files():
    """列出pip相关文件"""
    print("\n列出pip相关目录:")
    
    python_dir = os.path.dirname(sys.executable)
    lib_dir = os.path.join(python_dir, "Lib", "site-packages")
    
    pip_dir = os.path.join(lib_dir, "pip")
    if os.path.exists(pip_dir):
        print(f"pip目录: {pip_dir}")
        
        vendor_dir = os.path.join(pip_dir, "_vendor")
        if os.path.exists(vendor_dir):
            print(f"vendor目录: {vendor_dir}")
            
            platformdirs_dir = os.path.join(vendor_dir, "platformdirs")
            if os.path.exists(platformdirs_dir):
                print(f"platformdirs目录: {platformdirs_dir}")
                print("文件列表:")
                for f in os.listdir(platformdirs_dir):
                    print(f"  - {f}")

if __name__ == "__main__":
    find_platformdirs()
    list_pip_files()
