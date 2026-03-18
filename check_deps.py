import sys

def check_dependencies():
    """检查依赖是否安装成功"""
    print("检查依赖安装状态...")
    
    packages = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("pandas", "Pandas"),
        ("docx", "python-docx"),
        ("pypdf", "PyPDF"),
        ("jinja2", "Jinja2"),
        ("requests", "Requests"),
        ("bs4", "BeautifulSoup4"),
    ]
    
    installed = []
    missing = []
    
    for module, name in packages:
        try:
            __import__(module)
            installed.append(name)
            print(f"✓ {name}")
        except ImportError:
            missing.append(name)
            print(f"✗ {name}")
    
    print(f"\n已安装: {len(installed)}/{len(packages)}")
    
    if missing:
        print(f"缺失: {', '.join(missing)}")
        return False
    
    return True

if __name__ == "__main__":
    if check_dependencies():
        print("\n所有依赖已安装！")
        print("可以运行: python main.py")
    else:
        print("\n部分依赖缺失，请重新安装")
