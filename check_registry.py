import winreg
import os

def check_registry():
    """检查Windows注册表中的ProgramData路径"""
    print("检查Windows注册表配置...")
    
    try:
        # 检查注册表中的ProgramData路径
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
        )
        
        try:
            value, _ = winreg.QueryValueEx(key, "Common AppData")
            print(f"Common AppData: {value}")
            print(f"路径存在: {os.path.exists(value)}")
        except Exception as e:
            print(f"读取Common AppData失败: {e}")
        
        winreg.CloseKey(key)
        
    except Exception as e:
        print(f"打开注册表失败: {e}")
    
    # 检查环境变量
    print(f"\n环境变量ProgramData: {os.environ.get('ProgramData', '未设置')}")
    print(f"环境变量ALLUSERSPROFILE: {os.environ.get('ALLUSERSPROFILE', '未设置')}")
    
    # 检查实际路径
    common_paths = [
        r"C:\ProgramData",
        r"C:\Users\Public",
        os.environ.get('ProgramData', ''),
        os.environ.get('ALLUSERSPROFILE', '')
    ]
    
    print("\n检查常见路径:")
    for path in common_paths:
        if path:
            exists = os.path.exists(path)
            print(f"{path}: {'存在' if exists else '不存在'}")

if __name__ == "__main__":
    check_registry()
