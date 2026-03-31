#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
审计工作平台 v4.0.0 - 环境检查脚本
检查系统环境、依赖、配置是否满足运行要求
"""

import os
import sys
import subprocess
import platform
import importlib
from pathlib import Path
from typing import Dict, List, Tuple

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))


class Colors:
    """终端颜色"""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_header(title: str):
    """打印标题"""
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{title}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'='*60}{Colors.END}\n")


def print_check(name: str, status: str, message: str = ""):
    """打印检查结果"""
    icons = {
        "pass": f"{Colors.GREEN}✓{Colors.END}",
        "fail": f"{Colors.RED}✗{Colors.END}",
        "warn": f"{Colors.YELLOW}⚠{Colors.END}",
        "info": f"{Colors.BLUE}ℹ{Colors.END}",
    }
    icon = icons.get(status, "•")
    print(f"  {icon} {name}")
    if message:
        print(f"    {Colors.YELLOW}{message}{Colors.END}")


def check_python_version() -> Tuple[bool, str]:
    """检查Python版本"""
    version = sys.version_info
    version_str = f"{version.major}.{version.minor}.{version.micro}"
    
    if version.major == 3 and version.minor >= 12:
        return True, f"Python {version_str}"
    else:
        return False, f"Python {version_str} (需要 3.12+)"


def check_pip() -> Tuple[bool, str]:
    """检查pip"""
    try:
        result = subprocess.run(
            ["pip", "--version"],
            capture_output=True,
            text=True,
            check=True
        )
        return True, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False, "pip未安装或不可用"


def check_git() -> Tuple[bool, str]:
    """检查Git"""
    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            check=True
        )
        return True, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False, "Git未安装（可选）"


def check_docker() -> Tuple[bool, str]:
    """检查Docker"""
    try:
        result = subprocess.run(
            ["docker", "--version"],
            capture_output=True,
            text=True,
            check=True
        )
        return True, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False, "Docker未安装（可选）"


def check_docker_compose() -> Tuple[bool, str]:
    """检查Docker Compose"""
    try:
        result = subprocess.run(
            ["docker-compose", "--version"],
            capture_output=True,
            text=True,
            check=True
        )
        return True, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False, "Docker Compose未安装（可选）"


def check_kubectl() -> Tuple[bool, str]:
    """检查kubectl"""
    try:
        result = subprocess.run(
            ["kubectl", "version", "--client"],
            capture_output=True,
            text=True,
            check=True
        )
        return True, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False, "kubectl未安装（可选）"


def check_virtualenv() -> Tuple[bool, str]:
    """检查虚拟环境"""
    venv_dir = PROJECT_ROOT / "venv"
    
    if venv_dir.exists():
        return True, f"虚拟环境存在: {venv_dir}"
    else:
        return False, f"虚拟环境不存在: {venv_dir}"


def check_dependencies() -> Tuple[bool, List[str]]:
    """检查Python依赖"""
    requirements_file = PROJECT_ROOT / "requirements.txt"
    
    if not requirements_file.exists():
        return False, ["requirements.txt文件不存在"]
    
    missing_deps = []
    critical_deps = [
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "pydantic",
        "passlib",
        "python-jose",
        "redis",
    ]
    
    for dep in critical_deps:
        try:
            importlib.import_module(dep.replace("-", "_"))
        except ImportError:
            missing_deps.append(dep)
    
    if missing_deps:
        return False, [f"缺少依赖: {', '.join(missing_deps)}"]
    
    return True, ["所有关键依赖已安装"]


def check_env_file() -> Tuple[bool, List[str]]:
    """检查环境配置文件"""
    env_file = PROJECT_ROOT / ".env"
    env_example = PROJECT_ROOT / ".env.example"
    
    issues = []
    
    if not env_file.exists():
        if env_example.exists():
            issues.append(".env文件不存在，但存在.env.example模板")
        else:
            issues.append(".env和.env.example都不存在")
        return False, issues
    
    # 检查关键配置
    with open(env_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    critical_keys = [
        "SECRET_KEY",
        "DATABASE_URL",
        "PORT",
    ]
    
    missing_keys = []
    for key in critical_keys:
        if f"{key}=" not in content:
            missing_keys.append(key)
    
    if missing_keys:
        issues.append(f".env缺少关键配置: {', '.join(missing_keys)}")
    
    # 检查默认密钥
    if "SECRET_KEY=your-super-secret-key-change-in-production" in content:
        issues.append("警告: 使用默认SECRET_KEY，生产环境必须修改！")
    
    if issues:
        return False, issues
    
    return True, [".env配置文件正常"]


def check_directories() -> Tuple[bool, List[str]]:
    """检查必要目录"""
    required_dirs = [
        "logs",
        "uploads",
        "data",
        "models",
    ]
    
    missing_dirs = []
    for dir_name in required_dirs:
        dir_path = PROJECT_ROOT / dir_name
        if not dir_path.exists():
            missing_dirs.append(dir_name)
    
    if missing_dirs:
        return False, [f"缺少目录: {', '.join(missing_dirs)}"]
    
    return True, ["所有必要目录存在"]


def check_system_resources() -> Tuple[bool, List[str]]:
    """检查系统资源"""
    warnings = []
    
    # 检查磁盘空间
    try:
        import shutil
        disk_usage = shutil.disk_usage(PROJECT_ROOT)
        free_gb = disk_usage.free / (1024 ** 3)
        
        if free_gb < 10:
            warnings.append(f"磁盘空间不足: {free_gb:.1f}GB 可用")
        else:
            warnings.append(f"磁盘空间充足: {free_gb:.1f}GB 可用")
    except Exception:
        warnings.append("无法检查磁盘空间")
    
    # 检查内存（仅Linux/Mac）
    if platform.system() in ["Linux", "Darwin"]:
        try:
            import psutil
            mem = psutil.virtual_memory()
            mem_gb = mem.total / (1024 ** 3)
            
            if mem_gb < 8:
                warnings.append(f"内存不足: {mem_gb:.1f}GB")
            else:
                warnings.append(f"内存充足: {mem_gb:.1f}GB")
        except ImportError:
            warnings.append("psutil未安装，无法检查内存")
    
    return True, warnings


def check_database() -> Tuple[bool, str]:
    """检查数据库"""
    env_file = PROJECT_ROOT / ".env"
    
    if not env_file.exists():
        return False, ".env文件不存在"
    
    # 读取数据库配置
    with open(env_file, 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith("DATABASE_URL="):
                db_url = line.strip().split("=", 1)[1]
                
                if "sqlite" in db_url:
                    return True, "使用SQLite数据库"
                elif "postgresql" in db_url:
                    # 检查PostgreSQL是否可访问
                    try:
                        import sqlalchemy
                        engine = sqlalchemy.create_engine(db_url)
                        with engine.connect() as conn:
                            conn.execute(sqlalchemy.text("SELECT 1"))
                        return True, "PostgreSQL数据库连接正常"
                    except Exception as e:
                        return False, f"PostgreSQL连接失败: {str(e)}"
                else:
                    return True, f"使用数据库: {db_url.split(':')[0]}"
    
    return False, "DATABASE_URL未配置"


def check_redis() -> Tuple[bool, str]:
    """检查Redis（可选）"""
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, decode_responses=True)
        r.ping()
        return True, "Redis连接正常"
    except Exception:
        return False, "Redis未运行（可选）"


def check_port_availability() -> Tuple[bool, List[str]]:
    """检查端口可用性"""
    import socket
    
    ports_to_check = [8080, 5432, 6379]
    unavailable_ports = []
    
    for port in ports_to_check:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('localhost', port))
        sock.close()
        
        if result == 0:
            unavailable_ports.append(port)
    
    if unavailable_ports:
        return False, [f"端口已被占用: {', '.join(map(str, unavailable_ports))}"]
    
    return True, ["所有端口可用"]


def main():
    """主函数"""
    print_header("审计工作平台 v4.0.0 - 环境检查")
    
    all_passed = True
    checks = []
    
    # 1. 系统环境检查
    print_header("1. 系统环境检查")
    
    checks.append(("Python版本", check_python_version()))
    checks.append(("pip", check_pip()))
    checks.append(("Git", check_git()))
    checks.append(("Docker", check_docker()))
    checks.append(("Docker Compose", check_docker_compose()))
    checks.append(("kubectl", check_kubectl()))
    
    # 2. Python环境检查
    print_header("2. Python环境检查")
    
    checks.append(("虚拟环境", check_virtualenv()))
    passed, messages = check_dependencies()
    for msg in messages:
        checks.append(("Python依赖", (passed, msg)))
    
    # 3. 配置文件检查
    print_header("3. 配置文件检查")
    
    passed, messages = check_env_file()
    for msg in messages:
        checks.append(("环境配置", (passed, msg)))
    
    # 4. 目录检查
    print_header("4. 目录检查")
    
    passed, messages = check_directories()
    for msg in messages:
        checks.append(("必要目录", (passed, msg)))
    
    # 5. 服务依赖检查
    print_header("5. 服务依赖检查")
    
    checks.append(("数据库", check_database()))
    checks.append(("Redis", check_redis()))
    checks.append(("端口可用性", check_port_availability()))
    
    # 6. 系统资源检查
    print_header("6. 系统资源检查")
    
    passed, messages = check_system_resources()
    for msg in messages:
        checks.append(("系统资源", (passed, msg)))
    
    # 打印结果
    print_header("检查结果汇总")
    
    for name, (passed, message) in checks:
        if isinstance(message, list):
            for msg in message:
                if "警告" in msg or "不足" in msg:
                    print_check(name, "warn", msg)
                else:
                    print_check(name, "pass" if passed else "fail", msg)
        else:
            print_check(name, "pass" if passed else "fail", message)
        
        if not passed and "警告" not in str(message):
            all_passed = False
    
    # 总结
    print("\n" + "="*60)
    if all_passed:
        print(f"{Colors.GREEN}✓ 所有检查通过！环境已就绪。{Colors.END}")
        print(f"\n运行以下命令启动服务:")
        print(f"  Linux/Mac: bash scripts/start_all_services.sh")
        print(f"  Windows:   scripts\\start_all_services.bat")
    else:
        print(f"{Colors.RED}✗ 部分检查未通过，请修复上述问题。{Colors.END}")
        print(f"\n参考文档: docs/DEPLOYMENT_GUIDE.md")
    print("="*60 + "\n")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
