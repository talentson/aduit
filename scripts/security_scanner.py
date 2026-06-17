#!/usr/bin/env python3
"""
Audit System Security Scanner
Executes comprehensive security checks before production deployment
"""

import os
import sys
import json
import re
import subprocess
from pathlib import Path
from typing import NamedTuple


class SecurityFinding(NamedTuple):
    severity: str
    category: str
    file: str
    line: int | None
    description: str
    recommendation: str


class SecurityScanner:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.findings: list[SecurityFinding] = []

    def scan(self) -> dict:
        print("=" * 70)
        print("AUDIT SYSTEM SECURITY SCANNER")
        print("=" * 70)
        print()

        checks = [
            ("Secrets in Code", self.check_secrets),
            ("SQL Injection", self.check_sql_injection),
            ("XSS Vulnerabilities", self.check_xss),
            ("Authentication Issues", self.check_auth),
            ("Input Validation", self.check_validation),
            ("File Inclusion", self.check_file_inclusion),
            ("Security Headers", self.check_security_headers),
            ("Dependency Vulnerabilities", self.check_dependencies),
        ]

        for name, check_func in checks:
            print(f"[*] Running: {name}...")
            try:
                check_func()
                print(f"    ✓ Complete")
            except Exception as e:
                print(f"    ✗ Error: {e}")

        self.print_report()
        return self.get_report_dict()

    def check_secrets(self):
        patterns = [
            (r'api[_-]?key["\']?\s*[:=]\s*["\']?[a-zA-Z0-9]{20,}', "Hardcoded API Key"),
            (r'secret[_-]?key["\']?\s*[:=]\s*["\']?["\']?(?!YOUR_|CHANGE_)', "Hardcoded Secret"),
            (r'password["\']?\s*[:=]\s*["\']?["\']?(?!YOUR_|CHANGE_|test)', "Hardcoded Password"),
            (r'token["\']?\s*[:=]\s*["\']?[a-zA-Z0-9_-]{20,}', "Hardcoded Token"),
        ]

        for pattern, desc in patterns:
            for py_file in self.project_root.rglob("*.py"):
                if ".venv" in str(py_file) or "venv" in str(py_file):
                    continue
                try:
                    content = py_file.read_text(encoding="utf-8", errors="ignore")
                    for match in re.finditer(pattern, content, re.IGNORECASE):
                        line_num = content[:match.start()].count("\n") + 1
                        self.findings.append(SecurityFinding(
                            severity="HIGH",
                            category="Secrets",
                            file=str(py_file.relative_to(self.project_root)),
                            line=line_num,
                            description=f"Potential {desc} found",
                            recommendation="Use environment variables instead"
                        ))
                except Exception:
                    pass

    def check_sql_injection(self):
        dangerous_patterns = [
            (r'execute\s*\(\s*f["\']', "F-string SQL execution"),
            (r'\.execute\s*\(\s*["\'].*\%', "String formatting SQL execution"),
            (r'cursor\.execute\s*\([^)]*\+[^)]*\)', "String concatenation SQL"),
        ]

        for py_file in self.project_root.rglob("*.py"):
            if ".venv" in str(py_file) or "sqlalchemy" in str(py_file).lower():
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                for pattern, desc in dangerous_patterns:
                    for match in re.finditer(pattern, content, re.IGNORECASE):
                        line_num = content[:match.start()].count("\n") + 1
                        self.findings.append(SecurityFinding(
                            severity="CRITICAL",
                            category="SQL Injection",
                            file=str(py_file.relative_to(self.project_root)),
                            line=line_num,
                            description=f"Potential SQL injection: {desc}",
                            recommendation="Use parameterized queries"
                        ))
            except Exception:
                pass

    def check_xss(self):
        dangerous_patterns = [
            (r'dangerouslySetInnerHTML', "React XSS risk"),
            (r'innerHTML\s*=', "Direct DOM manipulation XSS"),
        ]

        for tsx_file in self.project_root.rglob("*.tsx"):
            try:
                content = tsx_file.read_text(encoding="utf-8", errors="ignore")
                for pattern, desc in dangerous_patterns:
                    for match in re.finditer(pattern, content):
                        line_num = content[:match.start()].count("\n") + 1
                        self.findings.append(SecurityFinding(
                            severity="MEDIUM",
                            category="XSS",
                            file=str(tsx_file.relative_to(self.project_root)),
                            line=line_num,
                            description=f"Potential XSS: {desc}",
                            recommendation="Sanitize user input"
                        ))
            except Exception:
                pass

    def check_auth(self):
        auth_patterns = [
            (r'@app\.get\([^)]*\)', "Missing authentication decorator"),
        ]

        for py_file in self.project_root.rglob("*.py"):
            if "router" not in str(py_file).lower() and "api" not in str(py_file).lower():
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                has_auth = "Depends(" in content or "require_user" in content
                for match in re.finditer(r'@.*\.get\(', content):
                    if not has_auth:
                        line_num = content[:match.start()].count("\n") + 1
                        self.findings.append(SecurityFinding(
                            severity="LOW",
                            category="Authentication",
                            file=str(py_file.relative_to(self.project_root)),
                            line=line_num,
                            description="Endpoint may be missing authentication",
                            recommendation="Add authentication dependency"
                        ))
            except Exception:
                pass

    def check_validation(self):
        for py_file in self.project_root.rglob("*.py"):
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                if "class " in content and "BaseModel" in content:
                    has_validators = "validator" in content or "field_validator" in content
                    if not has_validators:
                        self.findings.append(SecurityFinding(
                            severity="LOW",
                            category="Validation",
                            file=str(py_file.relative_to(self.project_root)),
                            line=None,
                            description="Pydantic model without validators",
                            recommendation="Add field validators"
                        ))
            except Exception:
                pass

    def check_file_inclusion(self):
        dangerous_patterns = [
            (r'open\s*\([^)]*request\.', "Dynamic file open from request"),
            (r'Path\s*\([^)]*request\.', "Dynamic path from request"),
        ]

        for py_file in self.project_root.rglob("*.py"):
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                for pattern, desc in dangerous_patterns:
                    for match in re.finditer(pattern, content, re.IGNORECASE):
                        line_num = content[:match.start()].count("\n") + 1
                        self.findings.append(SecurityFinding(
                            severity="HIGH",
                            category="File Inclusion",
                            file=str(py_file.relative_to(self.project_root)),
                            line=line_num,
                            description=f"Potential path traversal: {desc}",
                            recommendation="Validate and sanitize file paths"
                        ))
            except Exception:
                pass

    def check_security_headers(self):
        middleware_file = self.project_root / "app" / "middleware" / "security.py"
        if not middleware_file.exists():
            self.findings.append(SecurityFinding(
                severity="MEDIUM",
                category="Security Headers",
                file="app/middleware/security.py",
                line=None,
                description="Security middleware not found",
                recommendation="Implement security headers middleware"
            ))
            return

        content = middleware_file.read_text(encoding="utf-8", errors="ignore")
        required_headers = ["X-Frame-Options", "X-Content-Type-Options", "CSP"]

        for header in required_headers:
            if header not in content:
                self.findings.append(SecurityFinding(
                    severity="MEDIUM",
                    category="Security Headers",
                    file="app/middleware/security.py",
                    line=None,
                    description=f"Missing security header: {header}",
                    recommendation=f"Add {header} header"
                ))

    def check_dependencies(self):
        req_file = self.project_root / "requirements.txt"
        if not req_file.exists():
            req_file = self.project_root / "pyproject.toml"

        if req_file.exists():
            self.findings.append(SecurityFinding(
                severity="INFO",
                category="Dependencies",
                file=str(req_file.relative_to(self.project_root)),
                line=None,
                description="Dependency file found",
                recommendation="Run: pip-audit or safety check"
            ))

    def print_report(self):
        print()
        print("=" * 70)
        print("SECURITY SCAN REPORT")
        print("=" * 70)
        print()

        if not self.findings:
            print("✓ No security issues found!")
            return

        by_severity = {"CRITICAL": [], "HIGH": [], "MEDIUM": [], "LOW": [], "INFO": []}
        for f in self.findings:
            by_severity[f.severity].append(f)

        total = len(self.findings)
        print(f"Total findings: {total}")
        print()

        for severity in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            findings = by_severity[severity]
            if findings:
                print(f"--- {severity} ({len(findings)}) ---")
                for f in findings[:10]:
                    location = f"{f.file}" + (f":{f.line}" if f.line else "")
                    print(f"  [{location}]")
                    print(f"    {f.description}")
                    print(f"    → {f.recommendation}")
                if len(findings) > 10:
                    print(f"  ... and {len(findings) - 10} more")
                print()

    def get_report_dict(self) -> dict:
        by_severity = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
        for f in self.findings:
            by_severity[f.severity] += 1

        return {
            "total": len(self.findings),
            "by_severity": by_severity,
            "findings": [
                {
                    "severity": f.severity,
                    "category": f.category,
                    "file": f.file,
                    "line": f.line,
                    "description": f.description,
                    "recommendation": f.recommendation,
                }
                for f in self.findings
            ],
            "pass": len(self.findings) == 0 or all(
                s in ("LOW", "INFO") for s in by_severity
            ),
        }


def main():
    project_root = Path(__file__).parent.parent
    scanner = SecurityScanner(project_root)
    result = scanner.scan()

    output_file = project_root / "security-scan-report.json"
    with open(output_file, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nReport saved to: {output_file}")

    if not result["pass"]:
        print("\n⚠️  Security scan found issues that should be addressed before deployment.")
        sys.exit(1)
    else:
        print("\n✓ Security scan passed!")
        sys.exit(0)


if __name__ == "__main__":
    main()
