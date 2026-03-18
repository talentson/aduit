import os
import sys

def fix_platformdirs():
    """修复platformdirs模块的问题"""
    print("修复platformdirs问题...")
    
    platformdirs_path = r"C:\Users\talen\AppData\Local\Programs\Python\Python314\Lib\site-packages\pip\_vendor\platformdirs\windows.py"
    
    if not os.path.exists(platformdirs_path):
        print(f"文件不存在: {platformdirs_path}")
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
        
        with open(platformdirs_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print("✓ platformdirs已修复")
        return True
    else:
        print("未找到需要修复的代码，尝试其他方法...")
        
        # 尝试查找并修复其他可能的形式
        if "winreg.QueryValueEx(key, shell_folder_name)" in content:
            # 在函数中添加try-except
            lines = content.split('\n')
            new_lines = []
            in_function = False
            indent_count = 0
            
            for i, line in enumerate(lines):
                new_lines.append(line)
                
                if 'def get_win_folder_from_registry' in line:
                    in_function = True
                    indent_count = len(line) - len(line.lstrip())
                
                if in_function and 'winreg.QueryValueEx(key, shell_folder_name)' in line:
                    # 获取缩进
                    base_indent = ' ' * (indent_count + 4)
                    
                    # 在这行之前添加try
                    new_lines.insert(len(new_lines) - 1, base_indent + 'try:')
                    
                    # 修改当前行的缩进
                    new_lines[-1] = ' ' * (indent_count + 8) + line.strip()
                    
                    # 添加except块
                    new_lines.append(' ' * (indent_count + 4) + 'except (FileNotFoundError, OSError):')
                    new_lines.append(' ' * (indent_count + 8) + 'return os.environ.get("ProgramData", "C:\\\\ProgramData")')
                    
                    in_function = False
            
            content = '\n'.join(new_lines)
            
            with open(platformdirs_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            print("✓ platformdirs已修复(方法2)")
            return True
        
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
    
    if fix_platformdirs():
        if test_pip():
            print("\n✓ 修复成功！现在可以运行: pip install -r requirements.txt")
        else:
            print("\n修复后pip仍有问题")
    else:
        print("\n无法自动修复")

if __name__ == "__main__":
    main()
