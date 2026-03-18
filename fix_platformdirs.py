import os
import sys
import site

def fix_platformdirs():
    """修复platformdirs模块的问题"""
    print("修复platformdirs问题...")
    
    # 找到platformdirs的位置
    site_packages = site.getsitepackages()[0]
    platformdirs_path = os.path.join(site_packages, "pip", "_vendor", "platformdirs", "windows.py")
    
    print(f"platformdirs路径: {platformdirs_path}")
    
    if not os.path.exists(platformdirs_path):
        print("platformdirs文件不存在")
        return False
    
    # 读取文件内容
    with open(platformdirs_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 备份原文件
    backup_path = platformdirs_path + ".backup"
    with open(backup_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"已备份原文件到: {backup_path}")
    
    # 修复get_win_folder_from_registry函数
    old_code = '''    def get_win_folder_from_registry(csidl_name: str) -> str:
        """Get folder from registry."""
        import winreg

        shell_folder_name = CSIDL_FOLDER_MAP[csidl_name]

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY)
        directory, _ = winreg.QueryValueEx(key, shell_folder_name)
        return directory'''
    
    new_code = '''    def get_win_folder_from_registry(csidl_name: str) -> str:
        """Get folder from registry."""
        import winreg
        import os

        shell_folder_name = CSIDL_FOLDER_MAP[csidl_name]

        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY)
            directory, _ = winreg.QueryValueEx(key, shell_folder_name)
            return directory
        except (FileNotFoundError, OSError):
            # 如果注册表读取失败，返回默认路径
            if csidl_name == "CSIDL_COMMON_APPDATA":
                return os.environ.get('ProgramData', 'C:\\\\ProgramData')
            elif csidl_name == "CSIDL_APPDATA":
                return os.environ.get('APPDATA', os.path.expanduser('~\\\\AppData\\\\Roaming'))
            elif csidl_name == "CSIDL_LOCAL_APPDATA":
                return os.environ.get('LOCALAPPDATA', os.path.expanduser('~\\\\AppData\\\\Local'))
            else:
                return 'C:\\\\ProgramData' '''
    
    if old_code in content:
        content = content.replace(old_code, new_code)
        
        # 写入修复后的文件
        with open(platformdirs_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print("✓ platformdirs已修复")
        return True
    else:
        print("未找到需要修复的代码")
        return False

def test_pip():
    """测试pip是否正常"""
    import subprocess
    
    print("\n测试pip...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "--version"],
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print(f"✓ pip正常: {result.stdout.strip()}")
        return True
    else:
        print(f"✗ pip异常: {result.stderr}")
        return False

def main():
    print("=== platformdirs修复工具 ===")
    print(f"Python版本: {sys.version}")
    print(f"Python路径: {sys.executable}")
    
    # 修复platformdirs
    if fix_platformdirs():
        # 测试pip
        if test_pip():
            print("\n修复成功！现在可以运行: pip install -r requirements.txt")
        else:
            print("\n修复后pip仍有问题")
    else:
        print("\n无法自动修复，建议:")
        print("1. 重新安装Python")
        print("2. 使用演示模式运行系统")

if __name__ == "__main__":
    main()
