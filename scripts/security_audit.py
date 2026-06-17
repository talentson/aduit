#!/usr/bin/env python3
"""Enhanced security audit script for the audit system.

Scans for:
- Hardcoded secrets and credentials
- File permissions issues
- CSRF/XSS protection validation
- Rate limiting coverage
- SQL injection risks
- Dependency safety

Generates a comprehensive security report.

Usage:
    python scripts/security_audit.py
    python scripts/security_audit.py --json report.json
    python scripts/security_audit.py --html security_report.html
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".tox",
             ".mypy_cache", "资源收集", "doc", "pdf", "docx", "data",
             "output", "test_outputs", ".pytest_cache", ".eggs"}

SECRET_PATTERNS = [
    (r'password\s*=\s*["\'][^"\']{3,}["\']', "硬编码密码"),
    (r'secret\s*=\s*["\'][^"\']{3,}["\']', "硬编码密钥(secret)"),
    (r'api_key\s*=\s*["\'][^"\']{3,}["\']', "硬编码API Key"),
    (r'token\s*=\s*["\'][^"\']{10,}["\']', "硬编码Token"),
    (r'Bearer\s+[\w\-\.]{20,}', "硬编码Bearer Token"),
    (r'sk-[a-zA-Z0-9]{20,}', "疑似OpenAI API Key格式"),
    (r'ghp_[a-zA-Z0-9]{36}', "GitHub Personal Access Token"),
    (r'AKIA[A-Z0-9]{16}', "AWS Access Key ID"),
]

SQL_INJECTION_PATTERNS = [
    (r'\.execute\(f["\'].*SELECT.*\{.*\}["\']', "f-string SQL拼接(SELECT)"),
    (r'\.execute\(f["\'].*INSERT.*\{.*\}["\']', "f-string SQL拼接(INSERT)"),
    (r'\.execute\(f["\'].*UPDATE.*\{.*\}["\']', "f-string SQL拼接(UPDATE)"),
    (r'\.execute\(f["\'].*DELETE.*\{.*\}["\']', "f-string SQL拼接(DELETE)"),
]

XSS_PATTERNS = [
    (r'Markdown\(request\.', "未过滤的用户输入直接渲染Markdown"),
    (r'innerHTML\s*=', "直接设置innerHTML"),
    (r'dangerouslySetInnerHTML', "React dangerouslySetInnerHTML使用"),
]

RATE_LIMIT_CHECKS = [
    ("app/api/auth.py", r"@limiter\.limit", "Auth endpoints should be rate limited"),
    ("app/api/audit.py", r"@limiter\.limit", "Audit endpoints should be rate limited"),
    ("app/api/knowledge.py", r"@limiter\.limit", "Knowledge endpoints should be rate limited"),
    ("app/api/document.py", r"@limiter\.limit", "Document endpoints should be rate limited"),
]

# ─────────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────────

@dataclass
class SecurityIssue:
    category: str
    severity: str  # critical, high, medium, low, info
    file: str
    line: int
    description: str
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "severity": self.severity,
            "file": self.file,
            "line": self.line,
            "description": self.description,
            "detail": self.detail,
        }


# ─────────────────────────────────────────────────────────────────────
# Check functions
# ─────────────────────────────────────────────────────────────────────

def find_py_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(".py"):
                yield os.path.join(dirpath, f)


def check_hardcoded_secrets() -> list[SecurityIssue]:
    """Scan for hardcoded secrets in source code."""
    found = []
    for filepath in find_py_files(PROJECT_ROOT):
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    stripped = line.strip()
                    if stripped.startswith("#") or stripped.startswith('"""'):
                        continue
                    for pattern, desc in SECRET_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = os.path.relpath(filepath, PROJECT_ROOT)
                            found.append(SecurityIssue(
                                category="hardcoded_secrets",
                                severity="high",
                                file=rel,
                                line=i,
                                description=desc,
                                detail=stripped[:120],
                            ))
        except OSError:
            pass
    return found


def check_file_permissions() -> list[SecurityIssue]:
    """Check file permissions for security-sensitive files."""
    found = []
    sensitive_files = [".env", ".env.example", "requirements.txt"]
    for name in sensitive_files:
        p = PROJECT_ROOT / name
        if p.exists():
            file_stat = p.stat()
            mode = file_stat.st_mode
            if sys.platform != "win32":
                if mode & stat.S_IRWXG or mode & stat.S_IRWXO:
                    found.append(SecurityIssue(
                        category="file_permissions",
                        severity="medium",
                        file=name,
                        line=0,
                        description=f"文件权限过于宽松: {oct(mode)}",
                        detail="Should be 600 for .env files",
                    ))

    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        found.append(SecurityIssue(
            category="file_permissions",
            severity="info",
            file=".env",
            line=0,
            description=".env 文件存在",
            detail="确认 .env 已在 .gitignore 中",
        ))
    return found


def check_csrf_protection() -> list[SecurityIssue]:
    """Validate CSRF protection in FastAPI routes."""
    found = []
    main_file = PROJECT_ROOT / "app" / "main.py"
    if main_file.exists():
        content = main_file.read_text(encoding="utf-8", errors="ignore")
        if "CORSMiddleware" not in content:
            found.append(SecurityIssue(
                category="csrf",
                severity="high",
                file="app/main.py",
                line=0,
                description="未配置 CORS 中间件",
                detail="Should configure CORSMiddleware with allowed origins",
            ))
        if "csrf" not in content.lower():
            found.append(SecurityIssue(
                category="csrf",
                severity="medium",
                file="app/main.py",
                line=0,
                description="未检测到 CSRF 保护",
                detail="Consider adding CSRF protection for state-changing operations",
            ))
    return found


def check_xss_protection() -> list[SecurityIssue]:
    """Check for XSS protection mechanisms."""
    found = []
    xss_file = PROJECT_ROOT / "app" / "middleware" / "xss_filter.py"
    if not xss_file.exists():
        found.append(SecurityIssue(
            category="xss",
            severity="medium",
            file="app/middleware/xss_filter.py",
            line=0,
            description="XSS 过滤中间件不存在",
            detail="应实现 XSS 过滤中间件",
        ))
    else:
        content = xss_file.read_text(encoding="utf-8", errors="ignore")
        if "sanitize" not in content.lower():
            found.append(SecurityIssue(
                category="xss",
                severity="medium",
                file="app/middleware/xss_filter.py",
                line=0,
                description="XSS 过滤中间件可能未实现sanitize功能",
                detail="应包含输入sanitize逻辑",
            ))

    for filepath in find_py_files(PROJECT_ROOT):
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    for pattern, desc in XSS_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = os.path.relpath(filepath, PROJECT_ROOT)
                            found.append(SecurityIssue(
                                category="xss",
                                severity="high",
                                file=rel,
                                line=i,
                                description=desc,
                                detail=stripped[:120],
                            ))
        except OSError:
            pass
    return found


def check_rate_limiting_coverage() -> list[SecurityIssue]:
    """Check that all API endpoints have rate limiting."""
    found = []
    api_dir = PROJECT_ROOT / "app" / "api"
    if not api_dir.exists():
        return found

    for api_file in api_dir.glob("*.py"):
        if api_file.name in ("__init__.py", "deps.py", "schemas.py", "router.py", "shared.py", "response.py", "rate_limits.py"):
            continue
        try:
            content = api_file.read_text(encoding="utf-8", errors="ignore")
            has_routes = bool(re.search(r'@router\.(get|post|put|delete|patch)', content))
            has_rate_limit = bool(re.search(r'@limiter\.limit', content))
            if has_routes and not has_rate_limit:
                rel = os.path.relpath(api_file, PROJECT_ROOT)
                found.append(SecurityIssue(
                    category="rate_limiting",
                    severity="medium",
                    file=rel,
                    line=0,
                    description=f"API 文件缺少速率限制: {api_file.name}",
                    detail="All public endpoints should have rate limiting",
                ))
        except OSError:
            pass
    return found


def check_sql_injection_risks() -> list[SecurityIssue]:
    """Scan for potential SQL injection vulnerabilities."""
    found = []
    for filepath in find_py_files(PROJECT_ROOT):
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    for pattern, desc in SQL_INJECTION_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = os.path.relpath(filepath, PROJECT_ROOT)
                            found.append(SecurityIssue(
                                category="sql_injection",
                                severity="critical",
                                file=rel,
                                line=i,
                                description=desc,
                                detail=stripped[:120],
                            ))
        except OSError:
            pass
    return found


def check_sensitive_files() -> list[SecurityIssue]:
    """Check for sensitive files that should not be in the repo."""
    found = []
    sensitive = [".env", ".env.local", ".env.production", "credentials.json",
                 "id_rsa", "id_rsa.pem", "key.json", "service_account.json"]
    for name in sensitive:
        p = PROJECT_ROOT / name
        if p.exists():
            found.append(SecurityIssue(
                category="sensitive_files",
                severity="high",
                file=name,
                line=0,
                description=f"敏感文件存在: {name}",
                detail="应加入 .gitignore",
            ))

    gitignore = PROJECT_ROOT / ".gitignore"
    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8", errors="ignore")
        if ".env" not in content:
            found.append(SecurityIssue(
                category="sensitive_files",
                severity="high",
                file=".gitignore",
                line=0,
                description=".gitignore 未包含 .env",
                detail=".env 文件不应被提交到仓库",
            ))
    return found


def check_dependency_safety() -> list[SecurityIssue]:
    """Check for potentially dangerous dependencies."""
    found = []
    req_file = PROJECT_ROOT / "requirements.txt"
    if not req_file.exists():
        return found

    dangerous_patterns = [
        (r'^\s*eval\s*$', "使用eval()函数，存在代码注入风险"),
        (r'^\s*pickle\s*$', "使用pickle，存在反序列化风险"),
    ]

    try:
        with open(req_file, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                for pattern, reason in dangerous_patterns:
                    if re.search(pattern, line):
                        found.append(SecurityIssue(
                            category="dependency",
                            severity="high",
                            file="requirements.txt",
                            line=i,
                            description=f"危险依赖: {reason}",
                            detail=line.strip(),
                        ))
    except OSError:
        pass
    return found


def check_git_history_secrets() -> list[SecurityIssue]:
    """Check if secrets were committed to git history."""
    found = []
    git_dir = PROJECT_ROOT / ".git"
    if not git_dir.is_dir():
        return found
    try:
        if not shutil.which("git"):
            return found
        proc = subprocess.run(
            ["git", "log", "--all", "--full-history", "--", ".env"],
            cwd=PROJECT_ROOT,
            capture_output=True, text=True, timeout=10,
        )
        if proc.stdout.strip():
            for line in proc.stdout.strip().split("\n")[:5]:
                found.append(SecurityIssue(
                    category="git_history",
                    severity="high",
                    file="git history",
                    line=0,
                    description=".env 曾被提交到Git",
                    detail=line[:80],
                ))
    except Exception:
        pass
    return found


# ─────────────────────────────────────────────────────────────────────
# Report generation
# ─────────────────────────────────────────────────────────────────────

def generate_json_report(issues: list[SecurityIssue], output_path: str) -> str:
    data = {
        "scan_date": datetime.now().isoformat(),
        "total_issues": len(issues),
        "by_severity": {
            "critical": len([i for i in issues if i.severity == "critical"]),
            "high": len([i for i in issues if i.severity == "high"]),
            "medium": len([i for i in issues if i.severity == "medium"]),
            "low": len([i for i in issues if i.severity == "low"]),
            "info": len([i for i in issues if i.severity == "info"]),
        },
        "issues": [i.to_dict() for i in issues],
    }
    Path(output_path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path


def generate_html_report(issues: list[SecurityIssue], output_path: str) -> str:
    severity_colors = {
        "critical": "#dc2626",
        "high": "#ef4444",
        "medium": "#f59e0b",
        "low": "#3b82f6",
        "info": "#6b7280",
    }
    rows = ""
    for issue in issues:
        color = severity_colors.get(issue.severity, "#6b7280")
        rows += f"""
        <tr>
            <td><span style="background:{color};color:white;padding:2px 8px;border-radius:4px;font-size:12px">{issue.severity.upper()}</span></td>
            <td>{issue.category}</td>
            <td>{issue.file}</td>
            <td>{issue.line}</td>
            <td>{issue.description}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Security Audit Report</title>
    <meta charset="utf-8">
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 40px; background: #f5f5f5; }}
        h1 {{ color: #1e293b; }}
        table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        th, td {{ padding: 12px 16px; text-align: left; border-bottom: 1px solid #e2e8f0; }}
        th {{ background: #1e293b; color: white; }}
        tr:hover {{ background: #f1f5f9; }}
        .summary {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 16px; margin: 20px 0; }}
        .card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); text-align: center; }}
        .card .value {{ font-size: 28px; font-weight: bold; }}
    </style>
</head>
<body>
    <h1>Security Audit Report</h1>
    <p>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

    <div class="summary">
        <div class="card"><div class="value" style="color:#dc2626">{len([i for i in issues if i.severity == 'critical'])}</div><div>Critical</div></div>
        <div class="card"><div class="value" style="color:#ef4444">{len([i for i in issues if i.severity == 'high'])}</div><div>High</div></div>
        <div class="card"><div class="value" style="color:#f59e0b">{len([i for i in issues if i.severity == 'medium'])}</div><div>Medium</div></div>
        <div class="card"><div class="value" style="color:#3b82f6">{len([i for i in issues if i.severity == 'low'])}</div><div>Low</div></div>
        <div class="card"><div class="value" style="color:#6b7280">{len([i for i in issues if i.severity == 'info'])}</div><div>Info</div></div>
    </div>

    <h2>Issues ({len(issues)} total)</h2>
    <table>
        <thead><tr><th>Severity</th><th>Category</th><th>File</th><th>Line</th><th>Description</th></tr></thead>
        <tbody>{rows}</tbody>
    </table>
</body>
</html>
"""
    Path(output_path).write_text(html, encoding="utf-8")
    return output_path


# ─────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────

class Colors:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Security audit for audit system")
    parser.add_argument("--json", help="Output JSON report path")
    parser.add_argument("--html", help="Output HTML report path")
    args = parser.parse_args()

    print(f"{Colors.BOLD}{'=' * 64}{Colors.RESET}")
    print(f"{Colors.BOLD}   AUDIT SYSTEM SECURITY SCAN v2.0{Colors.RESET}")
    print(f"{Colors.BOLD}{'=' * 64}{Colors.RESET}\n")

    checks = [
        ("硬编码密钥/凭据", check_hardcoded_secrets),
        ("文件权限检查", check_file_permissions),
        ("CSRF 保护验证", check_csrf_protection),
        ("XSS 保护检查", check_xss_protection),
        ("速率限制覆盖率", check_rate_limiting_coverage),
        ("SQL 注入风险", check_sql_injection_risks),
        ("敏感文件暴露", check_sensitive_files),
        ("Git 历史中的秘密", check_git_history_secrets),
        ("依赖安全检查", check_dependency_safety),
    ]

    all_issues = []
    for name, func in checks:
        results = func()
        if results:
            severity_counts = {}
            for r in results:
                severity_counts[r.severity] = severity_counts.get(r.severity, 0) + 1
            summary = ", ".join(f"{Colors.RED if s in ('critical','high') else Colors.YELLOW}{s}: {c}{Colors.RESET}" for s, c in severity_counts.items())
            print(f"{Colors.RED}[!]{Colors.RESET} {Colors.BOLD}{name}{Colors.RESET}: {len(results)} 个问题 ({summary})\n")
            for r in results[:15]:
                sev_color = Colors.RED if r.severity in ("critical", "high") else Colors.YELLOW
                print(f"   {sev_color}[{r.severity.upper()}]{Colors.RESET} {r.file}:{r.line} [{r.description}]")
                if r.detail:
                    print(f"      {r.detail}")
            if len(results) > 15:
                print(f"   ... 还有 {len(results) - 15} 项省略")
            all_issues.extend(results)
        else:
            print(f"{Colors.GREEN}[OK]{Colors.RESET} {name}: 通过\n")

    print(f"{Colors.BOLD}{'=' * 64}{Colors.RESET}")
    print(f"  总计问题数: {Colors.RED if all_issues else Colors.GREEN}{len(all_issues)}{Colors.RESET}")
    print(f"{Colors.BOLD}{'=' * 64}{Colors.RESET}")

    if args.json:
        generate_json_report(all_issues, args.json)
        print(f"\nJSON report: {args.json}")

    if args.html:
        generate_html_report(all_issues, args.html)
        print(f"HTML report: {args.html}")

    if all_issues:
        print(f"\n  {Colors.YELLOW}建议: 逐一排查上述问题，修复后重新运行扫描{Colors.RESET}")
        return 1
    print(f"\n  {Colors.GREEN}所有安全检查通过！{Colors.RESET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
