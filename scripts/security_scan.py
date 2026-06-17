#!/usr/bin/env python3
"""安全扫描脚本 v2.0

增强版安全扫描，覆盖：
- 硬编码密钥检测
- SQL注入风险检测
- 未认证端点检测
- CORS配置检测
- 输出结构化安全报告
"""

import ast
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional


class Severity(Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    category: str
    title: str
    description: str
    file_path: str
    line_number: int
    code_snippet: str
    remediation: str


@dataclass
class ScanReport:
    scan_time: str = ""
    project_root: str = ""
    findings: list[Finding] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "scan_time": self.scan_time,
            "project_root": self.project_root,
            "total_findings": len(self.findings),
            "stats": self.stats,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "severity": f.severity.value,
                    "category": f.category,
                    "title": f.title,
                    "description": f.description,
                    "file_path": f.file_path,
                    "line_number": f.line_number,
                    "code_snippet": f.code_snippet[:200],
                    "remediation": f.remediation,
                }
                for f in self.findings
            ],
        }


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "资源收集", "data", "output", "test_outputs", "alembic",
    "frontend/node_modules", "frontend/dist",
}

SECRET_PATTERNS = [
    (r'password\s*=\s*["\'][^"\']{3,}["\']', "硬编码密码", Severity.CRITICAL),
    (r'secret_key\s*=\s*["\'][^"\']{3,}["\']', "硬编码Secret Key", Severity.CRITICAL),
    (r'secret\s*=\s*["\'][^"\']{3,}["\']', "硬编码密钥(secret)", Severity.HIGH),
    (r'api_key\s*=\s*["\'][^"\']{3,}["\']', "硬编码API Key", Severity.CRITICAL),
    (r'token\s*=\s*["\'][^"\']{10,}["\']', "硬编码Token", Severity.HIGH),
    (r'Bearer\s+[\w\-\.]{20,}', "硬编码Bearer Token", Severity.CRITICAL),
    (r'sk-[a-zA-Z0-9]{20,}', "疑似OpenAI API Key格式", Severity.CRITICAL),
    (r'ghp_[a-zA-Z0-9]{36}', "GitHub Personal Access Token", Severity.CRITICAL),
    (r'AKIA[A-Z0-9]{16}', "AWS Access Key ID", Severity.CRITICAL),
    (r'deepseek_api_key\s*=\s*["\'][^"\']{3,}["\']', "硬编码DeepSeek API Key", Severity.CRITICAL),
    (r'PRIVATE_KEY', "可能暴露私钥", Severity.HIGH),
]

SQL_INJECTION_PATTERNS = [
    (r'\.execute\(f["\']', "f-string SQL拼接(execute)", Severity.CRITICAL),
    (r'text\(f["\']', "raw text()使用f-string", Severity.HIGH),
    (r'%s.*%\s*\(', "旧式%格式化SQL参数", Severity.HIGH),
    (r'\.raw\s*\(\s*f["\']', "ORM raw()使用f-string", Severity.CRITICAL),
    (r'\.extra\s*\(\s*\{.*raw.*f["\']', "Django extra()原始SQL", Severity.HIGH),
    (r'cursor\.execute\s*\(\s*f["\']', "游标execute使用f-string", Severity.CRITICAL),
]

CORS_DANGEROUS_PATTERNS = [
    (r'allow_origins\s*=\s*\[?\s*["\']\*["\']', "CORS允许所有来源(*)", Severity.HIGH),
    (r'CORSMiddleware\s*\(\s*allow_origins\s*=\s*\[?\s*["\']\*["\']', "CORS中间件允许所有来源", Severity.CRITICAL),
    (r'Access-Control-Allow-Origin:\s*\*', "CORS响应头允许所有来源", Severity.HIGH),
    (r'allow_credentials\s*=\s*True.*allow_origins\s*=\s*\[?\s*["\']\*["\']', "CORS凭据+通配符来源", Severity.CRITICAL),
]

WHITELIST_PATTERNS = [
    r'^\s*#',
    r'^\s*"""',
    r'^\s*\'\'\'',
    r'example',
    r'placeholder',
    r'test[_-]',
    r'_test\b',
    r'__pycache__',
    r'\.env\.example',
    r'\.env\.test',
]


def _is_whitelisted(line: str, filepath: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    for pattern in WHITELIST_PATTERNS:
        if re.search(pattern, stripped, re.IGNORECASE) or re.search(pattern, filepath, re.IGNORECASE):
            return True
    return False


def _find_py_files(root: Path) -> list[Path]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(".py"):
                files.append(Path(dirpath) / f)
    return files


def check_hardcoded_secrets(files: list[Path]) -> list[Finding]:
    findings = []
    for filepath in files:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    if _is_whitelisted(line, str(filepath)):
                        continue
                    for pattern, desc, severity in SECRET_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = str(filepath.relative_to(PROJECT_ROOT))
                            findings.append(Finding(
                                rule_id="SEC-001",
                                severity=severity,
                                category="hardcoded_secrets",
                                title=desc,
                                description=f"在 {rel}:{i} 检测到可能的硬编码凭据",
                                file_path=rel,
                                line_number=i,
                                code_snippet=line.strip()[:200],
                                remediation="将敏感信息移至环境变量或密钥管理服务",
                            ))
        except OSError:
            pass
    return findings


def check_sql_injection(files: list[Path]) -> list[Finding]:
    findings = []
    for filepath in files:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    if _is_whitelisted(line, str(filepath)):
                        continue
                    for pattern, desc, severity in SQL_INJECTION_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = str(filepath.relative_to(PROJECT_ROOT))
                            findings.append(Finding(
                                rule_id="SEC-002",
                                severity=severity,
                                category="sql_injection",
                                title=desc,
                                description=f"在 {rel}:{i} 检测到SQL注入风险",
                                file_path=rel,
                                line_number=i,
                                code_snippet=line.strip()[:200],
                                remediation="使用参数化查询，避免字符串拼接SQL",
                            ))
        except OSError:
            pass
    return findings


def check_unauthenticated_endpoints(files: list[Path]) -> list[Finding]:
    findings = []

    for filepath in files:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
        except OSError:
            continue

        rel = str(filepath.relative_to(PROJECT_ROOT))

        if not ("@router" in content or "app.get" in content or "app.post" in content):
            continue

        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            decorators = []
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                    decorators.append(dec.func.attr)
                elif isinstance(dec, ast.Attribute):
                    decorators.append(dec.attr)
                elif isinstance(dec, ast.Name):
                    decorators.append(dec.id)

            is_endpoint = any(d in ("get", "post", "put", "delete", "patch") for d in decorators)
            if not is_endpoint:
                continue

            has_auth = any(
                d in ("require_auth", "get_current_user", "require_permission",
                      "require_role", "require_admin", "Depends")
                for d in decorators
            )

            is_health = any(
                kw in node.name.lower()
                for kw in ("health", "ping", "readiness", "liveness", "metrics")
            )

            if not has_auth and not is_health:
                line = node.lineno
                findings.append(Finding(
                    rule_id="SEC-003",
                    severity=Severity.MEDIUM,
                    category="unauthenticated_endpoint",
                    title="未认证API端点",
                    description=f"在 {rel}:{line} 端点 {node.name} 缺少认证装饰器",
                    file_path=rel,
                    line_number=line,
                    code_snippet=f"def {node.name}(...)",
                    remediation="添加认证依赖（如 Depends(get_current_user)）或确认该端点为公开接口",
                ))

    return findings


def check_cors_config(files: list[Path]) -> list[Finding]:
    findings = []
    for filepath in files:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh, 1):
                    if _is_whitelisted(line, str(filepath)):
                        continue
                    for pattern, desc, severity in CORS_DANGEROUS_PATTERNS:
                        if re.search(pattern, line, re.IGNORECASE):
                            rel = str(filepath.relative_to(PROJECT_ROOT))
                            findings.append(Finding(
                                rule_id="SEC-004",
                                severity=severity,
                                category="cors_misconfiguration",
                                title=desc,
                                description=f"在 {rel}:{i} 检测到不安全的CORS配置",
                                file_path=rel,
                                line_number=i,
                                code_snippet=line.strip()[:200],
                                remediation="限制CORS来源为具体域名，避免使用通配符(*)",
                            ))
        except OSError:
            pass
    return findings


def check_sensitive_files() -> list[Finding]:
    findings = []
    sensitive_files = [
        (".env", "环境变量文件(可能含密钥)"),
        (".env.local", "本地环境变量文件"),
        (".env.production", "生产环境变量文件"),
        ("credentials.json", "凭据文件"),
        ("id_rsa", "SSH私钥"),
        ("id_rsa.pem", "PEM格式私钥"),
        ("key.json", "密钥文件"),
        ("service_account.json", "服务账号密钥"),
    ]
    for name, desc in sensitive_files:
        p = PROJECT_ROOT / name
        if p.exists():
            findings.append(Finding(
                rule_id="SEC-005",
                severity=Severity.HIGH,
                category="sensitive_file_exposure",
                title=f"敏感文件存在: {name}",
                description=desc,
                file_path=name,
                line_number=0,
                code_snippet="",
                remediation="将敏感文件加入.gitignore，使用环境变量或密钥管理服务",
            ))
    return findings


def check_debug_mode(files: list[Path]) -> list[Finding]:
    findings = []
    for filepath in files:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
        except OSError:
            continue

        rel = str(filepath.relative_to(PROJECT_ROOT))

        if re.search(r'debug\s*=\s*True', content) and "test" not in rel.lower():
            for i, line in enumerate(content.split("\n"), 1):
                if re.search(r'debug\s*=\s*True', line):
                    if _is_whitelisted(line, rel):
                        continue
                    findings.append(Finding(
                        rule_id="SEC-006",
                        severity=Severity.MEDIUM,
                        category="debug_mode",
                        title="Debug模式显式开启",
                        description=f"在 {rel}:{i} 检测到 debug=True",
                        file_path=rel,
                        line_number=i,
                        code_snippet=line.strip()[:200],
                        remediation="生产环境确保 debug=False",
                    ))
                    break

    return findings


def _severity_order(s: Severity) -> int:
    order = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
        Severity.INFO: 4,
    }
    return order.get(s, 5)


def print_report(report: ScanReport) -> None:
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    severity_colors = {
        Severity.CRITICAL: RED,
        Severity.HIGH: RED,
        Severity.MEDIUM: YELLOW,
        Severity.LOW: BLUE,
        Severity.INFO: GREEN,
    }

    print(f"\n{BOLD}{'=' * 72}{RESET}")
    print(f"{BOLD}   AUDIT SYSTEM SECURITY SCAN v2.0{RESET}")
    print(f"{BOLD}   扫描时间: {report.scan_time}{RESET}")
    print(f"{BOLD}{'=' * 72}{RESET}\n")

    by_category = defaultdict(list)
    for f in report.findings:
        by_category[f.category].append(f)

    category_names = {
        "hardcoded_secrets": "硬编码密钥/凭据",
        "sql_injection": "SQL注入风险",
        "unauthenticated_endpoint": "未认证端点",
        "cors_misconfiguration": "CORS配置",
        "sensitive_file_exposure": "敏感文件暴露",
        "debug_mode": "Debug模式",
    }

    for cat, findings in by_category.items():
        cat_name = category_names.get(cat, cat)
        sorted_findings = sorted(findings, key=lambda x: _severity_order(x.severity))

        critical_count = sum(1 for f in sorted_findings if f.severity == Severity.CRITICAL)
        high_count = sum(1 for f in sorted_findings if f.severity == Severity.HIGH)

        if critical_count > 0:
            icon = f"{RED}[!!!]{RESET}"
        elif high_count > 0:
            icon = f"{RED}[!]{RESET}"
        else:
            icon = f"{YELLOW}[?]{RESET}"

        print(f"{icon} {BOLD}{cat_name}{RESET}: {len(sorted_findings)} 个问题")
        print(f"   CRITICAL={critical_count} HIGH={high_count} "
              f"MEDIUM={sum(1 for f in sorted_findings if f.severity == Severity.MEDIUM)}\n")

        for f in sorted_findings[:10]:
            color = severity_colors.get(f.severity, RESET)
            print(f"   {color}[{f.severity.value}]{RESET} {f.file_path}:{f.line_number}")
            print(f"      {f.title}")
            if f.code_snippet:
                print(f"      {f.code_snippet[:100]}")

        if len(sorted_findings) > 10:
            print(f"   ... 还有 {len(sorted_findings) - 10} 项省略")
        print()

    print(f"{BOLD}{'=' * 72}{RESET}")

    total = len(report.findings)
    critical = sum(1 for f in report.findings if f.severity == Severity.CRITICAL)
    high = sum(1 for f in report.findings if f.severity == Severity.HIGH)
    medium = sum(1 for f in report.findings if f.severity == Severity.MEDIUM)

    color = RED if critical > 0 else (YELLOW if high > 0 else GREEN)
    print(f"  总计: {color}{total}{RESET} 个问题 "
          f"(CRITICAL={RED}{critical}{RESET} HIGH={RED}{high}{RESET} MEDIUM={YELLOW}{medium}{RESET})")
    print(f"{BOLD}{'=' * 72}{RESET}")

    if critical > 0:
        print(f"\n  {RED}⚠ 存在严重安全问题，必须立即修复！{RESET}")
        return 2
    if high > 0:
        print(f"\n  {YELLOW}⚠ 存在高危安全问题，建议尽快修复。{RESET}")
        return 1
    print(f"\n  {GREEN}✓ 未发现严重安全问题。{RESET}")
    return 0


def save_json_report(report: ScanReport, output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)


def main() -> int:
    report = ScanReport(
        scan_time=datetime.now(timezone.utc).isoformat(),
        project_root=str(PROJECT_ROOT),
    )

    py_files = _find_py_files(PROJECT_ROOT)
    print(f"扫描 {len(py_files)} 个Python文件...\n")

    all_findings = []

    all_findings.extend(check_hardcoded_secrets(py_files))
    all_findings.extend(check_sql_injection(py_files))
    all_findings.extend(check_unauthenticated_endpoints(py_files))
    all_findings.extend(check_cors_config(py_files))
    all_findings.extend(check_sensitive_files())
    all_findings.extend(check_debug_mode(py_files))

    report.findings = all_findings

    report.stats = {
        "files_scanned": len(py_files),
        "total_findings": len(all_findings),
        "by_severity": {
            s.value: sum(1 for f in all_findings if f.severity == s)
            for s in Severity
        },
        "by_category": {
            cat: len(items)
            for cat, items in defaultdict(list, {f.category: [] for f in all_findings}).items()
        },
    }

    severity_counts = defaultdict(int)
    for f in all_findings:
        severity_counts[f.severity.value] += 1
    report.stats["by_severity"] = dict(severity_counts)

    category_counts = defaultdict(int)
    for f in all_findings:
        category_counts[f.category] += 1
    report.stats["by_category"] = dict(category_counts)

    exit_code = print_report(report)

    json_output = str(PROJECT_ROOT / "security_report.json")
    save_json_report(report, json_output)
    print(f"\n  详细报告已保存: {json_output}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
