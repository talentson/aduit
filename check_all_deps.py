import importlib

def check_module(module_name, package_name):
    """检查模块是否可用"""
    try:
        mod = importlib.import_module(module_name)
        version = getattr(mod, '__version__', 'unknown')
        print(f"✓ {package_name}: {version}")
        return True
    except ImportError as e:
        print(f"✗ {package_name}: {e}")
        return False

print("检查所有依赖...")
modules = [
    ("fastapi", "FastAPI"),
    ("uvicorn", "Uvicorn"),
    ("pandas", "Pandas"),
    ("docx", "python-docx"),
    ("pypdf", "PyPDF"),
    ("jinja2", "Jinja2"),
    ("requests", "Requests"),
    ("bs4", "BeautifulSoup4"),
    ("openpyxl", "OpenPyXL"),
]

installed = 0
for module, name in modules:
    if check_module(module, name):
        installed += 1

print(f"\n已安装: {installed}/{len(modules)}")
