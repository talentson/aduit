#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
审计工作平台 v4.1.0 - 智能启动器

功能：
- 自动环境检测与修复
- 智能依赖管理
- AI服务降级策略
- 数据库自动初始化
- 进度可视化
- 错误自动诊断

使用方法：
    python app/smart_launcher.py

特点：
- 优雅降级：即使部分组件失败也能启动
- 快速启动：优先使用云端API，本地模型可选
- 自动修复：自动解决常见启动问题
"""

import os
import sys
import subprocess
import platform
import socket
import time
import requests
import secrets
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))


@dataclass
class CheckResult:
    """检查结果"""
    name: str
    success: bool
    message: str
    critical: bool = True  # 是否关键组件
    auto_fixed: bool = False  # 是否自动修复
    details: str = ""  # 详细信息


class Colors:
    """终端颜色"""
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    END = "\033[0m"
    BOLD = "\033[1m"


class SmartLauncher:
    """智能启动器"""

    def __init__(self):
        self.results: List[CheckResult] = []
        self.start_time = datetime.now()
        self.issues_found: List[str] = []
        self.warnings: List[str] = []

    def run(self):
        """执行启动流程"""
        self._print_header()

        # 1. 执行所有检查
        self._run_checks()

        # 2. 显示诊断报告
        self._show_diagnosis()

        # 3. 尝试自动修复
        if self._can_auto_fix():
            self._auto_fix()

        # 4. 显示启动摘要
        self._show_summary()

        # 5. 检查是否可以启动
        if not self._can_start():
            print(f"\n{Colors.RED}启动失败，请解决上述问题后重试{Colors.END}")
            sys.exit(1)

        # 6. 启动服务
        print(f"\n{Colors.GREEN}准备启动服务...{Colors.END}")
        self._start_service()

    def _print_header(self):
        """打印启动头"""
        from app.core.version import VERSION

        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}{Colors.CYAN}审计工作平台 v{VERSION} - 智能启动器{Colors.END}")
        print("=" * 70)
        print(f"{Colors.CYAN}启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}{Colors.END}\n")

    def _run_checks(self):
        """运行所有检查"""
        checks = [
            ("Python环境", self._check_python),
            ("虚拟环境", self._check_venv),
            ("环境配置", self._check_env),
            ("依赖包", self._check_deps),
            ("数据库", self._check_database),
            ("AI服务", self._check_ai_service),
            ("安全配置", self._check_security),
            ("端口可用性", self._check_port),
        ]

        total = len(checks)
        for idx, (name, check_func) in enumerate(checks, 1):
            print(f"{Colors.CYAN}[{idx}/{total}] {name}...{Colors.END}", end=" ")

            try:
                result = check_func()
                self.results.append(result)

                if result.success:
                    print(f"{Colors.GREEN}✓{Colors.END} {result.message}")
                else:
                    if result.critical:
                        print(f"{Colors.RED}✗{Colors.END} {result.message}")
                        self.issues_found.append(result.name)
                    else:
                        print(f"{Colors.YELLOW}⚠{Colors.END} {result.message}")
                        self.warnings.append(result.name)

                if result.details:
                    print(f"    {Colors.CYAN}→ {result.details}{Colors.END}")

            except Exception as e:
                error_msg = f"检查失败: {str(e)}"
                print(f"{Colors.RED}✗{Colors.END} {error_msg}")
                self.results.append(CheckResult(
                    name=name,
                    success=False,
                    message=error_msg,
                    critical=True
                ))
                self.issues_found.append(name)

            # 进度条
            progress = int((idx / total) * 50)
            print(f"{Colors.BLUE}{'█' * progress}{'░' * (50 - progress)}{Colors.END}", end="\r")

        print(f"\n{Colors.BLUE}{'█' * 50}{Colors.END}")  # 完成进度条

    def _check_python(self) -> CheckResult:
        """检查Python版本"""
        version = sys.version_info
        version_str = f"{version.major}.{version.minor}.{version.micro}"

        if version.major == 3 and version.minor >= 12:
            return CheckResult(
                name="Python环境",
                success=True,
                message=f"Python {version_str} ✓",
                critical=True,
                details=f"路径: {sys.executable}"
            )
        else:
            return CheckResult(
                name="Python环境",
                success=False,
                message=f"需要Python 3.12+, 当前 {version_str}",
                critical=True,
                details="请从 https://python.org 下载安装"
            )

    def _check_venv(self) -> CheckResult:
        """检查虚拟环境"""
        in_venv = hasattr(sys, 'real_prefix') or (
            hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix
        )

        if in_venv:
            return CheckResult(
                name="虚拟环境",
                success=True,
                message=f"虚拟环境已激活 ({Path(sys.prefix).name})",
                critical=False,
                details=f"路径: {sys.prefix}"
            )
        else:
            # 不在虚拟环境中，但不是关键问题
            return CheckResult(
                name="虚拟环境",
                success=True,
                message="未使用虚拟环境（可选）",
                critical=False,
                details="建议使用虚拟环境隔离依赖"
            )

    def _check_env(self) -> CheckResult:
        """检查环境配置"""
        env_file = PROJECT_ROOT / ".env"
        env_example = PROJECT_ROOT / ".env.example"

        if not env_file.exists():
            # 尝试从模板创建
            if env_example.exists():
                import shutil
                shutil.copy(env_example, env_file)
                return CheckResult(
                    name="环境配置",
                    success=True,
                    message="已自动创建.env文件",
                    critical=True,
                    auto_fixed=True,
                    details="请根据需要修改配置"
                )
            else:
                return CheckResult(
                    name="环境配置",
                    success=False,
                    message=".env.example文件不存在",
                    critical=True,
                    details="请手动创建.env文件"
                )
        else:
            return CheckResult(
                name="环境配置",
                success=True,
                message=".env文件存在",
                critical=True,
                details=f"路径: {env_file}"
            )

    def _check_deps(self) -> CheckResult:
        """检查依赖包"""
        try:
            import fastapi
            import uvicorn
            import sqlalchemy

            return CheckResult(
                name="依赖包",
                success=True,
                message="核心依赖已安装",
                critical=True,
                details=f"FastAPI {fastapi.__version__}, Uvicorn {uvicorn.__version__}"
            )
        except ImportError as e:
            # 尝试自动安装
            print(f"\n{Colors.YELLOW}正在自动安装依赖包...{Colors.END}")
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                    capture_output=True,
                    text=True,
                    timeout=300  # 5分钟超时
                )

                if result.returncode == 0:
                    return CheckResult(
                        name="依赖包",
                        success=True,
                        message="依赖包自动安装完成",
                        critical=True,
                        auto_fixed=True
                    )
                else:
                    return CheckResult(
                        name="依赖包",
                        success=False,
                        message="依赖包安装失败",
                        critical=True,
                        details=result.stderr[:200] if result.stderr else "未知错误"
                    )

            except subprocess.TimeoutExpired:
                return CheckResult(
                    name="依赖包",
                    success=False,
                    message="依赖包安装超时",
                    critical=True,
                    details="请手动执行: pip install -r requirements.txt"
                )

    def _check_database(self) -> CheckResult:
        """检查数据库"""
        db_file = PROJECT_ROOT / "audit_system.db"

        if not db_file.exists() or db_file.stat().st_size < 1000:
            # 尝试自动初始化
            print(f"\n{Colors.YELLOW}正在初始化数据库...{Colors.END}")
            try:
                init_script = PROJECT_ROOT / "init_database.py"
                result = subprocess.run(
                    [sys.executable, str(init_script)],
                    capture_output=True,
                    text=True,
                    timeout=60
                )

                if result.returncode == 0 and db_file.exists():
                    return CheckResult(
                        name="数据库",
                        success=True,
                        message="数据库自动初始化完成",
                        critical=True,
                        auto_fixed=True,
                        details=f"路径: {db_file}"
                    )
                else:
                    return CheckResult(
                        name="数据库",
                        success=False,
                        message="数据库初始化失败",
                        critical=True,
                        details=result.stderr[:200] if result.stderr else "未知错误"
                    )

            except subprocess.TimeoutExpired:
                return CheckResult(
                    name="数据库",
                    success=False,
                    message="数据库初始化超时",
                    critical=True,
                    details="请手动执行: python init_database.py"
                )
        else:
            return CheckResult(
                name="数据库",
                success=True,
                message="数据库已存在",
                critical=True,
                details=f"大小: {db_file.stat().st_size / 1024 / 1024:.2f} MB"
            )

    def _check_ai_service(self) -> CheckResult:
        """检查AI服务 - 支持降级"""
        # 1. 检查本地Ollama
        ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        try:
            response = requests.get(f"{ollama_host}/api/tags", timeout=2)
            if response.status_code == 200:
                models = response.json().get("models", [])
                model_names = [m.get("name", "") for m in models]

                if any("qwen" in m.lower() for m in model_names):
                    return CheckResult(
                        name="AI服务",
                        success=True,
                        message="本地Ollama服务可用",
                        critical=False,
                        details=f"模型: {model_names[0] if model_names else '无'}"
                    )
        except Exception:
            pass

        # 2. 检查云端API
        has_cloud_api = (
            os.getenv("OPENAI_API_KEY") or
            os.getenv("DEEPSEEK_API_KEY") or
            os.getenv("MOONSHOT_API_KEY")
        )

        if has_cloud_api:
            return CheckResult(
                name="AI服务",
                success=True,
                message="使用云端API服务",
                critical=False,
                details="AI功能完整"
            )

        # 3. 降级到规则引擎
        return CheckResult(
            name="AI服务",
            success=True,
            message="使用规则引擎（AI功能受限）",
            critical=False,
            details="建议配置Ollama或云端API以获得完整AI功能"
        )

    def _check_security(self) -> CheckResult:
        """检查安全配置"""
        issues = []

        # 1. 检查默认密钥
        secret_key = os.getenv("SECRET_KEY", "")
        if secret_key == "your-super-secret-key-change-in-production":
            issues.append("使用了默认SECRET_KEY")

        # 2. 检查DEBUG模式
        debug_mode = os.getenv("DEBUG_MODE", "false").lower() == "true"
        if debug_mode and os.getenv("ENVIRONMENT") == "production":
            issues.append("生产环境开启了DEBUG_MODE")

        # 3. 检查CORS
        cors_origins = os.getenv("CORS_ORIGINS", "")
        if "*" in cors_origins and not debug_mode:
            issues.append("CORS配置了通配符")

        if issues:
            return CheckResult(
                name="安全配置",
                success=False,
                message=f"发现{len(issues)}个安全问题",
                critical=True,
                details=", ".join(issues)
            )
        else:
            return CheckResult(
                name="安全配置",
                success=True,
                message="安全配置验证通过",
                critical=True,
                details="无发现安全问题"
            )

    def _check_port(self) -> CheckResult:
        """检查端口可用性"""
        default_port = int(os.getenv("PORT", "8080"))
        available_ports = []

        for port in range(default_port, default_port + 100):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(("127.0.0.1", port))
                available_ports.append(port)
                break
            except OSError:
                continue

        if available_ports:
            port = available_ports[0]
            if port == default_port:
                return CheckResult(
                    name="端口可用性",
                    success=True,
                    message=f"端口{port}可用",
                    critical=True
                )
            else:
                return CheckResult(
                    name="端口可用性",
                    success=True,
                    message=f"端口{default_port}被占用,使用端口{port}",
                    critical=True,
                    details=f"默认端口{default_port}被其他程序占用"
                )
        else:
            return CheckResult(
                name="端口可用性",
                success=False,
                message="无法找到可用端口",
                critical=True,
                details=f"端口{default_port}-{default_port+99}均被占用"
            )

    def _show_diagnosis(self):
        """显示诊断报告"""
        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}{Colors.CYAN}启动诊断报告{Colors.END}")
        print("=" * 70)

        # 统计
        total = len(self.results)
        passed = sum(1 for r in self.results if r.success)
        failed = total - passed

        print(f"\n检查结果: {Colors.GREEN}{passed}个通过{Colors.END}, {Colors.RED}{failed}个失败{Colors.END}")

        if self.issues_found:
            print(f"\n{Colors.RED}关键问题:{Colors.END}")
            for issue in self.issues_found:
                print(f"  ✗ {issue}")

        if self.warnings:
            print(f"\n{Colors.YELLOW}警告:{Colors.END}")
            for warning in self.warnings:
                print(f"  ⚠ {warning}")

        auto_fixed = sum(1 for r in self.results if r.auto_fixed)
        if auto_fixed > 0:
            print(f"\n{Colors.GREEN}自动修复: {auto_fixed}个问题已自动修复{Colors.END}")

        print()

    def _can_auto_fix(self) -> bool:
        """检查是否可以自动修复"""
        # 安全配置问题需要手动修复
        security_check = next((r for r in self.results if r.name == "安全配置" and not r.success), None)
        if security_check:
            return True  # 可以生成安全密钥

        return False

    def _auto_fix(self):
        """自动修复问题"""
        print(f"\n{Colors.YELLOW}尝试自动修复...{Colors.END}\n")

        # 1. 修复安全配置
        security_check = next((r for r in self.results if r.name == "安全配置" and not r.success), None)
        if security_check:
            self._fix_security_config()

        print(f"\n{Colors.GREEN}自动修复完成{Colors.END}")

    def _fix_security_config(self):
        """修复安全配置"""
        print(f"{Colors.CYAN}生成安全密钥...{Colors.END}")

        # 生成SECRET_KEY
        secret_key = secrets.token_urlsafe(32)
        print(f"  SECRET_KEY: {secret_key[:20]}...")

        # 生成FERNET_KEY
        try:
            from cryptography.fernet import Fernet
            fernet_key = Fernet.generate_key().decode()
            print(f"  FERNET_KEY: {fernet_key[:20]}...")
        except ImportError:
            fernet_key = secrets.token_urlsafe(44)
            print(f"  FERNET_KEY: {fernet_key[:20]}... (fallback)")

        # 生成AES_ENCRYPTION_KEY
        import base64
        aes_key = base64.b64encode(os.urandom(32)).decode()
        print(f"  AES_ENCRYPTION_KEY: {aes_key[:20]}...")

        # 更新.env文件
        env_file = PROJECT_ROOT / ".env"
        env_content = env_file.read_text()

        # 替换默认密钥
        if "SECRET_KEY=your-super-secret-key-change-in-production" in env_content:
            env_content = env_content.replace(
                "SECRET_KEY=your-super-secret-key-change-in-production",
                f"SECRET_KEY={secret_key}"
            )

        if "FERNET_KEY=" in env_content and env_content.count("FERNET_KEY=") == 1:
            env_content = re.sub(
                r"FERNET_KEY=.*",
                f"FERNET_KEY={fernet_key}",
                env_content
            )

        if "AES_ENCRYPTION_KEY=" in env_content and env_content.count("AES_ENCRYPTION_KEY=") == 1:
            env_content = re.sub(
                r"AES_ENCRYPTION_KEY=.*",
                f"AES_ENCRYPTION_KEY={aes_key}",
                env_content
            )

        # 写回文件
        env_file.write_text(env_content)

        # 重新加载环境变量
        from dotenv import load_dotenv
        load_dotenv(env_file)

        print(f"{Colors.GREEN}✓ 安全密钥已生成并保存到.env文件{Colors.END}\n")

    def _show_summary(self):
        """显示启动摘要"""
        elapsed = (datetime.now() - self.start_time).total_seconds()

        print("=" * 70)
        print(f"{Colors.BOLD}{Colors.CYAN}启动摘要{Colors.END}")
        print("=" * 70)
        print(f"检查耗时: {elapsed:.2f}秒")
        print(f"发现问题: {len(self.issues_found)}个")
        print(f"警告信息: {len(self.warnings)}个")
        print()

        # AI服务说明
        ai_check = next((r for r in self.results if r.name == "AI服务"), None)
        if ai_check:
            print(f"AI服务状态: {ai_check.message}")
            if ai_check.details:
                print(f"  → {ai_check.details}")
            print()

        # 安全建议
        if self.issues_found:
            print(f"{Colors.YELLOW}建议:{Colors.END}")
            for issue in self.issues_found:
                print(f"  • 请解决 '{issue}' 问题")
            print()

    def _can_start(self) -> bool:
        """检查是否可以启动"""
        # 只有关键组件失败才阻止启动
        critical_failures = [r for r in self.results if not r.success and r.critical]

        # 安全配置问题需要修复
        if any(r.name == "安全配置" for r in critical_failures):
            # 运行自动修复
            self._fix_security_config()
            critical_failures = [r for r in critical_failures if r.name != "安全配置"]

        return len(critical_failures) == 0

    def _find_available_port(self) -> int:
        """查找可用端口"""
        default_port = int(os.getenv("PORT", "8080"))

        for port in range(default_port, default_port + 100):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue

        return default_port

    def _start_service(self):
        """启动服务"""
        port = self._find_available_port()

        print(f"{Colors.BOLD}{Colors.GREEN}服务信息:{Colors.END}")
        print(f"  服务地址: {Colors.BLUE}http://127.0.0.1:{port}{Colors.END}")
        print(f"  API文档:  {Colors.BLUE}http://127.0.0.1:{port}/docs{Colors.END}")
        print(f"  健康检查: {Colors.BLUE}http://127.0.0.1:{port}/health{Colors.END}")
        print()

        # 延迟打开浏览器
        def open_browser_delayed():
            time.sleep(3)
            try:
                import webbrowser
                webbrowser.open(f"http://127.0.0.1:{port}")
            except Exception:
                pass

        import threading
        threading.Thread(target=open_browser_delayed, daemon=True).start()

        print(f"{Colors.YELLOW}提示: 按 Ctrl+C 停止服务{Colors.END}\n")

        # 设置环境变量
        os.environ["PORT"] = str(port)

        # 启动uvicorn
        try:
            subprocess.run([
                sys.executable, "-m", "uvicorn",
                "app.main:app",
                "--host", "127.0.0.1",
                "--port", str(port),
                "--reload"  # 开发模式自动重载
            ])
        except KeyboardInterrupt:
            print(f"\n{Colors.YELLOW}服务已停止{Colors.END}")
        except Exception as e:
            print(f"\n{Colors.RED}服务启动失败: {e}{Colors.END}")
            sys.exit(1)


def main():
    """主函数"""
    # Windows UTF-8 编码
    if platform.system() == "Windows":
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    # 导入正则表达式模块
    import re

    # 创建并运行启动器
    launcher = SmartLauncher()
    launcher.run()


if __name__ == "__main__":
    main()
